"""Finds the sentence and the paragraph of a clause that an answer was read from."""

import re

from answering.citations import remove_citations
from answering.number_reader import extract_numbers, extract_values

LONG_WORD = re.compile(r"[a-z]{4,}")
SENTENCE_END = re.compile(r"(?<=[.;:])\s+(?=[A-Z(])|\n")
SHORTEST_SENTENCE = 20
ENOUGH_SHARED = 0.5  # a quote must hold at least half of the answer's words and numbers


def find_quote(answer: str, text: str) -> str | None:
    """The sentence that shares the most words and numbers with the answer. None when even that one
    shares too little: then no single sentence proves the answer."""
    wanted = find_words_and_written_numbers(remove_citations(answer))
    sentences = [sentence.strip() for sentence in SENTENCE_END.split(text)]
    sentences = [sentence for sentence in sentences if len(sentence) > SHORTEST_SENTENCE]
    if not sentences:
        return None

    counts = [len(wanted & find_words_and_written_numbers(sentence)) for sentence in sentences]
    most = max(counts)
    if most == 0 or most < ENOUGH_SHARED * len(wanted):
        return None
    return sentences[counts.index(most)]


def find_paragraph(answer: str, passage: dict) -> int | None:
    """The one paragraph to mark on the page. It must hold everything the answer shares with the whole
    passage, so that nothing the answer rests on is left unmarked."""
    paragraphs = passage["text"].strip("\n").split("\n")

    # A paragraph that runs over two pages has two boxes. Then it is not clear which box is whose
    if len(paragraphs) != len(passage["boxes"]):
        return None

    wanted = find_words_and_values(remove_citations(answer))
    shared_with_passage = wanted & find_words_and_values(passage["text"])
    if not shared_with_passage:
        return None

    complete = [
        number for number, paragraph in enumerate(paragraphs) if shared_with_passage <= find_words_and_values(paragraph)
    ]
    return complete[0] if len(complete) == 1 else None


def find_words_and_values(text: str) -> set:
    return set(LONG_WORD.findall(text.lower())) | extract_values(text)


def find_words_and_written_numbers(text: str) -> set:
    """For a quote, "seven" and "7" count as different, so the sentence shown reads like the answer."""
    return set(LONG_WORD.findall(text.lower())) | set(extract_numbers(text))
