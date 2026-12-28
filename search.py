"""Hybrid search over the parsed units: exact lookup + keyword search + meaning search.

  python search.py build      builds index/units.db (SQLite full text search) and index/emb.npy (vectors)

Three ways to find a unit, merged with reciprocal rank fusion (RRF):
  exact    clause, table and figure numbers and IS codes named in the question
  keyword  BM25 over the unit text (SQLite FTS5, built into Python)
  meaning  cosine similarity of qwen3-embedding vectors (served by Ollama, offline)
Every result records which method found it and at what rank: that is the audit trail."""

import json
import logging
import re
import sqlite3
import sys

import numpy as np

from config_loader import PROJECT_DIR, load_config
from ollama_client import OllamaClient

CONFIG = load_config()
INDEX_DIR = PROJECT_DIR / "index"
UNITS_FILE = PROJECT_DIR / "parsed" / "units.jsonl"
SEARCH_METHODS = ("exact", "keyword", "meaning")
logger = logging.getLogger(__name__)

# A clause number counts only when the question says "clause", "section" or "para" before it, or
# when it has two or more dots. A bare "4.8" is far more often a size ("72 x 72 x 4.8 mm") than a
# clause, and an exact match jumps to first place, so a wrong one is costly.
CLAUSE_NUMBER = re.compile(
    r"""
    \b(?:clause|cl\.|section|sec\.|para(?:graph)?) \s* (\d{1,2}(?:\.\d{1,3}){1,5}) \b   # "clause 4.8"
    |
    (?<![\d.]) (\d{1,2}(?:\.\d{1,3}){2,5}) \b                # or a bare number with 2+ dots: "3.9.7"
    (?![\d.]*\s*(?:mm|cm|m|kg|kn|n|mpa)\b)                  # that is not a measurement
    """,
    re.IGNORECASE | re.VERBOSE,
)
TABLE_NUMBER = re.compile(r"Table\s+(\d{1,2}\.\d{1,3})", re.IGNORECASE)
FIGURE_NUMBER = re.compile(r"Fig(?:ure|\.)?\s+(\d{1,2}\.\d{1,3})", re.IGNORECASE)
IS_CODE = re.compile(r"\bIS\s*[:\-]?\s*(\d{3,5})", re.IGNORECASE)


def find_clause_numbers(question: str) -> list[str]:
    """Clause numbers named in a question: "Explain clause 3.9.7" -> ["3.9.7"]."""
    return [named or bare for named, bare in CLAUSE_NUMBER.findall(question)]


def make_search_text(unit: dict) -> str:
    """What gets indexed: the unit text plus where it sits, so "retaining wall sliding" can match a
    clause whose own text never repeats the section name."""
    where = f"Clause {unit['clause']} {unit['title']}" if unit["clause"] else unit["title"]
    return f"{unit['section'] or ''} | {where}\n{unit.get('context', '')}\n{unit['text']}"


def embed_normalised(client: OllamaClient, texts: list[str]) -> np.ndarray:
    """Unit length vectors, so a dot product is the cosine similarity."""
    vectors = np.array(client.embed(CONFIG["embedding_model"], texts), dtype=np.float32)
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def build_index() -> None:
    INDEX_DIR.mkdir(exist_ok=True)
    with open(UNITS_FILE, encoding="utf-8") as file:
        units = [json.loads(line) for line in file]

    db_path = INDEX_DIR / "units.db"
    db_path.unlink(missing_ok=True)
    db = sqlite3.connect(db_path)
    db.execute(
        "create table units(rowid integer primary key, id text unique, type text, book text,"
        " clause text, table_no text, figure_no text, refs text, json text)"
    )
    # porter stemming: "walls" matches "wall"
    db.execute("create virtual table fts using fts5(body, tokenize='porter unicode61')")
    for row_number, unit in enumerate(units):
        db.execute(
            "insert into units values(?,?,?,?,?,?,?,?,?)",
            (
                row_number,
                unit["id"],
                unit["type"],
                unit["book"],
                unit["clause"],
                unit.get("table_no"),
                unit.get("figure_no"),
                " ".join(unit.get("refs", [])),
                json.dumps(unit, ensure_ascii=False),
            ),
        )
        db.execute("insert into fts(rowid, body) values(?,?)", (row_number, make_search_text(unit)))
    db.commit()

    client = OllamaClient(CONFIG["ollama_url"], CONFIG["llm_timeout_seconds"])
    batch_size = CONFIG["embedding_batch_size"]
    batches = []
    for start in range(0, len(units), batch_size):
        texts = [make_search_text(unit) for unit in units[start : start + batch_size]]
        batches.append(embed_normalised(client, texts))
        logger.info("embedded %d of %d units", min(start + batch_size, len(units)), len(units))
    np.save(INDEX_DIR / "emb.npy", np.vstack(batches))  # row i belongs to units.rowid i
    logger.info("index built: %d units", len(units))


