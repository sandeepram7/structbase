"""When a list of a clause is repaired, and when it is left as the OCR read it.

python -m tests.test_list_order"""

from prepare.list_order import repair_lists


def read(*lines: tuple[str, float]) -> str:
    """The first word of every line after the repair. Each line is given with its height on the page."""
    points = [{"text": text, "boxes": [{"page": 1, "y0": height}]} for text, height in lines]
    return " ".join(line["text"].split()[0] for line in repair_lists(points))


def make_list(labels: str) -> list[tuple[str, float]]:
    """Points in their printed order."""
    return [(f"{label}) words", number / 100) for number, label in enumerate(labels.split())]


# Clause 1.5.7: "a)" was read as "(e", and e) came before d)
window_list = [
    ("(e Wooden", 0.30),
    ("b) As", 0.33),
    ("c) Day", 0.37),
    ("e) Fen", 0.50),
    ("d) For", 0.46),
    ("f) Win", 0.53),
]
assert read(*window_list) == "a) b) c) d) e) f)"

# Order only, and with Roman numbers
assert read(("a) x", 0.1), ("c) x", 0.3), ("b) x", 0.2)) == "a) b) c)"
assert read(("i) x", 0.1), ("iii) x", 0.3), ("ii) x", 0.2)) == "i) ii) iii)"

# One misread label between two right ones
assert read(*make_list("a b 0 d")) == "a) b) c) d)"
assert read(*make_list("a b c p e f")) == "a) b) c) d) e) f)"

# Left alone: a right list, a point the OCR lost, a misread last label, too few labels to be certain
for labels in ("a b c", "a b d e", "a b c p", "e b", "a 9 0"):
    assert read(*make_list(labels)) == " ".join(f"{label})" for label in labels.split()), labels

# Left alone: "a" is already another point of the clause
assert read(("a) x", 0.1), ("Words between", 0.2), ("e) x", 0.3), ("b) x", 0.4), ("c) x", 0.5)) == "a) Words e) b) c)"

# Left alone: a line printed between two points would end up under the wrong one
assert read(("a) x", 0.1), ("c) x", 0.4), ("b) x", 0.2), ("Words of b", 0.3)) == "a) c) b) Words"

print("list order: all passed")
