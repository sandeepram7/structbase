"""Keeps a record of every answer: one line of JSON each in logs/audit.jsonl.

A record holds everything needed to explain an answer later: which search found each passage and at
what rank, the LLM's own words, what the checker decided, the models and the timings. Feedback and
other events go to a second file, so an answer's record never changes after it is written."""

import json
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path

PASSAGE_FIELDS = ("id", "book", "clause", "title", "pdf_pages", "printed_pages", "score", "found_by")
LONGEST_CONVERSATION = 30


class AuditLog:
    def __init__(self, folder: Path, embedding_model: str):
        folder.mkdir(parents=True, exist_ok=True)
        self.answers_file = folder / "audit.jsonl"
        self.events_file = folder / "events.jsonl"
        self.embedding_model = embedding_model
        self.lock = threading.Lock()  # two answers that finish together must not mix their lines

    def record_answer(self, result: dict, typed: str, after: str | None, link_label: str | None) -> str:
        """Saves one answer and returns its record id.

        typed: what the engineer wrote, which differs from the question for a follow-up.
        after: the record id of the answer it follows."""
        record_id = uuid.uuid4().hex[:12]
        passages = [{field: passage.get(field) for field in PASSAGE_FIELDS} for passage in result["sources"]]
        entry = {
            "record_id": record_id,
            "time_utc": get_time(),
            "question": result["question"],
            "typed": typed,
            "after": after,
            "link_label": link_label,
            "page_request": result["page_request"],
            "answer_shown": result["answer"],
            "checker_status": result["status"],
            "cited": result["cited"],
            "checker_flags": result["flags"],
            "numbers_checked": result["numbers"],
            "looked_further": result["looked_further"],
            "off_topic": result["off_topic"],
            "citations_added_by_checker": result["moves"],
            "raw_llm_answer": result["raw_answer"],
            "first_attempt": result["first_attempt"],
            "passages": passages,
            "answer_model": result["model"],
            "embedding_model": self.embedding_model,
            "timing": result["timing"],
        }
        self._append(self.answers_file, entry)
        return record_id

    def record_event(self, event: dict) -> None:
        self._append(self.events_file, {"time_utc": get_time(), **event})

    def find(self, record_id: str) -> dict | None:
        if not self.answers_file.exists():
            return None

        with open(self.answers_file, encoding="utf-8") as file:
            for line in file:
                entry = json.loads(line)
                if entry["record_id"] == record_id:
                    return entry
        return None

    def find_conversation(self, record_id: str | None, longest: int = LONGEST_CONVERSATION) -> list[dict]:
        """An answer and the ones before it in the same conversation, oldest first."""
        records = []
        while record_id and len(records) < longest:
            record = self.find(record_id)
            if record is None:
                break
            records.append(record)
            record_id = record.get("after")
        records.reverse()
        return records

    def _append(self, path: Path, entry: dict) -> None:
        line = json.dumps(entry, ensure_ascii=False)
        with self.lock, open(path, "a", encoding="utf-8") as file:
            file.write(line + "\n")


def get_time() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
