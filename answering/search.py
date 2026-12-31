"""Finds the passages that fit a question best, by joining three searches.

  exact    the clause, table, figure and IS code numbers that the question names
  keyword  the same words
  meaning  a similar meaning, even in other words

Each search gives a ranked list. The lists are joined by rank, because their scores are on different
scales. Every result says which search found it and at what rank, for the audit trail."""

import numpy as np

from answering.book_store import BookStore
from shared.books import VECTORS_FILE
from shared.config_loader import load_config
from shared.embedder import Embedder

CONFIG = load_config()
ALL_METHODS = ("exact", "keyword", "meaning")


class HybridSearch:
    def __init__(self, store: BookStore, embedder: Embedder):
        self.store = store
        self.embedder = embedder
        self.vectors = np.load(VECTORS_FILE)  # row n belongs to row n of the database

    def search(
        self,
        question: str,
        top_k: int = CONFIG["passages_per_answer"],
        methods: tuple[str, ...] = ALL_METHODS,
        use_seat_rule: bool = True,
    ) -> list[dict]:
        """The best passages, best first. The evaluation switches methods and the seat rule off, to
        measure what each part adds."""
        rankings = {method: self._run_method(method, question) for method in methods}
        scores = add_up_scores(rankings)

        best_rows = sorted(scores, key=scores.get, reverse=True)[:top_k]
        if use_seat_rule:
            best_rows = keep_first_choices(best_rows, rankings)

        results = []
        for row in best_rows:
            passage = self.store.get_by_row(row)
            passage["score"] = round(scores[row], 4)
            passage["found_by"] = find_ranks(row, rankings)
            results.append(passage)
        return results

    def _run_method(self, method: str, question: str) -> list[int]:
        if method == "exact":
            return self.store.find_exact(question)
        if method == "keyword":
            return self.store.find_by_keyword(question)
        return self.find_by_meaning(question)

    def find_by_meaning(self, question: str) -> list[int]:
        similarities = self._compare_with_all(question)
        best_first = np.argsort(-similarities)
        return best_first[: CONFIG["candidates_per_search_method"]].tolist()

    def is_off_topic(self, question: str) -> bool:
        """True when even the closest passage is far from the question: "Who won the cricket match?"."""
        if self.store.find_exact(question):
            return False
        return bool(self._compare_with_all(question).max() < CONFIG["off_topic_below"])

    def _compare_with_all(self, question: str) -> np.ndarray:
        """The cosine similarity of the question to every passage."""
        return self.vectors @ self.embedder.embed_question(question)


def add_up_scores(rankings: dict[str, list[int]]) -> dict[int, float]:
    """Reciprocal rank fusion: a passage gets 1 / (60 + rank) from every search that found it."""
    scores = {}
    for method, rows in rankings.items():
        # A clause or table the question names must never be outranked
        bonus = CONFIG["exact_match_bonus"] if method == "exact" else 0
        for rank, row in enumerate(rows, start=1):
            points = bonus + 1 / (CONFIG["rrf_k"] + rank)
            scores[row] = scores.get(row, 0) + points
    return scores


def keep_first_choices(best_rows: list[int], rankings: dict[str, list[int]]) -> list[int]:
    """The seat rule: the first choice of the meaning and of the keyword search always gets a place.

    Without it, a passage that both searches rank low can beat one that a single search ranks first.
    Sometimes only one of them can find the right passage: keyword search knows brand names, and
    meaning search knows that "pounds" is "lb"."""
    missing = []
    for method in ("meaning", "keyword"):
        ranking = rankings.get(method)
        if not ranking:
            continue
        first_choice = ranking[0]
        if first_choice not in best_rows and first_choice not in missing:
            missing.append(first_choice)

    places_left = len(best_rows) - len(missing)
    return best_rows[:places_left] + missing


def find_ranks(row: int, rankings: dict[str, list[int]]) -> dict[str, int]:
    """{"exact": 1, "meaning": 4}: which searches found a passage, and at what rank."""
    return {method: rows.index(row) + 1 for method, rows in rankings.items() if row in rows}
