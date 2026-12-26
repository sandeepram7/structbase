"""Misspelt words become words of the books; real ones stay as typed.

python tests/test_spelling.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from spelling import SpellingSuggester  # noqa: E402

spelling = SpellingSuggester(
    ["Snowcem costs less, Snowcem", "weight " * 50 + "wight wight", "plaster plaster colour", "wali"]
)
assert spelling.suggest("What does Snowcme cost?") == "What does Snowcem cost?"
assert spelling.suggest("wieght of plastr") == "weight of plaster"
assert spelling.suggest("Snowcem weights, plastering") == "Snowcem weights, plastering"  # other endings are known words
assert spelling.suggest("EPABX 72 x 72 Kohli") == "EPABX 72 x 72 Kohli"  # abbreviations, sizes and strangers
print("PASS: spelling")
