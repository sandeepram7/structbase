"""What a new question may need from the answers before it. Everything is read from the audit log, so
the server keeps no conversation in memory."""

from answering.book_store import BookStore
from answering.citations import find_proof_number
from answering.passage_label import make_name_for_question
from audit_log import AuditLog
from shared.config_loader import load_config

CONFIG = load_config()
USABLE = ("verified", "corrected", "pages")


class Conversation:
    """The conversation that ends with one answer. Without a record id it is empty."""

    def __init__(self, audit_log: AuditLog, store: BookStore, last_record_id: str | None):
        self.store = store
        self.records = audit_log.find_conversation(last_record_id)

    def get_last_turns(self) -> list[dict]:
        """The last few questions, answers and sources, for understanding a follow-up."""
        turns = []
        for record in self.records[-CONFIG["earlier_questions_read"] :]:
            # An answer that failed the check must not pass its numbers on to the next question
            answer = record["answer_shown"] if is_usable(record) else "not found"
            turns.append({"question": record["question"], "answer": answer, "source": self._name_source(record)})
        return turns

    def get_passages_just_read(self) -> list[str]:
        if not self.records:
            return []
        return [passage["id"] for passage in self.records[-1]["passages"]]

    def get_known_topics(self) -> list[dict]:
        topics = []
        for record in self.records:
            if record.get("page_request"):
                topics += record["page_request"]["topics"]
        return topics

    def _name_source(self, record: dict) -> str | None:
        """The clause or table an answer came from, as an engineer would write it."""
        if not record["cited"] or not is_usable(record):
            return None
        number = find_proof_number(record["answer_shown"], record["cited"], record["citations_added_by_checker"])
        passage = self.store.get_by_id(record["passages"][number - 1]["id"])
        return make_name_for_question(passage)


def is_usable(record: dict) -> bool:
    return record["checker_status"] in USABLE
