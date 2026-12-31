"""The shape of everything the web page sends and receives. FastAPI checks each request against it."""

import re
from typing import Literal

from pydantic import BaseModel, Field

from answering.passage_label import make_display_label
from shared.config_loader import load_config

CONFIG = load_config()
MOST_CHARS = CONFIG["question_max_chars"]
LINK_LABEL = r"^[a-z0-9-]{1,20}$"  # "demo" when the page was opened as /?from=demo


# ---------- What the page sends ----------


class Question(BaseModel):
    q: str = Field(min_length=CONFIG["question_min_chars"], max_length=MOST_CHARS)
    look_further: bool = False  # read the passages ranked after the best ones
    typed: str | None = Field(
        None, max_length=MOST_CHARS
    )  # for a follow-up, q is the full question and this the original
    after: str | None = Field(None, max_length=32)  # the record id of the answer it follows
    link_label: str | None = Field(None, pattern=LINK_LABEL)


class FollowUp(BaseModel):
    message: str = Field(min_length=1, max_length=MOST_CHARS)
    after: str = Field(max_length=32)


class Topic(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    names: list[str] = Field(min_length=1, max_length=10)


class PageRequest(BaseModel):
    topics: list[Topic] = Field(min_length=1, max_length=4)
    together: bool = False


class Event(BaseModel):
    kind: Literal["useful", "not_useful", "stopped", "tables_searched", "table_opened", "audit_opened"]
    about: str = Field(max_length=MOST_CHARS)  # a record id, a table id, or the words typed
    comment: str | None = Field(None, max_length=MOST_CHARS)
    link_label: str | None = Field(None, pattern=LINK_LABEL)


# ---------- What the page receives ----------


class CompleteQuestion(BaseModel):
    question: str


class Passage(BaseModel):
    id: str
    type: str
    book: str
    clause: str | None
    title: str
    section: str | None
    text: str
    pdf_pages: list[int]
    printed_pages: list[int]
    boxes: list[dict]
    found_by: dict[str, int] = {}
    label: str

    @classmethod
    def from_unit(cls, unit: dict) -> "Passage":
        fields = {name: unit[name] for name in cls.model_fields if name in unit}
        fields["title"] = remove_unfinished_bracket(unit["title"])
        return cls(**fields, label=make_display_label(unit))


class SearchResponse(BaseModel):
    sources: list[Passage]


class FoundPage(BaseModel):
    in_title: bool  # the topic is in a heading, not only mentioned
    passages: list[Passage]


class PageList(BaseModel):
    topics: list[dict]  # name, and the names searched for
    counts: list[int]  # pages per topic
    together: bool
    pages: list[FoundPage]
    other_words: list[FoundPage]  # close in meaning, but without the names searched for
    near: list[FoundPage]  # when no page has both topics: pages of each that lie close together


class AnswerResponse(BaseModel):
    record_id: str
    question: str
    typed: str
    after: str | None
    answer: str
    status: str
    sources: list[Passage]
    cited: list[int]  # 1 is the first of the sources
    timing: dict
    looked_further: bool

    # What the checker found
    numbers: list[dict]
    moves: list[dict]  # numbers whose citation was added
    flags: list[dict]  # what could not be verified

    # The proof, when the answer can be used
    headline: str | None = None  # "9.66 kg/m", when the answer is one value
    proof: int | None = None  # the cited source to open first
    evidence: dict | None = None  # where that source proves the answer (see evidence.py)
    standards: list[str] = []
    related: list[Passage] = []

    # Help when there is no answer
    off_topic: bool  # nothing in the books is close, so the model did not read
    missing_clauses: list[str] = []  # clause numbers in the question that the books do not have
    did_you_mean: list[str] = []  # the question with its spelling corrected

    page_list: PageList | None = None  # for "which pages mention ..."


def remove_unfinished_bracket(title: str) -> str:
    """Some headings are cut at a colon: "Hollow Sections (RHS/SHS) (IS" -> "Hollow Sections (RHS/SHS)"."""
    tidied = re.sub(r"\s*\([^()]*$", "", title)
    return tidied or title
