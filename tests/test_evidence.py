"""The proof shown under an answer: the right row, the right value, and nothing when unsure. Needs nothing.

python tests/test_evidence.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from evidence import find_answer_row, find_evidence, find_headline, find_other_row, find_paragraph, find_proof_number, find_quote  # noqa: E402

QUESTION = "What is the weight per metre of a 72 x 72 x 4.8 mm square hollow steel section?"
ANSWER = "The weight per metre of a 72 x 72 x 4.8 mm square hollow steel section is 9.66 kg/m [1]."
ROWS = [
    ["72.0 X 72.0 X 3.2", "72.0", "3.2", "6.71"],
    ["72.0 X 72.0 X 4.8", "72.0", "4.8", "9.66"],
    ["91.5 X 91.5 X 4.8", "91.5", "4.8", "12.70"],
]
table = {"id": "t", "type": "table", "title": "", "rows": ROWS, "text": ""}

assert find_headline(QUESTION, ANSWER) == "9.66 kg/m"
assert find_headline("How long before backfilling?", "14 days [1]") == "14 days"
assert find_headline("What sizes?", "Two sizes: 32 mm and 40 mm [1].") is None  # more than one value
worked_out = "The table gives 9.66 kg/m [1]. So 12 metres weigh 12 x 9.66 = 115.92 kg."
assert find_headline("How much would 12 metres weigh?", worked_out, ["115.92", "115.92"]) == "115.92 kg"
assert find_headline("How much would 12 metres weigh?", worked_out) is None  # two values, none of them worked out
assert find_headline("At what scale?", "On a scale of 1:50 [1].") is None  # no unit

assert find_answer_row(QUESTION, ANSWER, table) == 1
assert find_answer_row(QUESTION, "It is 5.55 kg/m [1].", table) is None  # the new number is in no row
assert find_answer_row(QUESTION, ANSWER, {**table, "rows": [ROWS[1], ROWS[1]]}) is None  # two rows fit

# With no number in the question, one row must hold the answer's number and a word of the question
PAINTS = {**table, "rows": [["Cement paints (Snowcem)", "30", "1"], ["Exterior emulsion (Ace)", "79", "3"], ["Primer", "30", "2"]]}
assert find_answer_row("What does Snowcem cost?", "Snowcem costs Rs. 30 per liter [1].", PAINTS) == 0
assert find_answer_row("What is the cheapest option?", "It costs Rs. 30 per liter [1].", PAINTS) is None  # no row is named
assert find_answer_row("Snowcem or primer?", "Both cost Rs. 30 per liter [1].", PAINTS) is None  # two rows are named

# A value from a row the question did not name is pointed out, and the named row is the one to look at
HARDNESS = {**table, "rows": [["1", "Talc", "Vinyl tile"], ["2", "Gypsum", "Wood flooring"], ["3", "Calcite", "Laminate Flooring"]]}
GYPSUM = "Which flooring is comparable to gypsum?"
assert find_other_row(GYPSUM, "Vinyl tile is comparable to gypsum [1].", HARDNESS) == {"row": 1, "name": "Gypsum", "value": "Vinyl tile"}
assert find_evidence(GYPSUM, "Vinyl tile is comparable to gypsum [1].", HARDNESS, {})["row"] == 1
assert find_other_row(GYPSUM, "Wood flooring [1].", HARDNESS) is None
assert find_other_row(GYPSUM, "Wood flooring; talc compares to vinyl tile [1].", HARDNESS) is None
assert find_other_row("Which flooring is softest?", "Vinyl tile [1].", HARDNESS) is None  # no row is named
assert find_other_row("What does primer cost?", "It costs Rs. 79 [1].", PAINTS)["value"] == "79"
assert find_other_row("What does primer cost?", "It costs Rs. 30 [1].", PAINTS) is None
assert find_other_row("What does primer cost?", "It costs Rs. 30 to 79 [1].", PAINTS) is None

proof = find_evidence(QUESTION, ANSWER, table, {"t": {"mixed": [1]}})
assert proof["value_column"] == 3 and proof["mixed"]  # a row the OCR mixed up is flagged

text = "Bricks are made of clay. The backfill is placed after 14 days of curing. Drains follow."
assert find_quote("Backfill is placed after 14 days [1].", text) == "The backfill is placed after 14 days of curing."

# One paragraph is marked only when it holds all that the answer shares with the passage
UNITS = {"text": "Pressure is a force over an area.\nOne N/mm² equals 1000000 Pa exactly.\nStress has units too.\n", "boxes": [1, 2, 3]}
assert find_paragraph("It equals 1000000 Pa [1].", UNITS) == 1
assert find_paragraph("Pressure is force; it equals 1000000 Pa [1].", UNITS) is None  # two paragraphs are needed
assert find_paragraph("It equals 1000000 Pa [1].", {**UNITS, "boxes": [1, 2]}) is None  # which box is which is unclear
assert proof["unprinted_unit"] == "kg/m"  # the table prints bare numbers
with_unit = {**table, "text": "| Designation | Weight (kg/m) |"}
assert find_evidence(QUESTION, ANSWER, with_unit, {})["unprinted_unit"] is None
table["rows"] = [["1 kg", "= 2.204 62", "Lb (avoir.)"], ["1 kg/s", "= 2.204 62", "lb/s"]]
assert find_answer_row("How many pounds in one kilogram?", "1 kg = 2.204 62 lb (avoir.) [1]", table) == 0
assert find_headline("How many pounds in one kilogram?", "1 kg = 2.204 62 lb (avoir.) [1]") == "2.204 62 lb"
assert find_quote("Backfill needs drains, 14 days, clay tests, compaction and a survey [1].", text) is None
assert find_headline("How long does a well last?", "It may last 50 years or more [1].") is None
assert find_proof_number("Two kinds [4]. Dry cells [1].", [1, 4], []) == 4
assert find_proof_number("9.66 [1] [2].", [1, 2], [{"found_in": 2}]) == 2
print("PASS: evidence")
