"""Finds the row of a table that an answer was read from, and notices when it is the wrong one.

When the row is not certain, nothing is returned: a mark on the wrong row is worse than no mark."""

import re

from answering.book_store import INDEX_PAGE_COLUMN
from answering.citations import remove_citations
from answering.number_reader import extract_values
from display.headline import find_new_numbers

WORD = re.compile(r"[a-z]+")
SHORTEST_NAMING_WORD = 4  # "of" or "the" in a row does not mean that the question names the row


class TableAnswer:
    def __init__(self, question: str, answer: str, table: dict):
        self.question = question
        self.answer = remove_citations(answer)
        self.rows = table["rows"]
        self.is_index_page = INDEX_PAGE_COLUMN in table.get("columns", [])
        self.new_numbers = find_new_numbers(question, answer)

    # ---------- The row that proves the answer ----------

    def find_row(self) -> int | None:
        """The one row that shares the most numbers with the question and the answer. Shared words
        decide between rows with equally many. If two rows still fit equally well, neither is proof."""
        scores = [self._score_row(row) for row in self.rows]
        best = max(scores, default=(0, 0))
        shared_numbers, _ = best

        if shared_numbers == 0:
            return None
        if shared_numbers == 1:  # one number alone can stand in any row, so the question must name the row
            return self._find_only_named_row(scores)
        if scores.count(best) > 1:
            return None
        return scores.index(best)

    def _score_row(self, row: list[str]) -> tuple[int, int]:
        """How many numbers and how many words the row shares. A row without a new number of the
        answer proves nothing, whatever else it shares."""
        both = f"{self.question} {self.answer}"
        new_values = set(self.new_numbers.values())
        shared_words = find_words(both) & find_words(" ".join(row))
        shared_numbers = (extract_values(both) | new_values) & read_row_values(row)

        if not shared_numbers & new_values:
            return 0, len(shared_words)
        return len(shared_numbers), len(shared_words)

    def _find_only_named_row(self, scores: list[tuple[int, int]]) -> int | None:
        question_words = {word for word in find_words(self.question) if len(word) >= SHORTEST_NAMING_WORD}

        named_rows = []
        for index, row in enumerate(self.rows):
            shared_numbers, _ = scores[index]
            if shared_numbers and question_words & find_words(" ".join(row)):
                named_rows.append(index)
        return named_rows[0] if len(named_rows) == 1 else None

    def find_value_column(self, row: int) -> int | None:
        """The column with the answer's value, when only one cell of the row has it."""
        new_values = set(self.new_numbers.values())
        columns = [column for column, cell in enumerate(self.rows[row]) if new_values & extract_values(cell)]
        return columns[0] if len(columns) == 1 else None

    # ---------- The warning: the value stands in another row than the one asked about ----------

    def find_other_row(self) -> dict | None:
        """The question names the row "gypsum", but the answer's value stands only in the row for talc.

        Returns the row that was asked about, its name and the value. None when the question names no
        single row, or the answer gives several values."""
        asked = self._find_asked_row()
        if self.is_index_page or asked is None:
            return None

        row, name = asked
        value = self._find_number_elsewhere(row) if self.new_numbers else self._find_words_elsewhere(row)
        if value is None:
            return None
        return {"row": row, "name": name, "value": value}

    def _find_asked_row(self) -> tuple[int, str] | None:
        """The row the question names, by the longest cell that is written in the question."""
        names = []
        for row in self.rows:
            cells_in_question = [cell for cell in row if is_written_in(cell, self.question)]
            names.append(max(cells_in_question, key=len, default=""))

        longest = max((len(name) for name in names), default=0)
        if longest == 0:
            return None
        rows = [index for index, name in enumerate(names) if len(name) == longest]
        if len(rows) > 1:
            return None
        return rows[0], names[rows[0]]

    def _find_number_elsewhere(self, asked_row: int) -> str | None:
        if len(self.new_numbers) > 1:
            return None

        raw, value = next(iter(self.new_numbers.items()))
        if value in read_row_values(self.rows[asked_row]):
            return None
        is_elsewhere = any(value in read_row_values(row) for row in self._get_other_rows(asked_row))
        return raw if is_elsewhere else None

    def _find_words_elsewhere(self, asked_row: int) -> str | None:
        if self._find_answer_cells(self.rows[asked_row]):
            return None

        cells = {}
        for row in self._get_other_rows(asked_row):
            cells |= self._find_answer_cells(row)
        if len(cells) != 1:
            return None

        cell = next(iter(cells.values()))
        is_also_in_asked_row = is_written_in(cell, " ".join(self.rows[asked_row]))
        return None if is_also_in_asked_row else cell

    def _find_answer_cells(self, row: list[str]) -> dict[str, str]:
        """The cells of a row that the answer states and the question does not, by their plain words."""
        return {
            plain_words(cell): cell
            for cell in row
            if is_written_in(cell, self.answer) and not is_written_in(cell, self.question)
        }

    def _get_other_rows(self, row: int) -> list[list[str]]:
        return self.rows[:row] + self.rows[row + 1 :]


def find_words(text: str) -> set[str]:
    return set(WORD.findall(text.lower()))


def read_row_values(row: list[str]) -> set:
    return {value for cell in row for value in extract_values(cell)}


def plain_words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def is_written_in(cell: str, text: str) -> bool:
    """The whole cell is in the text, as words. A cell without a real word proves nothing."""
    words = plain_words(cell)
    has_real_word = re.search("[a-z]{3}", words)
    return bool(has_real_word) and f" {words} " in f" {plain_words(text)} "
