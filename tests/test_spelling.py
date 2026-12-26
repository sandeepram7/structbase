"""Misspelt words become words of the books; real ones stay as typed.

python tests/test_spelling.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from spelling import SpellingSuggester  # noqa: E402

texts = ["Snowcem costs less, Snowcem", "snowmelt " * 9, "weight " * 50 + "wight wight", "plaster plaster", "wali"]
spelling = SpellingSuggester(texts)
assert spelling.suggest("What does Snowcme cost?")[0] == "What does Snowcem cost?"
assert spelling.suggest("what does snowmec cost") == ["what does snowcem cost", "what does snowmelt cost"]
assert spelling.suggest("wieght of plastr")[0] == "weight of plaster"
assert spelling.suggest("Snowcem weights, plastering") == []  # other endings are known words
assert spelling.suggest("EPABX 72 x 72 Kohli") == []  # abbreviations, sizes and strangers
print("PASS: spelling")
