"""Checks an answer before anyone sees it: every number must appear in a passage its sentence cites.

  verified    every number was found in a passage its sentence cites
  corrected   a number was found only in another of the 5 passages: that citation is added
  unverified  a number is in none of the 5 passages, or the answer cites nothing valid
  not_found   the LLM said the books do not answer this

Numbers from the question itself are allowed (the engineer's own "72 x 72 x 4.8"), and so are the
clause, table and page numbers in each passage's label. Plain code, no LLM: it cannot make things up."""

import re

from answer_writer import NOT_FOUND_REPLY, make_passage_label

CITATION = re.compile(r"\[([\d,\s]+)\]")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
# The books group decimals in threes with a space: "2.204 62" is 2.20462
GROUPED_DECIMAL = re.compile(r"\d+\.\d{3}(?: \d{1,3})+\b")
THOUSANDS = re.compile(r"\d{1,3}(?:,\d{3})+")
PLAIN_NUMBER = re.compile(r"\d+(?:\.\d+)?")
# "two coats" must match "2 coats". "one" is left out: it is mostly a word ("one on the inlet")
NUMBER_WORDS = ["two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]
TENS_WORDS = ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
# "ninety-seven" is one number: read as "seven" alone, a wrong "eighty-seven" would pass
NUMBER_WORD = re.compile(
    rf"\b(?:(?P<tens>{'|'.join(TENS_WORDS)})(?:[- ](?P<unit>one|{'|'.join(NUMBER_WORDS[:8])}))?"
    rf"|(?P<small>{'|'.join(NUMBER_WORDS)}))\b",
    re.IGNORECASE,
)
# "...outlet pipes. [1]": the citation belongs to the sentence before the full stop
CITATION_AFTER_STOP = re.compile(r"\s*([.!?])((?:\s*\[[\d,\s]+\])+)")
# "1." or "2)" at the start of a line numbers a list item; it is not a fact
LIST_MARKER = re.compile(r"(?m)^\s*\d{1,2}[.)](?=\s|$)")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def find_citations(text: str, passage_count: int) -> list[int]:
    """Valid passage numbers cited in the text, in order. "[7]" with 5 passages is ignored."""
    cited = set()
    for group in CITATION.findall(text):
        for number in re.findall(r"\d+", group):
            if 1 <= int(number) <= passage_count:
                cited.add(int(number))
    return sorted(cited)


def number_value(raw: str) -> float | str:
    """ "1,000" -> 1000.0 and "9.66" -> 9.66. A clause number like "10.11.3.6" stays text."""
    if THOUSANDS.fullmatch(raw):
        raw = raw.replace(",", "")
    return float(raw) if PLAIN_NUMBER.fullmatch(raw) else raw


def number_word_value(match: re.Match) -> float:
    """ "ninety-seven" -> 97.0 and "two" -> 2.0."""
    if match["small"]:
        return float(NUMBER_WORDS.index(match["small"].lower()) + 2)
    unit = ["one", *NUMBER_WORDS].index(match["unit"].lower()) + 1 if match["unit"] else 0
    return float((TENS_WORDS.index(match["tens"].lower()) + 2) * 10 + unit)


def extract_numbers(text: str) -> dict:
    """Every number in the text, as written -> as a comparable value."""
    numbers = {}
    for match in GROUPED_DECIMAL.finditer(text):
        numbers[match.group()] = float(match.group().replace(" ", ""))
    for raw in NUMBER.findall(text):
        numbers[raw] = number_value(raw)
    for match in NUMBER_WORD.finditer(text):
        numbers[match.group()] = number_word_value(match)
    return numbers


def is_not_found(text: str, cited: list[int]) -> bool:
    """Small models sometimes explain before refusing ("...not in the sources. NOT FOUND")."""
    return NOT_FOUND_REPLY in text.upper() and not cited


def numbers_each_passage_vouches_for(passages: list[dict]) -> list[set]:
    """A passage vouches for the numbers in its text and in its label (clause, table, page)."""
    vouched = []
    for passage in passages:
        text = (
            f"{make_passage_label(passage)} {passage['section'] or ''} {passage['title']} "
            f"{passage.get('table_no') or ''} {passage['text']}"
        )
        vouched.append(set(extract_numbers(text).values()))
    return vouched


def add_citations(sentence: str, passage_numbers: set) -> str:
    """ "Use 0.67 tan ø [4]." + {5} -> "Use 0.67 tan ø [4] [5]." The sentence keeps its own
    citations, because they may support its other facts."""
    added = "".join(f" [{number}]" for number in sorted(passage_numbers))
    full_stop = "." if sentence.endswith(".") else ""
    return sentence.rstrip(".") + added + full_stop


def make_result(status: str, answer: str, cited: list, flags=None, moves=None, numbers=None) -> dict:
    return {
        "status": status,
        "answer": answer,
        "cited": cited,
        "flags": flags or [],
        "moves": moves or [],
        "numbers": numbers or [],
    }


def check_answer(question: str, answer_text: str, passages: list[dict]) -> dict:
    text = CITATION_AFTER_STOP.sub(r"\2\1", answer_text)
    cited = find_citations(text, len(passages))
    if is_not_found(text, cited):
        return make_result("not_found", text, cited=[])
    if not cited:
        return make_result("unverified", text, cited=[], flags=[{"reason": "no valid citation"}])

    vouched = numbers_each_passage_vouches_for(passages)
    asked = set(extract_numbers(question).values())
    flags, moves, numbers, checked_text = [], [], [], text

    for sentence in SENTENCE_END.split(text):
        sentence_citations = find_citations(sentence, len(passages))
        if not sentence_citations:  # a sentence without [n] leans on the citations of the whole answer
            sentence_citations = cited
        claims = LIST_MARKER.sub(" ", CITATION.sub(" ", sentence))
        citations_to_add = set()

        for raw, value in extract_numbers(claims).items():
            found_in = [number for number in range(1, len(passages) + 1) if value in vouched[number - 1]]
            numbers.append({"number": raw, "in_question": value in asked, "found_in": found_in})
            if value in asked or set(found_in) & set(sentence_citations):
                continue
            if found_in:
                moves.append({"number": raw, "cited": sentence_citations, "found_in": found_in[0]})
                citations_to_add.add(found_in[0])
            else:
                flags.append({"number": raw, "sentence": sentence})

        if citations_to_add:
            checked_text = checked_text.replace(sentence, add_citations(sentence, citations_to_add), 1)

    if flags:
        status = "unverified"
    elif moves:
        status = "corrected"
    else:
        status = "verified"
    return make_result(status, checked_text, find_citations(checked_text, len(passages)), flags, moves, numbers)
