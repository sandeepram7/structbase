"""Names a passage by its place in the books: "Part 1, clause 1.4.5.1, page 26"."""

import re

from shared.books import BOOK_NAMES

APPENDIX_AT_START = re.compile(r"\s*(Appendix \d+\.\d+)\b")
LONGEST_TITLE_IN_A_QUESTION = 80


def find_own_clause(passage: dict) -> str | None:
    """The clause a passage belongs to.

    A table without a title carries the clause printed before it, which can be another appendix. When
    the text of the passage starts with its own appendix number, that number is the right one. The
    parts of a split appendix ("Appendix 12.4/2") keep their label."""
    clause = passage["clause"]
    own_number = APPENDIX_AT_START.match(passage.get("text") or "")

    if not clause or not own_number:
        return clause
    if not clause.startswith("Appendix"):
        return clause
    if clause.split("/")[0] == own_number.group(1):
        return clause
    return own_number.group(1)


def make_label(passage: dict) -> str:
    """The label the LLM reads."""
    clause = find_own_clause(passage)
    if clause:
        place = f"clause {clause}"
    elif passage.get("table_no"):
        place = f"Table {passage['table_no']}"
    else:
        place = passage["type"]

    pages = ", ".join(str(page) for page in passage["printed_pages"] if page)
    return f"{BOOK_NAMES[passage['book']]}, {place}, page {pages or '?'}"


def make_display_label(passage: dict) -> str:
    """The same label, tidied for people."""
    label = make_label(passage).replace("clause Appendix", "Appendix")

    is_before_page_one = any(page is not None and page < 1 for page in passage["printed_pages"])
    if is_before_page_one:
        label = re.sub(r"page [-\d, ]+$", f"PDF page {passage['pdf_pages'][0]}", label)
    return label


def make_name_for_question(passage: dict) -> str | None:
    """How an engineer would name the passage in a question: "clause 3.9.7 of Part 1 (Overturning)"."""
    book = BOOK_NAMES[passage["book"]]
    if passage.get("table_no"):
        return f"Table {passage['table_no']} of {book}"

    clause = find_own_clause(passage)
    if not clause:
        return None

    name = clause if clause.startswith("Appendix") else f"clause {clause}"
    title = passage["title"]
    if title and len(title) <= LONGEST_TITLE_IN_A_QUESTION:
        return f"{name} of {book} ({title})"
    return f"{name} of {book}"
