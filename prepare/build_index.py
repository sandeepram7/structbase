"""Step 3: makes the passages searchable by words and by meaning.

  python -m prepare.build_index      (needs Ollama for the vectors)

Output: index/units.db   every passage, with a full text index of its words
        index/emb.npy    one vector per passage

Row n of both belongs to the same passage, so the two are always built together."""

import json
import logging
import sqlite3

import numpy as np

from shared.books import DATABASE_FILE, UNITS_FILE, VECTORS_FILE
from shared.config_loader import load_config
from shared.embedder import Embedder
from shared.ollama_client import OllamaClient

CONFIG = load_config()
logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    with open(UNITS_FILE, encoding="utf-8") as file:
        units = [json.loads(line) for line in file]

    DATABASE_FILE.parent.mkdir(exist_ok=True)
    build_database(units)
    build_vectors(units)
    logger.info("index built: %d units", len(units))


def build_database(units: list[dict]) -> None:
    DATABASE_FILE.unlink(missing_ok=True)
    db = sqlite3.connect(DATABASE_FILE)
    db.execute(
        "create table units(rowid integer primary key, id text unique, type text, book text,"
        " clause text, table_no text, figure_no text, refs text, json text)"
    )
    # "porter" ignores word endings, so "walls" matches "wall"
    db.execute("create virtual table fts using fts5(body, tokenize='porter unicode61')")

    for row_number, unit in enumerate(units):
        db.execute("insert into units values(?,?,?,?,?,?,?,?,?)", make_row(row_number, unit))
        db.execute("insert into fts(rowid, body) values(?,?)", (row_number, make_search_text(unit)))
    db.commit()
    db.close()


def make_row(row_number: int, unit: dict) -> tuple:
    return (
        row_number,
        unit["id"],
        unit["type"],
        unit["book"],
        unit["clause"],
        unit.get("table_no"),
        unit.get("figure_no"),
        " ".join(unit.get("refs", [])),
        json.dumps(unit, ensure_ascii=False),
    )


def build_vectors(units: list[dict]) -> None:
    embedder = Embedder(OllamaClient(CONFIG["ollama_url"], CONFIG["llm_timeout_seconds"]))
    size = CONFIG["embedding_batch_size"]

    batches = []
    for start in range(0, len(units), size):
        texts = [make_search_text(unit) for unit in units[start : start + size]]
        batches.append(embedder.embed_passages(texts))
        logger.info("embedded %d of %d units", min(start + size, len(units)), len(units))
    np.save(VECTORS_FILE, np.vstack(batches))


def make_search_text(unit: dict) -> str:
    """The text of a passage and where it sits, so that a question can match the section or title even
    when the passage itself does not repeat them."""
    place = f"Clause {unit['clause']} {unit['title']}" if unit["clause"] else unit["title"]
    return f"{unit['section'] or ''} | {place}\n{unit.get('context', '')}\n{unit['text']}"


if __name__ == "__main__":
    main()
