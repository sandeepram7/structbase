"""Finds the proof for an answer inside the passage it cites, so the engineer can check it by eye.

  a table   the row that holds the answer's numbers, and where that row is printed on the scan
  text      the sentence of the book closest to the answer

Plain code, no LLM. When it is not sure, it returns nothing and the page marks the whole passage."""

import json
import re

from checker import CITATION, GROUPED_DECIMAL, extract_numbers, number_value
from config_loader import PROJECT_DIR

UNIT = re.compile(
    r"\s?(%|°C|kg/m³|kg/m²|kg/m|kg|lb|g/cm³|kN/m³|kN/m²|kN/m|kN|N/mm²|N/m²|MPa|GPa|kPa|Pa|W/m²K|mm⁴|mm³|mm²|mm|cm⁴|cm³|cm²|cm|km/h|km|m³|m²|m"
    r"|litres?|hours?|days?|weeks?|months?|years?|minutes?|seconds?)(?![\w/²³⁴])"
)
WORD = re.compile(r"[a-z]{4,}")
ANY_WORD = re.compile(r"[a-z]+")  # in a table, "kg" and "lb" tell rows apart


# "50 years or more" must not be shown as a plain "50 years"
QUALIFIER = re.compile(
    r"\b(or more|or less|at least|at most|up to|about|approximately|around|minimum|maximum"
    r"|not exceed\w*|more than|less than|between)\b",
    re.IGNORECASE,
)
ENOUGH_SHARED = 0.5  # a quoted sentence must hold at least half of the answer's words and numbers


def load_table_positions() -> dict:
    """Where each table row is printed (built by table_positions.py)."""
    return json.loads((PROJECT_DIR / "index" / "table_positions.json").read_text(encoding="utf-8"))


def new_numbers(question: str, answer: str) -> dict:
    """The answer's numbers that the engineer did not type: {"9.66": 9.66}."""
    asked = set(extract_numbers(question).values())
    if re.search(r"\bone\b", question, re.IGNORECASE):  # "one kilogram" is answered with "1 kg = ..."
        asked.add(1.0)
    answer = CITATION.sub(" ", answer)
    grouped = {raw: number_value(raw.replace(" ", "")) for raw in GROUPED_DECIMAL.findall(answer)}
    # "2.204 62" is one number, so its pieces "2.204" and "62" are not counted again
    numbers = grouped | extract_numbers(GROUPED_DECIMAL.sub(" ", answer))
    return {raw: value for raw, value in numbers.items() if value not in asked}


def find_headline(question: str, answer: str, calculated: list[str] | None = None) -> str | None:
    """ "...is 9.66 kg/m [1]." -> "9.66 kg/m". Only when a short answer adds exactly one number with a
    known unit and no "at least" or "or more": otherwise the sentence itself is the answer.
    An answer that works out one number is about that number, whatever went into it."""
    text = CITATION.sub("", answer).strip()
    numbers = new_numbers(question, answer)
    if QUALIFIER.search(text):
        return None
    if calculated and len(set(calculated)) == 1:  # it may be stated twice
        raw = calculated[0]
    elif len(text) <= 160 and len(numbers) == 1:
        raw = next(iter(numbers))
    else:
        return None
    match = re.search(rf"(?<![\d.]){re.escape(raw)}(?![\d.]*\d){UNIT.pattern}", text)
    return match.group().strip() if match else None


def find_unprinted_unit(question: str, answer: str, passage: dict) -> str | None:
    """The unit of a table value when neither the table nor the engineer wrote it: some tables print
    bare numbers, and the model adds "cm⁴" from its own knowledge. The page says so."""
    written = plain_powers(f"{passage['title']} {passage['text']} {question}")
    for raw in new_numbers(question, answer):
        match = re.search(rf"(?<![\d.]){re.escape(raw)}{UNIT.pattern}", answer)
        if match and re.fullmatch(r"[a-z]{3,}", match.group(1)):
            continue  # a plain word like "years", which tables shorten in many ways ("yrs")
        if match and not re.search(rf"(?<![a-z]){re.escape(plain_powers(match.group(1)))}(?![a-z])", written):
            return match.group(1)
    return None


def plain_powers(text: str) -> str:
    return text.lower().translate(str.maketrans("²³⁴", "234"))


def find_answer_row(question: str, answer: str, passage: dict) -> int | None:
    """The one row that holds the most of the question's and answer's numbers, at least 2 of them,
    including one the engineer did not type. Shared words decide between rows with equal numbers;
    if two rows still fit equally well, neither is proof.
    "What does Snowcem cost?" has only the answer's number to go by. That is enough when a single row
    holds it together with a word of the question."""
    added = set(new_numbers(question, answer).values())
    wanted = added | set(extract_numbers(f"{question} {CITATION.sub(' ', answer)}").values())
    words = set(ANY_WORD.findall(f"{question} {answer}".lower()))
    asked_words = set(WORD.findall(question.lower()))
    scores, named_rows = [], []
    for index, row in enumerate(passage.get("rows") or []):
        found = {value for cell in row for value in extract_numbers(cell).values()} & wanted
        shared_words = words & set(ANY_WORD.findall(" ".join(row).lower()))
        scores.append((len(found) if found & added else 0, len(shared_words)))
        if found & added and asked_words & shared_words:
            named_rows.append(index)
    best = max(scores, default=(0, 0))
    if best[0] == 1 and len(named_rows) == 1:
        return named_rows[0]
    if best[0] < 2 or scores.count(best) > 1:
        return None
    return scores.index(best)


