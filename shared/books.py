"""The three books, where their files are, and how they number their tables and figures."""

import re
from pathlib import Path

from shared.config_loader import PROJECT_DIR

BOOK_NAMES = {"part1": "Part 1", "part2": "Part 2", "part3": "Part 3"}

OCR_DIR = PROJECT_DIR / "ocr_out"
UNITS_FILE = PROJECT_DIR / "parsed" / "units.jsonl"
STATS_FILE = PROJECT_DIR / "parsed" / "stats.txt"
DATABASE_FILE = PROJECT_DIR / "index" / "units.db"
VECTORS_FILE = PROJECT_DIR / "index" / "emb.npy"
TABLE_POSITIONS_FILE = PROJECT_DIR / "index" / "table_positions.json"

TABLE_NUMBER = re.compile(r"Table\s+(\d{1,2}\.\d{1,3})", re.IGNORECASE)
FIGURE_NUMBER = re.compile(r"Fig(?:ure|\.)?\s+(\d{1,2}\.\d{1,3})", re.IGNORECASE)


def get_pdf_path(book: str) -> Path:
    part = book.removeprefix("part")
    return PROJECT_DIR / f"Indian railway cilivil engg part {part}.pdf"
