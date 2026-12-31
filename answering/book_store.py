"""The passages of the books, kept in one SQLite file: finding one by its id, its words or its numbers.

Nothing here needs a model. Ranking passages for a question is done in search.py."""

import json
import re
import sqlite3

from shared.books import DATABASE_FILE, FIGURE_NUMBER, TABLE_NUMBER
from shared.config_loader import load_config

CONFIG = load_config()

# A clause number counts only after "clause", "section" or "para", or when it has two or more dots.
# A bare "4.8" is far more often a size ("72 x 72 x 4.8 mm"), and an exact match goes to first place,
# so a wrong one is costly.
CLAUSE_NUMBER = re.compile(
    r"""
    \b(?:clause|cl\.|section|sec\.|para(?:graph)?) \s* (\d{1,2}(?:\.\d{1,3}){1,5}) \b   # "clause 4.8"
    |
    (?<![\d.]) (\d{1,2}(?:\.\d{1,3}){2,5}) \b                # a bare number with 2 or more dots: "3.9.7"
    (?![\d.]*\s*(?:mm|cm|m|kg|kn|n|mpa)\b)                  # that is not a measurement
    """,
    re.IGNORECASE | re.VERBOSE,
)
IS_CODE = re.compile(r"\bIS\s*[:\-]?\s*(\d{3,5})", re.IGNORECASE)
INDEX_PAGE_COLUMN = "TOPIC/SUBTOPIC"  # only the pages of the books' own index have it


