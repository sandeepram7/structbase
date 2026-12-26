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
FIRST_LOOK = 0.65
CLOSE_ENOUGH = 0.8
MOST_WAYS = 3


class SpellingSuggester:
    def __init__(self, texts: list[str]):
        self.counts = Counter(word for text in texts for word in re.findall(r"[a-z]+", text.lower()))
        self.common = [word for word, n in self.counts.items() if n >= SEEN_AT_LEAST and len(word) >= SHORTEST]

    def suggest(self, question: str) -> list[str]:
        """The question with its misspelt words corrected, in up to three ways, the likeliest first."""
        words = {word: self._find_close(word) for word in re.findall(rf"\b[A-Za-z]{{{SHORTEST},}}\b", question)}
        words = {word: close for word, close in words.items() if close}
        ways = []
        for choice in range(MOST_WAYS if words else 0):
            way = question
            for word, close in words.items():
                right = close[min(choice, len(close) - 1)]
                way = re.sub(rf"\b{word}\b", right.capitalize() if word[0].isupper() else right, way)
            ways.append(way)
        return list(dict.fromkeys(ways))

    def _find_close(self, word: str) -> list[str]:
        lower = word.lower()
        if word.isupper() or self._is_known(lower):
            return []
        scores = {}
        for other in get_close_matches(lower, self.common, 12, FIRST_LOOK):
            match = SequenceMatcher(None, other, lower)
            # ratio() counts letters in the same order, quick_ratio() the same letters in any order. Swapped
            # letters are the commonest slip, so both count: "snowmec" is nearer to Snowcem than to snowmelt
            closeness = (match.ratio() + match.quick_ratio()) / 2
            if closeness >= CLOSE_ENOUGH:
                scores[other] = closeness + 0.01 * math.log(self.counts[other])  # on a near tie, the commoner word
        best = sorted(scores, key=scores.get, reverse=True)
        return [other for n, other in enumerate(best) if other.rstrip("s") not in [w.rstrip("s") for w in best[:n]]]

    def _is_known(self, word: str) -> bool:
        endings = ("", "s", "es", "d", "ed", "ing", "ly")
        return any(self.counts[word + end] or self.counts[word.removesuffix(end)] for end in endings)
