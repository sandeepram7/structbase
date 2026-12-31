"""Turns a result of the pipeline, or a saved record, into everything the page shows for an answer."""

import json

from answering.book_store import BookStore
from answering.citations import find_proof_number
from answering.page_finder import PageFinder
from answering.search import HybridSearch
from answering.spelling import SpellingSuggester
from display.evidence import find_evidence
from display.headline import find_headline
from display.messages import AnswerResponse, FoundPage, PageList, Passage
from shared.books import TABLE_POSITIONS_FILE

SHOWN_AS_IT_IS = (
    "question", "typed", "after", "answer", "status", "flags", "moves", "numbers", "cited", "timing",
    "looked_further", "off_topic",
)  # fmt: skip


class AnswerView:
    def __init__(self, store: BookStore, search: HybridSearch):
        self.store = store
        self.search = search
        self.page_finder = PageFinder(search)
        self.spelling = SpellingSuggester([f"{unit['title']} {unit['text']}" for unit in store.get_all()])
        self.table_positions = json.loads(TABLE_POSITIONS_FILE.read_text(encoding="utf-8"))

    def show(self, result: dict, record_id: str) -> AnswerResponse:
        fields = {name: result[name] for name in SHOWN_AS_IT_IS}
        fields["record_id"] = record_id
        fields["sources"] = [Passage.from_unit(unit) for unit in result["sources"]]

        if result["status"] == "pages":
            fields["page_list"] = self.list_pages(result["page_request"])
        elif result["status"] == "not_found":
            fields |= self._find_help(result["question"])
        elif result["status"] in ("verified", "corrected"):
            fields |= self._find_proof(result)
        return AnswerResponse(**fields)

    def show_record(self, record: dict) -> AnswerResponse:
        """An earlier answer, rebuilt from the audit log. Older records lack the fields that were added
        to the log after them."""
        sources = []
        for passage in record["passages"]:
            unit = self.store.get_by_id(passage["id"])
            sources.append({**unit, "found_by": passage["found_by"]})

        result = {
            "question": record["question"],
            "typed": record.get("typed") or record["question"],
            "after": record.get("after"),
            "answer": record["answer_shown"],
            "status": record["checker_status"],
            "page_request": record.get("page_request"),
            "flags": record["checker_flags"],
            "moves": record["citations_added_by_checker"],
            "numbers": record.get("numbers_checked", []),
            "looked_further": record.get("looked_further", False),
            "off_topic": record.get("off_topic", False),
            "cited": record["cited"],
            "timing": record["timing"],
            "sources": sources,
        }
        return self.show(result, record["record_id"])

    def list_pages(self, page_request: dict) -> PageList:
        found = self.page_finder.find(page_request)
        for group in ("pages", "other_words", "near"):
            found[group] = [make_found_page(page) for page in found[group]]
        return PageList(**found)

    def _find_proof(self, result: dict) -> dict:
        """What lets the engineer confirm the answer: its value, its place in the book, and the
        standards behind it."""
        question, answer = result["question"], result["answer"]
        proof = find_proof_number(answer, result["cited"], result["moves"])
        passage = result["sources"][proof - 1]
        calculated = [number["number"] for number in result["numbers"] if number.get("calculated")]
        standards, related = self.store.find_related(passage)
        return {
            "proof": proof,
            "headline": find_headline(question, answer, calculated),
            "evidence": find_evidence(question, answer, passage, self.table_positions),
            "standards": standards,
            "related": [Passage.from_unit(unit) for unit in related],
        }

    def _find_help(self, question: str) -> dict:
        """What may be wrong with the question. A corrected spelling is offered only when it makes the
        question something the books cover."""
        suggestions = self.spelling.suggest(question)
        return {
            "missing_clauses": self.store.find_missing_clauses(question),
            "did_you_mean": [suggestion for suggestion in suggestions if not self.search.is_off_topic(suggestion)],
        }


def make_found_page(page: dict) -> FoundPage:
    passages = [Passage.from_unit(unit) for unit in page["units"]]
    return FoundPage(in_title=page["in_title"], passages=passages)
