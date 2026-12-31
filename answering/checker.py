"""Checks an answer before anyone sees it: every number must be in a passage that its sentence cites.

  verified    every number was found
  corrected   a number was in another passage than the one cited, so that citation was added
  unverified  a number is in none of the passages, or the answer cites no passage
  not_found   the LLM said that the passages do not answer the question

Numbers from the question are allowed, and so are correct calculations (see calculations.py).
The check compares numbers only. It cannot tell whether the words are right."""

import re

from answering.calculations import find_correct_results
from answering.citations import add_citations, find_citations, move_citations_before_stop, remove_citations
from answering.number_reader import extract_numbers, extract_values
from answering.passage_label import make_label
from answering.prompts import NOT_FOUND_REPLY

SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
# The "1." or "2)" of a numbered list is not a fact
LIST_MARKER = re.compile(r"(?m)^\s*\d{1,2}[.)](?=\s|$)")


class AnswerChecker:
    """Holds the numbers that are allowed for one question and its passages, so a second attempt at
    the answer can be checked against the same ones."""

    def __init__(self, question: str, passages: list[dict]):
        self.asked_values = extract_values(question)
        self.values_by_passage = {
            number: extract_values(get_checkable_text(passage)) for number, passage in enumerate(passages, start=1)
        }

    def check(self, answer: str) -> dict:
        answer = move_citations_before_stop(answer)
        cited = find_citations(answer, len(self.values_by_passage))

        # Small models sometimes explain first: "This is not in the sources. NOT FOUND"
        if NOT_FOUND_REPLY in answer.upper() and not cited:
            return make_check("not_found", answer)
        if not cited:
            return make_check("unverified", answer, flags=[{"reason": "no valid citation"}])
        return self._check_numbers(answer, cited)

    def _check_numbers(self, answer: str, cited: list[int]) -> dict:
        known_values = self.asked_values.union(*self.values_by_passage.values())
        calculated = find_correct_results(remove_citations(answer), known_values)
        corrected_answer = answer
        numbers, moves, flags = [], [], []

        for sentence in SENTENCE_END.split(answer):
            # A sentence without a citation leans on those of the whole answer
            sentence_cites = find_citations(sentence, len(self.values_by_passage)) or cited
            citations_to_add = set()

            for number, value in self._list_numbers(sentence):
                numbers.append(number)
                if number["in_question"] or set(number["found_in"]) & set(sentence_cites):
                    continue
                if value in calculated:
                    number["calculated"] = calculated[value]
                elif number["found_in"]:
                    right_passage = number["found_in"][0]
                    moves.append({"number": number["number"], "cited": sentence_cites, "found_in": right_passage})
                    citations_to_add.add(right_passage)
                else:
                    flags.append({"number": number["number"], "sentence": sentence})

            if citations_to_add:
                corrected_sentence = add_citations(sentence, citations_to_add)
                corrected_answer = corrected_answer.replace(sentence, corrected_sentence, 1)

        if flags:
            status = "unverified"
        elif moves:
            status = "corrected"
        else:
            status = "verified"
        cited = find_citations(corrected_answer, len(self.values_by_passage))
        return make_check(status, corrected_answer, cited, flags, moves, numbers)

    def _list_numbers(self, sentence: str) -> list[tuple[dict, float | str]]:
        """Each number of a sentence with its value, and where that value was found."""
        claims = LIST_MARKER.sub(" ", remove_citations(sentence))

        numbers = []
        for raw, value in extract_numbers(claims).items():
            found_in = [passage for passage, values in self.values_by_passage.items() if value in values]
            number = {"number": raw, "in_question": value in self.asked_values, "found_in": found_in}
            numbers.append((number, value))
        return numbers


def get_checkable_text(passage: dict) -> str:
    """The passage and its label, because an answer may also name the clause, table or page."""
    parts = [
        make_label(passage),
        passage["section"] or "",
        passage["title"],
        passage.get("table_no") or "",
        passage["text"],
    ]
    return " ".join(parts)


def make_check(status: str, answer: str, cited=None, flags=None, moves=None, numbers=None) -> dict:
    return {
        "status": status,
        "answer": answer,
        "cited": cited or [],
        "flags": flags or [],
        "moves": moves or [],
        "numbers": numbers or [],
    }
