"""The proof shown under an answer: the right row, the right value, and nothing when it is not certain.

python -m tests.test_evidence"""

from answering.citations import find_proof_number
from display.evidence import find_evidence
from display.headline import find_headline
from display.table_answer import TableAnswer
from display.text_proof import find_paragraph, find_quote

QUESTION = "What is the weight per metre of a 72 x 72 x 4.8 mm square hollow steel section?"
ANSWER = "The weight per metre of a 72 x 72 x 4.8 mm square hollow steel section is 9.66 kg/m [1]."


def make_table(rows: list[list[str]], text: str = "") -> dict:
    return {"id": "t", "type": "table", "title": "", "rows": rows, "text": text}


SECTIONS = make_table([
    ["72.0 X 72.0 X 3.2", "72.0", "3.2", "6.71"],
    ["72.0 X 72.0 X 4.8", "72.0", "4.8", "9.66"],
    ["91.5 X 91.5 X 4.8", "91.5", "4.8", "12.70"],
])  # fmt: skip
PAINTS = make_table(
    [["Cement paints (Snowcem)", "30", "1"], ["Exterior emulsion (Ace)", "79", "3"], ["Primer", "30", "2"]]
)
HARDNESS = make_table(
    [["1", "Talc", "Vinyl tile"], ["2", "Gypsum", "Wood flooring"], ["3", "Calcite", "Laminate Flooring"]]
)
KILOGRAMS = make_table([["1 kg", "= 2.204 62", "Lb (avoir.)"], ["1 kg/s", "= 2.204 62", "lb/s"]])


def find_row(question: str, answer: str, table: dict) -> int | None:
    return TableAnswer(question, answer, table).find_row()


def find_other_row(question: str, answer: str, table: dict) -> dict | None:
    return TableAnswer(question, answer, table).find_other_row()


def test_headline() -> None:
    assert find_headline(QUESTION, ANSWER, []) == "9.66 kg/m"
    assert find_headline("How long before backfilling?", "14 days [1]", []) == "14 days"
    assert find_headline("How many pounds in one kilogram?", "1 kg = 2.204 62 lb (avoir.) [1]", []) == "2.204 62 lb"

    # None: two values, no unit, or a value that is not exact
    assert find_headline("What sizes?", "Two sizes: 32 mm and 40 mm [1].", []) is None
    assert find_headline("At what scale?", "On a scale of 1:50 [1].", []) is None
    assert find_headline("How long does a well last?", "It may last 50 years or more [1].", []) is None

    question = "How much would 12 metres weigh?"
    answer = "The table gives 9.66 kg/m [1]. So 12 metres weigh 12 x 9.66 = 115.92 kg."
    assert find_headline(question, answer, ["115.92", "115.92"]) == "115.92 kg"
    assert find_headline(question, answer, []) is None


def test_row_of_the_answer() -> None:
    assert find_row(QUESTION, ANSWER, SECTIONS) == 1
    assert find_row("How many pounds in one kilogram?", "1 kg = 2.204 62 lb (avoir.) [1]", KILOGRAMS) == 0
    assert find_row(QUESTION, "It is 5.55 kg/m [1].", SECTIONS) is None  # in no row
    two_equal_rows = make_table([SECTIONS["rows"][1], SECTIONS["rows"][1]])
    assert find_row(QUESTION, ANSWER, two_equal_rows) is None

    # With one number to go by, the question must name exactly one row that has it
    assert find_row("What does Snowcem cost?", "Snowcem costs Rs. 30 per liter [1].", PAINTS) == 0
    assert find_row("What is the cheapest option?", "It costs Rs. 30 per liter [1].", PAINTS) is None
    assert find_row("Snowcem or primer?", "Both cost Rs. 30 per liter [1].", PAINTS) is None


def test_value_from_another_row() -> None:
    question = "Which flooring is comparable to gypsum?"
    wrong = "Vinyl tile is comparable to gypsum [1]."
    assert find_other_row(question, wrong, HARDNESS) == {"row": 1, "name": "Gypsum", "value": "Vinyl tile"}
    assert find_evidence(question, wrong, HARDNESS, {})["row"] == 1  # the row that was asked about
    assert find_other_row(question, "Wood flooring [1].", HARDNESS) is None
    assert find_other_row(question, "Wood flooring; talc compares to vinyl tile [1].", HARDNESS) is None
    assert find_other_row("Which flooring is softest?", "Vinyl tile [1].", HARDNESS) is None

    question = "What does primer cost?"
    assert find_other_row(question, "It costs Rs. 79 [1].", PAINTS)["value"] == "79"
    assert find_other_row(question, "It costs Rs. 30 [1].", PAINTS) is None
    assert find_other_row(question, "It costs Rs. 30 to 79 [1].", PAINTS) is None


def test_table_evidence() -> None:
    evidence = find_evidence(QUESTION, ANSWER, SECTIONS, {"t": {"mixed": [1]}})
    assert evidence["value_column"] == 3
    assert evidence["mixed"]
    assert evidence["unprinted_unit"] == "kg/m"

    with_unit = make_table(SECTIONS["rows"], text="| Designation | Weight (kg/m) |")
    assert find_evidence(QUESTION, ANSWER, with_unit, {})["unprinted_unit"] is None


def test_text_proof() -> None:
    text = "Bricks are made of clay. The backfill is placed after 14 days of curing. Drains follow."
    assert (
        find_quote("Backfill is placed after 14 days [1].", text) == "The backfill is placed after 14 days of curing."
    )
    assert find_quote("Backfill needs drains, 14 days, clay tests, compaction and a survey [1].", text) is None

    passage = {
        "text": "Pressure is a force over an area.\nOne N/mm² equals 1000000 Pa exactly.\nStress has units too.\n",
        "boxes": [1, 2, 3],
    }
    assert find_paragraph("It equals 1000000 Pa [1].", passage) == 1
    assert find_paragraph("Pressure is force; it equals 1000000 Pa [1].", passage) is None  # needs two paragraphs
    assert find_paragraph("It equals 1000000 Pa [1].", {**passage, "boxes": [1, 2]}) is None


def test_proof_number() -> None:
    assert find_proof_number("Two kinds [4]. Dry cells [1].", [1, 4], []) == 4
    assert find_proof_number("9.66 [1] [2].", [1, 2], [{"found_in": 2}]) == 2


if __name__ == "__main__":
    test_headline()
    test_row_of_the_answer()
    test_value_from_another_row()
    test_table_evidence()
    test_text_proof()
    test_proof_number()
    print("PASS: evidence")
