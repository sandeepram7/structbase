"""A follow-up keeps the passages the LLM has just read in the order it read them.

python -m tests.test_reading_order"""

from pipeline import keep_reading_order


def order(found: str, just_read: str) -> str:
    return "".join(passage["id"] for passage in keep_reading_order([{"id": name} for name in found], list(just_read)))


assert order("acbde", "abcde") == "abcde"  # the same passages, two swapped
assert order("axcby", "abcde") == "abcxy"  # new ones go last, best first
assert order("xabcd", "abcde") == "xabcd"  # the best one is new: another topic
assert order("acbde", "") == "acbde"
print("PASS: reading order")
