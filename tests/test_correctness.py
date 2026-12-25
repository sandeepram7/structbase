"""Self-test of the fact matching used by evals/eval_correctness.py. No LLM or index needed.

  python tests/test_correctness.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evals"))
from eval_correctness import contains, missing_facts  # noqa: E402


def main() -> None:
    # spaces and case do not matter
    assert contains("1 kg = 2.204 62 lb", "2.20462")
    assert contains("a scale of 1 : 50", "1:50")
    assert contains("Rs. 30 per liter", "30")
    # a number must be a whole number, not part of a longer one
    assert not contains("700 kg", "70")
    assert not contains("built in 1970", "70")
    assert not contains("a gap of 1.30 m", "30")
    # every fact must appear; any one spelling of a fact is enough
    facts = [["32 mm"], ["40 mm"]]
    assert missing_facts("Flush valves come in 32 mm and 40 mm sizes.", facts) == []
    assert missing_facts("Flush valves come in 32 mm.", facts) == ["40 mm"]
    assert missing_facts("Primary and secondary cells.", [["galvanic", "primary"], ["dry", "secondary"]]) == []
    print("correctness matching self-test passed")


if __name__ == "__main__":
    main()
