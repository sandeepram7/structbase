"""A question that states something wrong is asked a second time, and only then. No LLM needed.

python tests/test_wrong_statement.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from answer_writer import AnswerWriter, ask_what_is_right  # noqa: E402
from pipeline import AnswerPipeline  # noqa: E402

PASSAGE = {
    "id": "x", "type": "clause", "book": "part1", "clause": "4.4.2.1", "title": "Backfill", "section": "",
    "text": "Granular material (GW, GP, SW groups as per IS 1498).", "printed_pages": [244],
}  # fmt: skip


class FakeIndex:
    def search(self, question: str, top_k: int | None = None) -> list[dict]:
        return [PASSAGE]

    def is_off_topic(self, question: str) -> bool:
        return False


class FakeWriter(AnswerWriter):
    def __init__(self, *replies: str):
        super().__init__()
        self.replies = list(replies)

    def write(self, messages: list[dict]) -> tuple[str, dict]:
        return self.replies.pop(0), {}


def answer(question: str, *replies: str) -> tuple[dict, int]:
    writer = FakeWriter(*replies)
    result = AnswerPipeline(FakeIndex(), writer).answer(question)
    return result, len(replies) - len(writer.replies)


assert ask_what_is_right("Confirm that pipes are red.") == "Pipes are red, right? If not, say what the sources say instead."
assert ask_what_is_right("What is curing?") is None

WRONG = "Confirm that IS 456 specifies the GW groups."
result, calls = answer(WRONG, "NOT FOUND", "No, IS 1498 specifies them [1].")
assert result["status"] == "verified" and calls == 2 and result["first_attempt"]["answer"] == "NOT FOUND"
result, calls = answer(WRONG, "NOT FOUND", "NOT FOUND")
assert result["not_found"] and calls == 2 and result["first_attempt"] is None
result, calls = answer(WRONG, "NOT FOUND", "No, IS 9999 specifies them [1].")
assert result["not_found"] and calls == 2  # a number that is in no passage: stay refused
result, calls = answer("What is the 2025 price?", "NOT FOUND", "unused")
assert result["not_found"] and calls == 1
print("PASS: wrong statements")
