"""Suggests a question with its misspelt words corrected from the books: "Snowcme" -> "Snowcem".

It only suggests, under "No answer found". A correction made without asking can change a right word
that the books do not have, such as "gabions" into "gains"."""

import math
import re
from collections import Counter
from difflib import SequenceMatcher, get_close_matches

SHORTEST_WORD = 4  # shorter words have too many neighbours
SEEN_AT_LEAST = 2  # a word printed once may itself be an OCR mistake
CANDIDATES = 12
FIRST_LOOK = 0.65
CLOSE_ENOUGH = 0.8
MOST_SUGGESTIONS = 3
ENDINGS = ("", "s", "es", "d", "ed", "ing", "ly")


class SpellingSuggester:
    def __init__(self, texts: list[str]):
        self.counts = Counter()
        for text in texts:
            self.counts.update(re.findall(r"[a-z]+", text.lower()))
        self.common_words = [
            word for word, count in self.counts.items() if count >= SEEN_AT_LEAST and len(word) >= SHORTEST_WORD
        ]

    def suggest(self, question: str) -> list[str]:
        """The question with its misspelt words corrected, in up to three ways, the likeliest first."""
        corrections = {}
        for word in re.findall(rf"\b[A-Za-z]{{{SHORTEST_WORD},}}\b", question):
            close_words = self._find_close_words(word)
            if close_words:
                corrections[word] = close_words
        if not corrections:
            return []

        suggestions = [replace_words(question, corrections, choice) for choice in range(MOST_SUGGESTIONS)]
        return list(dict.fromkeys(suggestions))

    def _find_close_words(self, word: str) -> list[str]:
        lower = word.lower()
        is_abbreviation = word.isupper()
        if is_abbreviation or self._is_known(lower):
            return []

        scores = {}
        for candidate in get_close_matches(lower, self.common_words, CANDIDATES, FIRST_LOOK):
            closeness = measure_closeness(candidate, lower)
            if closeness >= CLOSE_ENOUGH:
                scores[candidate] = closeness + 0.01 * math.log(self.counts[candidate])  # a near tie: the commoner word
        best_first = sorted(scores, key=scores.get, reverse=True)
        return remove_plurals(best_first)

    def _is_known(self, word: str) -> bool:
        """The books have the word, or the same word with another ending."""
        for ending in ENDINGS:
            if self.counts[word + ending] or self.counts[word.removesuffix(ending)]:
                return True
        return False


def measure_closeness(candidate: str, word: str) -> float:
    """From 0 to 1. ratio() looks at the order of the letters and quick_ratio() ignores it. Swapped
    letters are the commonest slip, so both count."""
    match = SequenceMatcher(None, candidate, word)
    return (match.ratio() + match.quick_ratio()) / 2


def remove_plurals(words: list[str]) -> list[str]:
    """Keeps only the better of "beam" and "beams"."""
    kept = {}
    for word in words:
        kept.setdefault(word.rstrip("s"), word)
    return list(kept.values())


def replace_words(question: str, corrections: dict[str, list[str]], choice: int) -> str:
    """Puts in the first, second or third choice for each word, or its last one if it has fewer."""
    for word, close_words in corrections.items():
        right_word = close_words[min(choice, len(close_words) - 1)]
        if word[0].isupper():
            right_word = right_word.capitalize()
        question = re.sub(rf"\b{word}\b", right_word, question)
    return question