class SearchIndex:
    def __init__(self):
        self.db = sqlite3.connect(INDEX_DIR / "units.db", check_same_thread=False)
        self.embeddings = np.load(INDEX_DIR / "emb.npy")
        self.client = OllamaClient(CONFIG["ollama_url"], CONFIG["llm_timeout_seconds"])

    def get_unit(self, unit_id: int) -> dict:
        row = self.db.execute("select json from units where rowid=?", (unit_id,)).fetchone()
        return json.loads(row[0])

    def get_unit_by_name(self, name: str) -> dict | None:
        """A unit by its own id, like "part1-t06533"."""
        row = self.db.execute("select json from units where id=?", (name,)).fetchone()
        return json.loads(row[0]) if row else None

    def find_tables(self, query: str) -> list[dict]:
        """Tables for a few typed words, best first. No LLM and no embedding: it answers at once.
        First the table whose own number or clause was typed, then those with the words in their title.
        Pages of the books' own index come last."""
        words = re.findall(r"[A-Za-z0-9]+(?:\.[A-Za-z0-9]+)*", query)  # "3.7" stays whole: 3 and 7 apart are in most tables
        for joiner in (" AND ", " OR "):  # any word is enough only when no table has them all
            match = joiner.join(f'"{word}"' for word in words)
            rows = (
                words
                and self.db.execute(
                    "select json from fts join units on units.rowid = fts.rowid"
                    " where fts match ? and type = 'table' order by bm25(fts) limit ?",
                    (match, CONFIG["tables_listed"]),
                ).fetchall()
            )
            if rows:
                break
        tables = [json.loads(row[0]) for row in rows or []]

        def closeness(table: dict) -> tuple[bool, bool, int]:
            is_named = any("." in word and word in (table.get("table_no"), table["clause"]) for word in words)
            is_index_page = "TOPIC/SUBTOPIC" in table["columns"]
            return is_named, not is_index_page, sum(word.lower() in table["title"].lower() for word in words)

        return sorted(tables, key=closeness, reverse=True)

    def find_mentions(self, expression: str) -> list[tuple[dict, bool]]:
        """Every piece matching an FTS expression, and whether its own title matches too."""
        if not expression:
            return []
        rows = self.db.execute(
            "select json from fts join units on units.rowid = fts.rowid where fts match ? order by units.rowid",
            (expression,),
        ).fetchall()
        units = [json.loads(row[0]) for row in rows]
        titles = sqlite3.connect(":memory:")  # the same word rules, applied to the titles alone
        titles.execute("create virtual table t using fts5(title, tokenize='porter unicode61')")
        titles.executemany("insert into t(rowid, title) values (?, ?)", enumerate(unit["title"] for unit in units))
        in_title = {row[0] for row in titles.execute("select rowid from t where t match ?", (expression,))}
        titles.close()
        return [(unit, number in in_title) for number, unit in enumerate(units)]

    def find_related(self, unit: dict) -> tuple[list[str], list[dict]]:
        """The IS codes a passage names, and the other places in the books that name the same ones.
        A passage naming many codes is a list of standards, not about any of them, so it gets none."""
        codes = [ref for ref in unit.get("refs", []) if ref.startswith("IS")]
        if not codes or len(codes) > CONFIG["most_codes_for_related"]:
            return [], []
        condition = " or ".join("refs || ' ' like ?" for _ in codes)
        rows = self.db.execute(
            f"select json from units where ({condition}) and id != ? and type != 'figure' limit ?",
            (*(f"%{code} %" for code in codes), unit["id"], CONFIG["related_listed"]),
        )
        return codes, [json.loads(row[0]) for row in rows]

    def all_units(self) -> list[dict]:
        return [json.loads(row[0]) for row in self.db.execute("select json from units")]

    def find_exact(self, question: str) -> list[int]:
        """Units whose clause, table, figure or IS code number the question names."""
        rows = []
        for number in TABLE_NUMBER.findall(question):
            rows += self.db.execute("select rowid from units where table_no=?", (number,)).fetchall()
        for number in FIGURE_NUMBER.findall(question):
            rows += self.db.execute("select rowid from units where figure_no=?", (number,)).fetchall()
        # "Table 1.10" must not also be read as clause 1.10
        question_without_tables = TABLE_NUMBER.sub("", FIGURE_NUMBER.sub("", question))
        for number in find_clause_numbers(question_without_tables):
            rows += self.db.execute("select rowid from units where clause=? and type='clause'", (number,)).fetchall()
        for number in IS_CODE.findall(question):
            rows += self.db.execute("select rowid from units where refs like ?", (f"%IS%{number}%",)).fetchall()
        unique_ids = list(dict.fromkeys(row[0] for row in rows))
        return unique_ids[: CONFIG["max_exact_matches"]]

    def find_missing_clauses(self, question: str) -> list[str]:
        """Clause numbers the question names that the books do not have, not even as a section."""
        numbers = dict.fromkeys(find_clause_numbers(TABLE_NUMBER.sub("", FIGURE_NUMBER.sub("", question))))
        known = "select 1 from units where clause = ? or clause like ? or json_extract(json, '$.section') like ? limit 1"
        return [n for n in numbers if not self.db.execute(known, (n, f"{n}.%", f"{n} %")).fetchone()]

    def find_by_keyword(self, question: str) -> list[int]:
        words = re.findall(r"[A-Za-z0-9]+", question)
        if not words:
            return []
        # each word quoted, so text typed by a user cannot inject full text search syntax
        match = " OR ".join(f'"{word}"' for word in words)
        rows = self.db.execute(
            "select rowid from fts where fts match ? order by bm25(fts) limit ?",
            (match, CONFIG["candidates_per_search_method"]),
        )
        return [row[0] for row in rows]

    def find_by_meaning(self, question: str) -> list[int]:
        question_vector = embed_normalised(self.client, [CONFIG["query_instruction"] + question])[0]
        similarities = self.embeddings @ question_vector
        best_first = np.argsort(-similarities)[: CONFIG["candidates_per_search_method"]]
        return [int(unit_id) for unit_id in best_first]

    def is_off_topic(self, question: str) -> bool:
        """Nothing in the books is even close: "Who won the cricket match?". Reading would only cost time."""
        if self.find_exact(question):
            return False
        vector = embed_normalised(self.client, [CONFIG["query_instruction"] + question])[0]
        return bool((self.embeddings @ vector).max() < CONFIG["off_topic_below"])

    def search(
        self,
        question: str,
        top_k: int | None = None,
        methods: tuple[str, ...] = SEARCH_METHODS,
        use_seat_rule: bool = True,
    ) -> list[dict]:
        """The top_k units for a question, best first. methods and use_seat_rule exist so the
        retrieval test can switch parts off and measure what each one adds."""
        top_k = top_k or CONFIG["passages_per_answer"]
        finders = {"exact": self.find_exact, "keyword": self.find_by_keyword, "meaning": self.find_by_meaning}
        ranked_ids = {method: finders[method](question) for method in methods}

        scores, found_by = {}, {}
        for method, unit_ids in ranked_ids.items():
            # a clause or table the question names gets a head start, so it is never outranked
            bonus = CONFIG["exact_match_bonus"] if method == "exact" else 0
            for rank, unit_id in enumerate(unit_ids, start=1):
                scores[unit_id] = scores.get(unit_id, 0) + bonus + 1 / (CONFIG["rrf_k"] + rank)
                found_by.setdefault(unit_id, {})[method] = rank

        top_ids = sorted(scores, key=scores.get, reverse=True)[:top_k]
        if use_seat_rule:
            top_ids = self._apply_seat_rule(top_ids, ranked_ids, top_k)
        return [
            {**self.get_unit(unit_id), "score": round(scores[unit_id], 4), "found_by": found_by[unit_id]}
            for unit_id in top_ids
        ]

    @staticmethod
    def _apply_seat_rule(top_ids: list[int], ranked_ids: dict, top_k: int) -> list[int]:
        """Each method's own first choice always stays in the top k.

        Fusion alone lets two lukewarm agreements beat one confident pick: meaning search ranks the
        kg/lb table first but keyword search misses it ("lb", not "pounds"), while keyword search
        alone finds brand names like "Snowcem" that meaning search does not know.
        Measured in evals/eval_retrieval.py."""
        first_choices = [ranked_ids[method][0] for method in ("meaning", "keyword") if ranked_ids.get(method)]
        missing = []
        for unit_id in first_choices:
            if unit_id not in top_ids and unit_id not in missing:
                missing.append(unit_id)
        return top_ids[: top_k - len(missing)] + missing


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if sys.argv[1:] != ["build"]:
        sys.exit("usage: python search.py build")
    build_index()
