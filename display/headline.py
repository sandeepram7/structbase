"""Finds the one value that answers a question, to show it large: "...is 9.66 kg/m [1]." -> "9.66 kg/m"."""

import re

from answering.citations import CITATION, remove_citations
from answering.number_reader import GROUPED_DECIMAL, extract_numbers, extract_values

UNIT = re.compile(
    r"\s?(%|°C|kg/m³|kg/m²|kg/m|kg|lb|g/cm³|kN/m³|kN/m²|kN/m|kN|N/mm²|N/m²|MPa|GPa|kPa|Pa|W/m²K|mm⁴|mm³|mm²|mm|cm⁴|cm³|cm²|cm|km/h|km|m³|m²|m"
    r"|litres?|hours?|days?|weeks?|months?|years?|minutes?|seconds?)(?![\w/²³⁴])"
)
# "50 years or more" must not be shown as a plain "50 years"
QUALIFIER = re.compile(
    r"\b(or more|or less|at least|at most|up to|about|approximately|around|minimum|maximum"
    r"|not exceed\w*|more than|less than|between)\b",
    re.IGNORECASE,
)
LONGEST_ANSWER = 160


def find_headline(question: str, answer: str, calculated: list[str]) -> str | None:
    """The answer's value with its unit. None when the answer is more than one plain value: then its
    sentence says it better.

    calculated: the numbers that the answer worked out. If it is one, the answer is about that one."""
    text = CITATION.sub("", answer).strip()
    if QUALIFIER.search(text):
        return None

    new_numbers = list(find_new_numbers(question, answer))
    if len(set(calculated)) == 1:
        number = calculated[0]
    elif len(new_numbers) == 1 and len(text) <= LONGEST_ANSWER:
        number = new_numbers[0]
    else:
        return None

    with_unit = re.search(rf"(?<![\d.]){re.escape(number)}(?![\d.]*\d){UNIT.pattern}", text)
    return with_unit.group().strip() if with_unit else None


def find_new_numbers(question: str, answer: str) -> dict:
    """The answer's numbers that the engineer did not type: {"9.66": 9.66}."""
    asked = extract_values(question)
    if re.search(r"\bone\b", question, re.IGNORECASE):  # "one kilogram" is answered with "1 kg = ..."
        asked.add(1.0)

    answer = remove_citations(answer)
    # "2.204 62" is one number, so its pieces "2.204" and "62" must not be counted as well
    grouped = GROUPED_DECIMAL.findall(answer)
    numbers = {raw: float(raw.replace(" ", "")) for raw in grouped}
    numbers |= extract_numbers(GROUPED_DECIMAL.sub(" ", answer))
    return {raw: value for raw, value in numbers.items() if value not in asked}


def find_unprinted_unit(question: str, answer: str, passage: dict) -> str | None:
    """The unit of a table value, when neither the table nor the engineer wrote it.

    Some tables print bare numbers, and the model adds "cm⁴" from its own knowledge."""
    written = write_powers_plainly(f"{passage['title']} {passage['text']} {question}")
    for raw in find_new_numbers(question, answer):
        with_unit = re.search(rf"(?<![\d.]){re.escape(raw)}{UNIT.pattern}", answer)
        if not with_unit:
            continue

        unit = with_unit.group(1)
        is_plain_word = re.fullmatch(r"[a-z]{3,}", unit)  # tables shorten "years" in many ways, such as "yrs"
        if is_plain_word:
            continue

        plain_unit = re.escape(write_powers_plainly(unit))
        if not re.search(rf"(?<![a-z]){plain_unit}(?![a-z])", written):
            return unit
    return None


def write_powers_plainly(text: str) -> str:
    """ "cm⁴" -> "cm4", as the OCR often reads it."""
    return text.lower().translate(str.maketrans("²³⁴", "234"))
