"""When the LLM is asked a second time, and when its second answer counts. No LLM needed.

python -m tests.test_second_try"""

from answering.answer_writer import AnswerWriter
from answering.second_try import ask_what_is_right
from pipeline import AnswerPipeline

PASSAGE = {
    "id": "x", "type": "clause", "book": "part1", "clause": "4.4.2.1", "title": "Backfill", "section": "",
    "text": "Granular material (GW, GP, SW groups as per IS 1498).", "printed_pages": [244],
}  # fmt: skip


class FakeSearch:
    store = None

    def search(self, question: str) -> list[dict]:
        return [PASSAGE]

    def is_off_topic(self, question: str) -> bool:
        return False


class FakeWriter(AnswerWriter):
    def __init__(self, *replies: str):
        super().__init__(client=None)
        self.replies = list(replies)

    def write(self, messages: list[dict]) -> tuple[str, dict]:
        return self.replies.pop(0), {}


def answer(question: str, *replies: str) -> tuple[dict, int]:
    """The result, and how many times the LLM was asked."""
    writer = FakeWriter(*replies)
    result = AnswerPipeline(store=None, search=FakeSearch(), writer=writer).answer(question)
    return result, len(replies) - len(writer.replies)


statement = ask_what_is_right("Confirm that pipes are red.")
assert statement == "Pipes are red, right? If not, say what the sources say instead."
assert ask_what_is_right("What is curing?").startswith("What is curing?\nIf the question states something")

wrong_statement = "Confirm that IS 456 specifies the GW groups."
result, calls = answer(wrong_statement, "NOT FOUND", "No, IS 1498 specifies them [1].")
assert result["status"] == "verified" and calls == 2
assert result["first_attempt"]["answer"] == "NOT FOUND"

result, calls = answer(wrong_statement, "NOT FOUND", "NOT FOUND")
assert result["status"] == "not_found" and calls == 2

result, calls = answer(wrong_statement, "NOT FOUND", "No, IS 9999 specifies them [1].")  # in no passage
assert result["status"] == "not_found" and calls == 2

# The wrong fact may stand anywhere in the question
result, calls = answer("Since IS 456 specifies the GW groups, where do I buy it?", "NOT FOUND", "No, IS 1498 does [1].")
assert result["status"] == "verified" and calls == 2

result, calls = answer("Since IS 456 has them, where?", "NOT FOUND", "No, IS 1498 does [1]. NOT FOUND")
assert result["status"] == "not_found" and calls == 2

result, calls = answer("What is the 2025 price?", "NOT FOUND", "NOT FOUND")
assert result["status"] == "not_found" and calls == 2 and result["first_attempt"] is None

# A number that failed the check is written again once
result, calls = answer("Which standard is it?", "IS 9999 [1].", "IS 1498 [1].")
assert result["status"] == "verified" and calls == 2
assert result["first_attempt"]["flags"][0]["number"] == "9999"
result, calls = answer("Which standard is it?", "IS 9999 [1].", "IS 9998 [1].")
assert result["status"] == "unverified" and calls == 2
print("PASS: second try")