class BookStore:
    def __init__(self):
        self.db = sqlite3.connect(DATABASE_FILE, check_same_thread=False)

    # ---------- One passage, or all ----------

    def get_by_row(self, row_number: int) -> dict:
        """The passage whose vector is at the same row of the vectors file."""
        row = self.db.execute("select json from units where rowid = ?", (row_number,)).fetchone()
        return json.loads(row[0])

    def get_by_id(self, passage_id: str) -> dict | None:
        """A passage by its own id, such as "part1-t06533"."""
        row = self.db.execute("select json from units where id = ?", (passage_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def get_all(self) -> list[dict]:
        return self._read_passages("select json from units")

    # ---------- For the search: row numbers, best first ----------

    def find_exact(self, question: str) -> list[int]:
        """Passages whose clause, table, figure or IS code number the question names."""
        rows = []
        for number in TABLE_NUMBER.findall(question):
            rows += self.db.execute("select rowid from units where table_no = ?", (number,))
        for number in FIGURE_NUMBER.findall(question):
            rows += self.db.execute("select rowid from units where figure_no = ?", (number,))
        for number in find_clause_numbers(question):
            rows += self.db.execute("select rowid from units where clause = ? and type = 'clause'", (number,))
        for number in IS_CODE.findall(question):
            rows += self.db.execute("select rowid from units where refs like ?", (f"%IS%{number}%",))

        row_numbers = list(dict.fromkeys(row[0] for row in rows))  # without repeats, in the same order
        return row_numbers[: CONFIG["max_exact_matches"]]

    def find_by_keyword(self, question: str) -> list[int]:
        """Passages with any word of the question, ranked by BM25: rare words count for more."""
        words = re.findall(r"[A-Za-z0-9]+", question)
        if not words:
            return []

        rows = self.db.execute(
            "select rowid from fts where fts match ? order by bm25(fts) limit ?",
            (join_words(words, "OR"), CONFIG["candidates_per_search_method"]),
        )
        return [row[0] for row in rows]

    # ---------- For the rest of the app ----------

    def find_missing_clauses(self, question: str) -> list[str]:
        """Clause numbers the question names that the books do not have, not even as a section."""
        query = """
            select 1 from units
            where clause = ? or clause like ? or json_extract(json, '$.section') like ?
            limit 1"""

        missing = []
        for number in find_clause_numbers(question):
            is_known = self.db.execute(query, (number, f"{number}.%", f"{number} %")).fetchone()
            if not is_known and number not in missing:
                missing.append(number)
        return missing

    def find_tables(self, query: str) -> list[dict]:
        """Tables for a few typed words, best first."""
        # "3.7" stays whole: apart, 3 and 7 are in most tables
        words = re.findall(r"[A-Za-z0-9]+(?:\.[A-Za-z0-9]+)*", query)
        if not words:
            return []

        # One of the words is enough only when no table has them all
        tables = self._find_tables_with(join_words(words, "AND")) or self._find_tables_with(join_words(words, "OR"))
        return sorted(tables, key=lambda table: rank_table(table, words), reverse=True)

    def _find_tables_with(self, expression: str) -> list[dict]:
        return self._read_passages(
            "select json from fts join units on units.rowid = fts.rowid"
            " where fts match ? and type = 'table' order by bm25(fts) limit ?",
            (expression, CONFIG["tables_listed"]),
        )

    def find_mentions(self, expression: str) -> list[tuple[dict, bool]]:
        """Every passage that matches a full text expression, and whether its title matches too."""
        if not expression:
            return []

        passages = self._read_passages(
            "select json from fts join units on units.rowid = fts.rowid where fts match ? order by units.rowid",
            (expression,),
        )
        titles = [passage["title"] for passage in passages]
        matching_titles = find_matching_titles(titles, expression)
        return [(passage, number in matching_titles) for number, passage in enumerate(passages)]

    def find_related(self, passage: dict) -> tuple[list[str], list[dict]]:
        """The IS codes a passage names, and the other passages that name one of them."""
        codes = [reference for reference in passage.get("refs", []) if reference.startswith("IS")]

        # A passage with many codes is a list of standards, and is not about any of them
        if not codes or len(codes) > CONFIG["most_codes_for_related"]:
            return [], []

        condition = " or ".join("refs || ' ' like ?" for _ in codes)
        patterns = [f"%{code} %" for code in codes]
        related = self._read_passages(
            f"select json from units where ({condition}) and id != ? and type != 'figure' limit ?",
            (*patterns, passage["id"], CONFIG["related_listed"]),
        )
        return codes, related

    def _read_passages(self, query: str, values: tuple = ()) -> list[dict]:
        return [json.loads(row[0]) for row in self.db.execute(query, values)]


def find_clause_numbers(question: str) -> list[str]:
    """ "Explain clause 3.9.7" -> ["3.9.7"]. The number of a table or figure is not a clause."""
    question = TABLE_NUMBER.sub("", FIGURE_NUMBER.sub("", question))
    return [after_word or bare for after_word, bare in CLAUSE_NUMBER.findall(question)]


def join_words(words: list[str], operator: str) -> str:
    """["flat", "roof"] -> '"flat" OR "roof"'. The quotes keep typed text from being read as search syntax."""
    return f" {operator} ".join(f'"{word}"' for word in words)


def rank_table(table: dict, words: list[str]) -> tuple[bool, bool, int]:
    """Higher is better: the table whose number was typed, then real tables, then words in the title."""
    own_numbers = (table.get("table_no"), table["clause"])
    is_named = any("." in word and word in own_numbers for word in words)
    is_index_page = INDEX_PAGE_COLUMN in table["columns"]
    words_in_title = sum(word.lower() in table["title"].lower() for word in words)
    return is_named, not is_index_page, words_in_title


def find_matching_titles(titles: list[str], expression: str) -> set[int]:
    """Which titles match. A small search index of the titles alone applies the same word rules."""
    db = sqlite3.connect(":memory:")
    db.execute("create virtual table titles using fts5(title, tokenize='porter unicode61')")
    db.executemany("insert into titles(rowid, title) values (?, ?)", enumerate(titles))
    matching = {row[0] for row in db.execute("select rowid from titles where titles match ?", (expression,))}
    db.close()
    return matching
