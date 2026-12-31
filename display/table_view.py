"""The tables of the books as data, for the page and for other software. No LLM is involved."""

import csv
import io

from answering.book_store import BookStore
from answering.passage_label import make_display_label
from display.messages import Passage


class TableView:
    def __init__(self, store: BookStore, table_positions: dict):
        self.store = store
        self.table_positions = table_positions

    def find(self, query: str) -> list[dict]:
        """Tables that match a few words, best first."""
        return [
            {
                "id": table["id"],
                "title": table["title"],
                "label": make_display_label(table),
                "columns": table["columns"],
                "row_count": len(table["rows"]),
            }
            for table in self.store.find_tables(query)
        ]

    def show(self, table_id: str) -> dict | None:
        """One table: its columns and rows, its source, and where each row is on the page."""
        table = self._get_table(table_id)
        if table is None:
            return None
        return {
            "source": Passage.from_unit(table),
            "columns": table["columns"],
            "rows": table["rows"],
            "mixed_rows": self._get_mixed_rows(table_id),
            "position": self.table_positions.get(table_id),
        }

    def make_csv(self, table_id: str) -> str | None:
        """The table for a spreadsheet. Every row carries its source, and a warning when the OCR read
        it from two printed lines, so a value never travels without them."""
        table = self._get_table(table_id)
        if table is None:
            return None

        label = make_display_label(table)
        mixed_rows = self._get_mixed_rows(table_id)
        file = io.StringIO()
        writer = csv.writer(file)
        writer.writerow([*table["columns"], "source", "warning"])
        for number, row in enumerate(table["rows"]):
            warning = "check against the scan" if number in mixed_rows else ""
            writer.writerow([*row, label, warning])
        return file.getvalue()

    def _get_table(self, table_id: str) -> dict | None:
        unit = self.store.get_by_id(table_id)
        is_table = unit is not None and unit["type"] == "table"
        return unit if is_table else None

    def _get_mixed_rows(self, table_id: str) -> list[int]:
        position = self.table_positions.get(table_id)
        return position["mixed"] if position else []
