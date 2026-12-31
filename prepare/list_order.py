"""Repairs the lists of a clause: points the OCR put in the wrong order, and labels it misread.

  read as     (e Wooden...   b) ...   c) ...   e) Fenestration...   d) For a given...
  repaired    a) Wooden...   b) ...   c) ...   d) For a given...    e) Fenestration...

A list is changed only when two things agree: where its points are printed on the page, and their labels.
When they do not, the list stays as the OCR read it."""

import re
import string
from itertools import groupby

# "a)", "(a)", "iv)", "12)", and "(e " that lost its second bracket
LABEL = re.compile(r"\((\w)\s|\(?(\w{1,5})\)")

ROMAN_NUMERALS = "i ii iii iv v vi vii viii ix x xi xii xiii xiv xv xvi xvii xviii xix xx"
SERIES = (
    list(string.ascii_lowercase),
    ROMAN_NUMERALS.split(),
    [str(number) for number in range(1, 100)],
)


def repair_lists(lines: list[dict]) -> list[dict]:
    """lines: the fragments of one clause, each with its "text" and its "boxes" on the page."""
    labels_in_clause = {read_label(line) for line in lines}

    # A list is a run of neighbouring lines that all have a label
    runs = [list(run) for _, run in groupby(lines, key=lambda line: read_label(line) is not None)]
    repaired = []
    for run, next_run in zip(runs, [*runs[1:], None], strict=True):
        line_after = next_run[0] if next_run else None
        repaired += repair_list(run, line_after, labels_in_clause)
    return repaired


def repair_list(points: list[dict], line_after: dict | None, labels_in_clause: set) -> list[dict]:
    labels = [read_label(point) for point in points]
    if len(points) < 2 or None in labels or find_right_labels(labels) == labels:
        return points
    if not all(line["boxes"] for line in (*points, line_after or points[0])):
        return points

    as_printed = sorted(points, key=find_place)
    # A line printed between two points belongs to the first of them, and would end up under the wrong one
    if line_after and find_place(line_after) < find_place(as_printed[-1]):
        return points

    labels = [read_label(point) for point in as_printed]
    right_labels = find_right_labels(labels)
    if right_labels is None:
        return points

    corrected = set(right_labels) - set(labels)
    if corrected & labels_in_clause:  # that label belongs to another point of the clause
        return points
    return write_labels(as_printed, right_labels)


def read_label(line: dict) -> str | None:
    match = LABEL.match(line["text"])
    if not match:
        return None
    return (match[1] or match[2]).lower()


def find_place(line: dict) -> tuple[int, float]:
    first_box = line["boxes"][0]
    return first_box["page"], first_box["y0"]


def find_right_labels(labels: list[str]) -> list[str] | None:
    """The labels this list must have, or None when that is not certain."""
    for series in SERIES:
        for position, label in enumerate(labels):
            if label not in series:
                continue
            start = series.index(label) - position
            if start < 0:
                continue
            expected = series[start : start + len(labels)]
            if len(expected) == len(labels) and is_certain(labels, expected, start):
                return expected
    return None


def is_certain(labels: list[str], expected: list[str], start: int) -> bool:
    """A label counts as misread only when both its neighbours are right. So a point the OCR lost, as in
    "a b d e", is not taken for a misread label."""
    is_right = [label == wanted for label, wanted in zip(labels, expected, strict=True)]
    if sum(is_right) < 2:
        return False

    for position, right in enumerate(is_right):
        if right:
            continue
        is_last = position == len(labels) - 1
        if is_last or not is_right[position + 1]:
            return False
        # The first label has only one neighbour, but a list that goes on with "b" starts with "a"
        if position == 0 and start > 0:
            return False
        if position > 0 and not is_right[position - 1]:
            return False
    return True


def write_labels(points: list[dict], labels: list[str]) -> list[dict]:
    written = []
    for point, label in zip(points, labels, strict=True):
        if read_label(point) != label:
            words = point["text"][LABEL.match(point["text"]).end() :].lstrip()
            point = {**point, "text": f"{label}) {words}"}
        written.append(point)
    return written
