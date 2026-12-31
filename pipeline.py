"""Answers a question from the books: find the passages, write the answer, check it.

  python pipeline.py "your question"
  python pipeline.py "your question" --cpu 2     (without the graphics card, on 2 processor cores)

This file only puts the steps in order. Each step has its own file in answering/."""

import argparse
import time

from answering.answer_writer import AnswerWriter
from answering.book_store import BookStore
from answering.checker import AnswerChecker
from answering.page_finder import PageFinder, describe
from answering.page_request import PageRequestReader
from answering.passage_label import make_label
from answering.prompts import NOT_FOUND_REPLY
from answering.search import HybridSearch
from answering.second_try import ask_what_is_right, make_correction_messages
from shared.config_loader import load_config
from shared.embedder import Embedder
from shared.ollama_client import OllamaClient

CONFIG = load_config()


class AnswerPipeline:
    def __init__(self, store: BookStore, search: HybridSearch, writer: AnswerWriter):
        self.search = search
        self.writer = writer
        self.page_requests = PageRequestReader(writer, store)
        self.page_finder = PageFinder(search)

    def answer(
        self,
        question: str,
        look_further: bool = False,
        known_topics: list[dict] | None = None,
        just_read: list[str] | None = None,
    ) -> dict:
        """look_further: read the passages ranked after the best ones, because those did not answer.
        known_topics: topics that pages were listed for earlier in the conversation.
        just_read: ids of the passages the last answer was written from, in their order."""
        started = time.time()

        if not look_further:
            page_request = self.page_requests.read(question, known_topics or [])
            if page_request:
                return self._list_pages(question, page_request, started)

        passages = self.find_passages(question, look_further)
        passages = keep_reading_order(passages, just_read or [])
        if not look_further and self.search.is_off_topic(question):
            return self._refuse_off_topic(question, passages, started)

        draft = self._write_and_check(question, passages)
        return self._make_result(question, started, sources=passages, looked_further=look_further, **draft)

    def find_passages(self, question: str, look_further: bool = False) -> list[dict]:
        best = self.search.search(question)
        if not look_further:
            return best

        # For an off-topic question even the best passages were not read
        was_read = not self.search.is_off_topic(question)
        already_read = {passage["id"] for passage in best} if was_read else set()

        wanted = CONFIG["look_further_passages"]
        ranked = self.search.search(question, top_k=len(best) + wanted)
        passages = [passage for passage in ranked if passage["id"] not in already_read][:wanted]
        return self._drop_what_does_not_fit(question, passages)

    def _drop_what_does_not_fit(self, question: str, passages: list[dict]) -> list[dict]:
        """Drops the lowest ranked passages until the LLM can read the rest in one go."""
        while len(passages) > 1 and not self.writer.fits(self.writer.make_first_messages(question, passages)):
            passages = passages[:-1]
        return passages

    # ---------- Writing and checking, with one second try ----------

    def _write_and_check(self, question: str, passages: list[dict]) -> dict:
        checker = AnswerChecker(question, passages)
        messages = self.writer.make_first_messages(question, passages)
        text, timing = self.writer.write(messages)
        first = {"raw_answer": text, "check": checker.check(text), "timing": timing, "first_attempt": None}

        status = first["check"]["status"]
        if status == "unverified":
            return self._try_to_correct(first, messages, checker)
        if status == "not_found":
            return self._try_as_statement(first, question, passages, checker)
        return first

    def _try_to_correct(self, first: dict, messages: list[dict], checker: AnswerChecker) -> dict:
        """The second answer counts even if it fails too: then it is shown as unverified."""
        flags = first["check"]["flags"]
        retry = make_correction_messages(messages, first["raw_answer"], flags)
        text, retry_timing = self.writer.write(retry)

        first_attempt = {"answer": first["raw_answer"], "flags": flags, "retry_timing": retry_timing}
        return {**first, "raw_answer": text, "check": checker.check(text), "first_attempt": first_attempt}

    def _try_as_statement(self, first: dict, question: str, passages: list[dict], checker: AnswerChecker) -> dict:
        """Asks what is right instead, in case the question contains a wrong fact. The second answer counts
        only if it passes the check: a refusal is safer than a doubtful correction."""
        statement = ask_what_is_right(question)
        text, retry_timing = self.writer.write(self.writer.make_first_messages(statement, passages))
        if NOT_FOUND_REPLY in text.upper():  # even after an explanation: the reply contradicts itself
            return first

        check = checker.check(text)
        if check["status"] not in ("verified", "corrected"):
            return first

        first_attempt = {
            "answer": first["raw_answer"],
            "flags": [],
            "asked_again": statement,
            "retry_timing": retry_timing,
        }
        return {**first, "raw_answer": text, "check": check, "first_attempt": first_attempt}

    # ---------- The three kinds of result ----------

    def _list_pages(self, question: str, page_request: dict, started: float) -> dict:
        """The pages are found by code, so there is nothing for the checker to do."""
        text = describe(self.page_finder.find(page_request))
        check = {"status": "pages", "answer": text}
        return self._make_result(question, started, check=check, page_request=page_request)

    def _refuse_off_topic(self, question: str, passages: list[dict], started: float) -> dict:
        """Nothing in the books is close, so reading the passages would only cost time."""
        check = {"status": "not_found", "answer": ""}
        return self._make_result(question, started, check=check, sources=passages, off_topic=True)

    def _make_result(
        self,
        question: str,
        started: float,
        check: dict,
        raw_answer: str | None = None,
        sources: list[dict] | None = None,
        page_request: dict | None = None,
        first_attempt: dict | None = None,
        timing: dict | None = None,
        looked_further: bool = False,
        off_topic: bool = False,
    ) -> dict:
        """Every kind of result has the same fields, so the page and the audit log need no special cases."""
        return {
            "question": question,
            "page_request": page_request,
            "raw_answer": raw_answer,
            "answer": check["answer"],
            "status": check["status"],
            "flags": check.get("flags", []),
            "moves": check.get("moves", []),
            "numbers": check.get("numbers", []),
            "cited": check.get("cited", []),
            "sources": sources or [],
            "looked_further": looked_further,
            "off_topic": off_topic,
            "model": self.writer.model,
            "first_attempt": first_attempt,
            "timing": {"total_s": round(time.time() - started, 1), **(timing or {})},
        }


