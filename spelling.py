"""Suggests a question with its misspelt words corrected from the books: "Snowcme" -> "Snowcem".

One wrong letter is enough to hide a passage, because keyword search needs the exact word. It is only ever a
suggestion under "No answer found". Correcting by itself was tried and dropped: it also changed right words
the books do not have, such as "vastu" to "vast" and "gabions" to "gains"."""

import math
import re
from collections import Counter
from difflib import SequenceMatcher, get_close_matches

SHORTEST = 4  # shorter words have too many neighbours
SEEN_AT_LEAST = 2  # a word printed once may itself be an OCR slip
CLOSE_ENOUGH = 0.8


class SpellingSuggester:
    def __init__(self, texts: list[str]):
        self.counts = Counter(word for text in texts for word in re.findall(r"[a-z]+", text.lower()))
        self.common = [word for word, n in self.counts.items() if n >= SEEN_AT_LEAST and len(word) >= SHORTEST]

    def suggest(self, question: str) -> str:
        return re.sub(rf"\b[A-Za-z]{{{SHORTEST},}}\b", lambda match: self._fix_word(match.group()), question)

    def _fix_word(self, word: str) -> str:
        lower = word.lower()
        if word.isupper() or self._is_known(lower):
            return word
        close = get_close_matches(lower, self.common, 5, CLOSE_ENOUGH)
        if not close:
            return word
        # Closest first, but a word the books use often wins over a rare one: "wieght" is weight, not wight
        best = max(close, key=lambda c: SequenceMatcher(None, c, lower).ratio() + 0.03 * math.log(self.counts[c]))
        return best.capitalize() if word[0].isupper() else best

    def _is_known(self, word: str) -> bool:
        endings = ("", "s", "es", "d", "ed", "ing", "ly")
        return any(self.counts[word + end] or self.counts[word.removesuffix(end)] for end in endings)
