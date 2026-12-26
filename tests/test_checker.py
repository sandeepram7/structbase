"""Self-test of the answer checker. No LLM or index needed.

  python tests/test_checker.py

Every case here is a real problem found while building stage 7, so none can quietly come back."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from checker import check_answer, extract_numbers  # noqa: E402


def make_passage(text: str, clause: str = "1.1") -> dict:
    return {
        "book": "part1",
        "clause": clause,
        "type": "clause",
        "printed_pages": [26],
        "section": "",
        "title": "",
        "table_no": None,
        "text": text,
    }


def main() -> None:
    passages = [
        make_passage("Cure for 7 to 10 days."),
        make_passage("97% of earth's water is in the oceans.", "1.8.1.1"),
    ]
    question = "How long to cure?"

    assert check_answer(question, "Cure for 7 to 10 days [1].", passages)["status"] == "verified"

    # right number, wrong passage: the correct citation is added
    result = check_answer(question, "97% of water is in the oceans [1].", passages)
    assert result["status"] == "corrected" and result["cited"] == [1, 2] and "[2]" in result["answer"], result

    # a number that is in no passage
    result = check_answer(question, "Cure for 14 days [1].", passages)
    assert result["status"] == "unverified" and result["flags"][0]["number"] == "14", result

    # a citation beyond the 5 passages counts as no citation
    assert check_answer(question, "Cure for 7 days [7].", passages)["status"] == "unverified"
    assert check_answer(question, "NOT FOUND", passages)["status"] == "not_found"

    # numbers from the question and from the passage labels are allowed
    assert (
        check_answer("weight of 72 x 72 x 4.8?", "A 72 x 72 x 4.8 section: see [1].", passages)["status"] == "verified"
    )
    assert check_answer(question, "See clause 1.8.1.1 [2].", passages)["status"] == "verified"

    # number formats the books and the model use
    assert extract_numbers("1,000 and 2.204 62")["1,000"] == 1000.0
    assert check_answer(question, "Cure for seven to ten days [1].", passages)["status"] == "verified"
    kilogram = [make_passage("1 kg = 2.204 62 lb")]
    assert check_answer(question, "1 kg is 2.20462 lb [1].", kilogram)["status"] == "verified"

    # a citation after the full stop belongs to the sentence before it
    result = check_answer(question, "Cure for 7 to 10 days. [1] Then 97% is water. [2]", passages)
    assert result["status"] == "verified" and result["answer"] == "Cure for 7 to 10 days [1]. Then 97% is water [2].", (
        result
    )

    # list numbers "1." and "2." are not facts
    steps = "Steps:\n1. Cure it for 7 days [1].\n2. Keep wet [1]."
    assert check_answer(question, steps, passages)["status"] == "verified"
    assert list(extract_numbers("ninety-seven percent, two coats, twenty one days").values()) == [97.0, 2.0, 21.0]

    # a calculation passes when its inputs are known and the arithmetic is right
    weight = [make_passage("Weight 8.22")]
    result = check_answer("weight of 12 metres?", "12 × 8.22 = 98.64 kg [1].", weight)
    assert result["status"] == "verified" and result["numbers"][-1]["calculated"] == "12 × 8.22", result
    for same in (
        "8.22 kg/m × 12 m = 98.64 kg [1]",
        "Weight = 12 m × 8.22 kg/m = **98.64 kg** [1]",
        "$12 \\, \\text{m} \\times 8.22 \\, \\text{kg/m} = 98.64$ kg [1]",
        "8.22 kg/m multiplied by 12 m equals 98.64 kg [1]",
    ):
        assert check_answer("weight of 12 metres?", same, weight)["status"] == "verified", same
        assert check_answer("weight of 12 metres?", same.replace("98.64", "99.64"), weight)["status"] == "unverified", (
            same
        )
    assert (
        check_answer("weight of 12 metres?", "8.22 kg/m, so 12 metres weigh 98.64 kg [1]", weight)["status"]
        == "unverified"
    )
    assert check_answer("weight of 12 metres?", "12 × 8.22 = 99.64 kg [1].", weight)["status"] == "unverified"
    assert check_answer("weight of 12 metres?", "12 × 7.5 = 90 kg [1].", weight)["status"] == "unverified"
    print("checker self-test passed")


if __name__ == "__main__":
    main()
