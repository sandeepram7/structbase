"""Reads the source numbers in an answer: "It is 9.66 kg/m [1]." cites passage 1."""

import re

CITATION = re.compile(r"\[([\d,\s]+)\]")
# "...outlet pipes. [1]"
CITATION_AFTER_STOP = re.compile(r"\s*([.!?])((?:\s*\[[\d,\s]+\])+)")


def remove_citations(text: str) -> str:
    return CITATION.sub(" ", text)


def move_citations_before_stop(text: str) -> str:
    """ "...pipes. [1]" -> "...pipes [1]." so that a citation stays with the sentence it supports."""
    return CITATION_AFTER_STOP.sub(r"\2\1", text)


def list_citations(text: str) -> list[int]:
    """Every cited number, in the order it is written."""
    numbers = []
    for group in CITATION.findall(text):
        numbers += [int(number) for number in re.findall(r"\d+", group)]
    return numbers


def find_citations(text: str, passage_count: int) -> list[int]:
    """The cited passages that exist, lowest first. With 5 passages, "[7]" is ignored."""
    valid = {number for number in list_citations(text) if 1 <= number <= passage_count}
    return sorted(valid)


def add_citations(sentence: str, passage_numbers: set[int]) -> str:
    """ "It is 14 days [4]." and {5} -> "It is 14 days [4] [5]."

    The sentence keeps its own citations, because they may support its other facts."""
    added = "".join(f" [{number}]" for number in sorted(passage_numbers))
    full_stop = "." if sentence.endswith(".") else ""
    return sentence.rstrip(".") + added + full_stop


def find_proof_number(answer: str, cited: list[int], moves: list[dict]) -> int:
    """Which cited passage to open first. A passage the checker had to add holds a number of the
    answer, so it comes before the first one the answer cites."""
    if moves:
        return moves[0]["found_in"]
    return next(number for number in list_citations(answer) if number in cited)
