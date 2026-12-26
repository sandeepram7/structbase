"""Keeps a record of every answer the web app gives: one JSON object per line in logs/audit.jsonl.

A record holds everything needed to explain an answer later: the question, which search found each
passage and at what rank, the LLM's raw words, the first attempt if the checker made it retry, the
checker's verdict and any citation it added, the models used and the timings. The page shows each
answer's record id, so "how did it produce this?" can always be traced back."""

import json
import threading
import uuid
from datetime import datetime, UTC
from pathlib import Path

PASSAGE_FIELDS = ("id", "book", "clause", "title", "pdf_pages", "printed_pages", "score", "found_by")


class AuditLog:
    def __init__(self, path: Path, embedding_model: str):
        self.path = path
        self.events_path = path.with_name("events.jsonl")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.embedding_model = embedding_model
        self.lock = threading.Lock()  # two answers finishing together must not interleave their lines

    def record(self, result: dict) -> str:
        """Appends one answer and returns its record id."""
        record_id = uuid.uuid4().hex[:12]
        entry = {
            "record_id": record_id,
            "time_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "question": result["question"],
            "typed": result["typed"],
            "after": result["after"],
            "link_label": result["link_label"],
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
            "passages": [{field: passage.get(field) for field in PASSAGE_FIELDS} for passage in result["sources"]],
            "answer_model": result["model"],
            "embedding_model": self.embedding_model,
            "timing": result["timing"],
        }
        self._append(self.path, entry)
        return record_id

    def record_event(self, event: dict) -> None:
        """What a visitor did besides asking: feedback on an answer, Stop, a table or an audit trail opened.
        Kept apart from the answers, so that an answer's record never changes after it is written."""
        self._append(self.events_path, {"time_utc": datetime.now(UTC).isoformat(timespec="seconds"), **event})

    def _append(self, path: Path, entry: dict) -> None:
        line = json.dumps(entry, ensure_ascii=False)
        with self.lock, open(path, "a", encoding="utf-8") as file:
            file.write(line + "\n")

    def conversation(self, record_id: str, longest: int) -> list[dict]:
        """A record and the ones it followed on from, oldest first."""
        records = []
        while record_id and len(records) < longest and (record := self.find(record_id)):
            records.insert(0, record)
            record_id = record.get("after")
        return records

    def find(self, record_id: str) -> dict | None:
        """One record by its id, or None."""
        if not self.path.exists():
            return None
        with open(self.path, encoding="utf-8") as file:
            for line in file:
                entry = json.loads(line)
                if entry["record_id"] == record_id:
                    return entry
        return None