def plain_words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def is_written_in(cell: str, text: str) -> bool:
    """The whole cell, as words, is in the text. Cells without a word prove nothing."""
    words = plain_words(cell)
    return bool(re.search("[a-z]{3}", words)) and f" {words} " in f" {plain_words(text)} "


def find_other_row(question: str, answer: str, passage: dict) -> dict | None:
    """The question names one row ("gypsum"), but the answer's value stands only in another one ("Vinyl
    tile", printed for talc). Used as a warning only: when the answer lists several values, or it is not
    clear which row was asked about, it says nothing."""
    rows = passage.get("rows") or []
    if "TOPIC/SUBTOPIC" in passage.get("columns", []):  # a page of the book's own index
        return None
    names = [max((cell for cell in row if is_written_in(cell, question)), key=len, default="") for row in rows]
    longest = max(map(len, names), default=0)
    asked_about = [index for index, name in enumerate(names) if longest and len(name) == longest]
    if len(asked_about) != 1:
        return None
    asked_row = asked_about[0]
    others = rows[:asked_row] + rows[asked_row + 1 :]

    added = new_numbers(question, answer)
    if added:
        raw, value = next(iter(added.items()))
        in_asked_row, *in_others = [
            any(value in extract_numbers(cell).values() for cell in row) for row in [rows[asked_row], *others]
        ]
        is_other = len(added) == 1 and any(in_others) and not in_asked_row
        return {"row": asked_row, "name": names[asked_row], "value": raw} if is_other else None

    def values_in(row: list[str]) -> dict:
        answer_text = CITATION.sub(" ", answer)
        return {
            plain_words(cell): cell for cell in row if is_written_in(cell, answer_text) and not is_written_in(cell, question)
        }

    values = {words: cell for row in others for words, cell in values_in(row).items()}
    asked_text = " ".join(rows[asked_row])
    if values_in(rows[asked_row]) or len(values) != 1 or is_written_in(*values.values(), asked_text):
        return None
    return {"row": asked_row, "name": names[asked_row], "value": next(iter(values.values()))}


def find_quote(answer: str, text: str) -> str | None:
    """The sentence of the passage that shares the most words and numbers with the answer. None when it
    shares under half: then no single sentence proves the answer, and the whole passage is shown."""
    wanted = set(WORD.findall(answer.lower())) | set(extract_numbers(CITATION.sub(" ", answer)))
    sentences = [s.strip() for s in re.split(r"(?<=[.;:])\s+(?=[A-Z(])|\n", text) if len(s.strip()) > 20]
    shared = [len(wanted & (set(WORD.findall(s.lower())) | set(extract_numbers(s)))) for s in sentences]
    return (
        sentences[shared.index(max(shared))] if max(shared, default=0) >= max(1, ENOUGH_SHARED * len(wanted)) else None
    )


def find_paragraph(answer: str, passage: dict) -> int | None:
    """The one paragraph to mark. Only when it holds every word and number the answer shares with the whole
    passage, so that nothing the answer rests on is left unmarked."""
    paragraphs = passage["text"].strip("\n").split("\n")
    if len(paragraphs) != len(passage["boxes"]):  # a paragraph that runs over two pages has two boxes
        return None
    answer = CITATION.sub(" ", answer)
    words, numbers = set(WORD.findall(answer.lower())), set(extract_numbers(answer).values())

    def shared(text: str) -> int:
        return len(words & set(WORD.findall(text.lower()))) + len(numbers & set(extract_numbers(text).values()))

    counts = [shared(paragraph) for paragraph in paragraphs]
    best = max(counts)
    return counts.index(best) if best and best == shared(passage["text"]) and counts.count(best) == 1 else None


def find_proof_number(answer: str, cited: list[int], moves: list[dict]) -> int:
    """Which cited passage to open first: the one holding a number the checker had to look up elsewhere,
    otherwise the one the answer cites first."""
    if moves:
        return moves[0]["found_in"]
    in_order = [int(number) for group in CITATION.findall(answer) for number in re.findall(r"\d+", group)]
    return next(number for number in in_order if number in cited)


def find_evidence(question: str, answer: str, passage: dict, positions: dict) -> dict | None:
    if passage["type"] != "table":
        quote = find_quote(answer, passage["text"])
        return {"kind": "text", "quote": quote, "paragraph": find_paragraph(answer, passage)} if quote else None

    other_row = find_other_row(question, answer, passage)
    # After that warning, the row to look at is the one the engineer asked about
    row = other_row["row"] if other_row else find_answer_row(question, answer, passage)
    if row is None:
        return None
    position = positions.get(passage["id"], {})
    added = set(new_numbers(question, answer).values())
    value_columns = [
        column for column, cell in enumerate(passage["rows"][row]) if added & set(extract_numbers(cell).values())
    ]
    return {
        "kind": "row",
        "row": row,
        "cells": passage["rows"][row],
        "other_row": other_row,
        "unprinted_unit": find_unprinted_unit(question, answer, passage),
        "value_column": value_columns[0] if len(value_columns) == 1 else None,
        # the OCR mixed two printed rows here: the number may belong to the other one
        "mixed": row in position.get("mixed", []),
        "position": position or None,
    }
