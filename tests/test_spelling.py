"""Misspelt words become words of the books, and real ones stay as typed.

python -m tests.test_spelling"""

from answering.spelling import SpellingSuggester

texts = ["Snowcem costs less, Snowcem", "snowmelt " * 9, "weight " * 50 + "wight wight", "plaster plaster", "wali"]
spelling = SpellingSuggester(texts)
assert spelling.suggest("What does Snowcme cost?")[0] == "What does Snowcem cost?"
assert spelling.suggest("what does snowmec cost") == ["what does snowcem cost", "what does snowmelt cost"]
assert spelling.suggest("wieght of plastr")[0] == "weight of plaster"
assert spelling.suggest("Snowcem weights, plastering") == []  # other endings are known words
assert spelling.suggest("EPABX 72 x 72 Kohli") == []  # abbreviations, sizes and strangers
print("PASS: spelling")
