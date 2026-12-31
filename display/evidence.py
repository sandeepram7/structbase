"""Finds the proof for an answer inside the passage it cites, so the engineer can check it by eye.

  a table   the row the answer was read from, and where that row is printed on the page
  a clause  the sentence closest to the answer, and its paragraph

Plain code, no LLM. When the exact place is not certain, the page marks the whole passage."""

from display.headline import find_unprinted_unit
from display.table_answer import TableAnswer
from display.text_proof import find_paragraph, find_quote


def find_evidence(question: str, answer: str, passage: dict, table_positions: dict) -> dict | None:
    if passage["type"] == "table":
        return find_table_evidence(question, answer, passage, table_positions.get(passage["id"]))
    return find_text_evidence(answer, passage)


def find_text_evidence(answer: str, passage: dict) -> dict | None:
    quote = find_quote(answer, passage["text"])
    if quote is None:
        return None
    return {"kind": "text", "quote": quote, "paragraph": find_paragraph(answer, passage)}


def find_table_evidence(question: str, answer: str, table: dict, position: dict | None) -> dict | None:
    table_answer = TableAnswer(question, answer, table)

    # With a value from the wrong row, the row to look at is the one the engineer asked about
    other_row = table_answer.find_other_row()
    row = other_row["row"] if other_row else table_answer.find_row()
    if row is None:
        return None

    mixed_rows = position["mixed"] if position else []
    return {
        "kind": "row",
        "row": row,
        "cells": table["rows"][row],
        "other_row": other_row,
        "unprinted_unit": find_unprinted_unit(question, answer, table),
        "value_column": table_answer.find_value_column(row),
        "mixed": row in mixed_rows,  # the OCR read this row from two printed lines, so its text can be wrong
        "position": position,
    }
