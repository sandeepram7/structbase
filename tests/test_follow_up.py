"""When a rewritten follow-up may be used, and when the engineer's own words are kept. No LLM needed.

python tests/test_follow_up.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from follow_up import complete_question  # noqa: E402

EARLIER = [{"question": "Weight per metre of a 72 x 72 x 4.8 mm hollow section?", "answer": "9.66 kg/m [1]."}]


class FakeWriter:
    def __init__(self, reply: str):
        self.reply = reply

    def write(self, messages: list[dict]) -> tuple[str, dict]:
        return self.reply, {}


def rewrite(message: str, reply: str, earlier: list[dict] = EARLIER) -> str:
    return complete_question(FakeWriter(reply), message, earlier, 500)


full = "Weight per metre of a 72 x 72 x 4.0 mm hollow section?"
assert rewrite("and for 4.0 mm?", full) == full
assert rewrite("and for 4.0 mm?", full, earlier=[]) == "and for 4.0 mm?"  # nothing to follow
assert rewrite("and for 4.0 mm?", EARLIER[0]["question"]) == "and for 4.0 mm?"  # lost the typed 4.0
assert rewrite("and thicker?", "Weight of a 72 x 72 x 6.3 mm section?") == "and thicker?"  # invented 6.3
assert rewrite("explain clause 3.9.7", "Explain clause 3.9.7.") == "explain clause 3.9.7"  # a new topic
assert rewrite("why?", "") == "why?"

# "that clause" is filled in from the record, not guessed by the model
PLACED = [{**EARLIER[0], "source": "clause 3.9.7 of Part 1 (Overturning)"}, {**EARLIER[0], "source": None}]
assert rewrite("What are the exceptions to that clause?", "", PLACED) == "What are the exceptions to clause 3.9.7 of Part 1 (Overturning)?"
assert rewrite("What does that table show?", "", PLACED) == "What does that table show?"  # no table was cited
assert rewrite("What does that clause say?", "", EARLIER) == "What does that clause say?"  # nothing on record
print("PASS: follow-ups")
