"""Finds the calculations written out in an answer, such as "12 × 8.22 = 98.64", and works them out again.

The LLM can make arithmetic mistakes, so a result counts only when code gets the same one."""

import operator
import re

from answering.number_reader import get_value

# A number, up to 20 characters such as " kg/m", a sign, a number, then "=" and the result
CALCULATION = re.compile(
    r"(?<![\d.])(\d[\d,]*(?:\.\d+)?)[^\d=+*×x÷/-]{0,20}"
    r"([+*×x÷/-])\s*"
    r"(\d[\d,]*(?:\.\d+)?)[^\d=+*×÷]{0,20}"
    r"=\s*(\d[\d,]*(?:\.\d+)?)"
)
# Turns bold text, LaTeX and words into the plain form above
SIMPLER_FORMS = [
    (re.compile(r"\*\*|\$|\\[,;]|\\(?:text|mathrm)\b|[{}]"), ""),
    (re.compile(r"\\times\b|\\cdot\b|\b(?:multiplied by|times)\b"), "×"),
    (re.compile(r"\bequals\b"), "="),
    (re.compile(r"(?<=[^\W\d])/(?=[^\W\d])"), " per "),  # the "/" in "kg/m" is not a division
]
OPERATIONS = {
    "+": operator.add,
    "-": operator.sub,
    "÷": operator.truediv,
    "/": operator.truediv,
    "×": operator.mul,
    "x": operator.mul,
    "*": operator.mul,
}


def find_correct_results(text: str, known_values: set) -> dict:
    """The results that are right, and how each was worked out: {98.64: "12 × 8.22"}.

    Both inputs must be known, from the question, the passages or an earlier calculation."""
    for pattern, simpler in SIMPLER_FORMS:
        text = pattern.sub(simpler, text)

    results = {}
    for left, sign, right, result in CALCULATION.findall(text):
        inputs = {get_value(left), get_value(right)}
        if not inputs <= known_values | set(results):
            continue
        if is_correct(left, sign, right, result):
            results[get_value(result)] = f"{left} {sign} {right}"
    return results


def is_correct(left: str, sign: str, right: str, result: str) -> bool:
    values = [get_value(raw) for raw in (left, right, result)]
    if not all(isinstance(value, float) for value in values):
        return False

    left_value, right_value, stated = values
    is_division = OPERATIONS[sign] is operator.truediv
    if is_division and right_value == 0:
        return False

    # "98.64" may be rounded, so it can be off by half of its last decimal
    decimals = len(result.partition(".")[2])
    allowed_difference = 0.5 * 10**-decimals + 1e-9
    worked_out = OPERATIONS[sign](left_value, right_value)
    return abs(worked_out - stated) <= allowed_difference
