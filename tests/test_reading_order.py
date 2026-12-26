"""A follow-up keeps the passages the LLM has just read in the order it read them.

python tests/test_reading_order.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline import keep_reading_order  # noqa: E402


def order(found: str, just_read: str) -> str:
    return "".join(passage["id"] for passage in keep_reading_order([{"id": name} for name in found], list(just_read)))


assert order("acbde", "abcde") == "abcde"  # the same passages, two swapped
assert order("axcby", "abcde") == "abcxy"  # new ones go last, best first
assert order("xabcd", "abcde") == "xabcd"  # the best one is new: another topic
assert order("acbde", "") == "acbde"
print("PASS: reading order")
