"""Passage labels: an untitled table whose text starts with its own appendix number is labelled with that
number, not the clause the parser saw before it. Needs nothing.

  python tests/test_labels.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from answer_writer import make_passage_label  # noqa: E402


def passage(clause: str, text: str) -> dict:
    return {"clause": clause, "text": text, "book": "part1", "printed_pages": [1233], "type": "table"}


hollow = passage("Appendix 19.6", "Appendix 19.13 (15.4.3.4) Size and Properties of Square Hollow Sections")
assert make_passage_label(hollow) == "Part 1, clause Appendix 19.13, page 1233", make_passage_label(hollow)
split_part = passage("Appendix 12.4/2", "Appendix 12.4 (continued)")
assert make_passage_label(split_part) == "Part 1, clause Appendix 12.4/2, page 1233"
ordinary = passage("3.9.7", "Appendix 2.1 gives the full list")
assert make_passage_label(ordinary) == "Part 1, clause 3.9.7, page 1233"
print("PASS: labels")