def keep_reading_order(passages: list[dict], just_read: list[str]) -> list[dict]:
    """The same passages, with those the LLM has just read first and in the order it read them.

    Ollama remembers what it has read up to the first difference, so two swapped passages would make it
    read almost everything again. When the best passage is a new one, the question has moved on and the
    order stays as it is."""
    if not passages or passages[0]["id"] not in just_read:
        return passages

    read_before = [passage for passage in passages if passage["id"] in just_read]
    new = [passage for passage in passages if passage["id"] not in just_read]
    read_before.sort(key=lambda passage: just_read.index(passage["id"]))
    return read_before + new


def build_pipeline(cpu_threads: int | None = None) -> AnswerPipeline:
    """Connects the parts: the books, the search and the LLM."""
    client = OllamaClient(CONFIG["ollama_url"], CONFIG["llm_timeout_seconds"])
    store = BookStore()
    search = HybridSearch(store, Embedder(client))
    writer = AnswerWriter(client, cpu_threads)
    return AnswerPipeline(store, search, writer)


def main() -> None:
    parser = argparse.ArgumentParser(description="Answer a question from the books.")
    parser.add_argument("question")
    parser.add_argument("--cpu", type=int, metavar="CORES", help="use only the processor, with this many cores")
    arguments = parser.parse_args()

    result = build_pipeline(arguments.cpu).answer(arguments.question)
    print(result["answer"], "\n")
    for number in result["cited"]:
        print(f"[{number}] {make_label(result['sources'][number - 1])}")
    print(result["status"], result["timing"])


if __name__ == "__main__":
    main()
