"""Reads the numbers in a text as values, so that "1,000", "1000" and "2 coats", "two coats" compare equal."""

import re

NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
PLAIN_NUMBER = re.compile(r"\d+(?:\.\d+)?")
THOUSANDS = re.compile(r"\d{1,3}(?:,\d{3})+")
# The books write decimals in groups of three: "2.204 62" is 2.20462
GROUPED_DECIMAL = re.compile(r"\d+\.\d{3}(?: \d{1,3})+\b")

# "one" is left out, because it is mostly an ordinary word: "one on the inlet"
SMALL_NUMBERS = {
    "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
}  # fmt: skip
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
UNITS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9}

# "ninety-seven" must be read whole: read as "seven", a wrong "eighty-seven" would look right
NUMBER_WORD = re.compile(
    rf"\b(?:(?P<tens>{'|'.join(TENS)})(?:[- ](?P<unit>{'|'.join(UNITS)}))?|(?P<small>{'|'.join(SMALL_NUMBERS)}))\b",
    re.IGNORECASE,
)


def extract_numbers(text: str) -> dict:
    """Every number as it is written, with its value: {"1,000": 1000.0, "two": 2.0}."""
    numbers = {}
    for raw in GROUPED_DECIMAL.findall(text):
        numbers[raw] = float(raw.replace(" ", ""))
    for raw in NUMBER.findall(text):
        numbers[raw] = get_value(raw)
    for match in NUMBER_WORD.finditer(text):
        numbers[match.group()] = get_word_value(match)
    return numbers


def extract_values(text: str) -> set:
    return set(extract_numbers(text).values())


def get_value(raw: str) -> float | str:
    """ "1,000" -> 1000.0. A clause number such as "10.11.3.6" is no quantity, so it stays text."""
    if THOUSANDS.fullmatch(raw):
        raw = raw.replace(",", "")
    if PLAIN_NUMBER.fullmatch(raw):
        return float(raw)
    return raw


def get_word_value(match: re.Match) -> float:
    if match["small"]:
        return float(SMALL_NUMBERS[match["small"].lower()])

    value = TENS[match["tens"].lower()]
    if match["unit"]:
        value += UNITS[match["unit"].lower()]
    return float(value)
