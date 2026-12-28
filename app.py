"""Web app: question box -> 5 passages (fast) -> checked answer (slow on CPU) -> page image with highlights.

  uvicorn app:app --port 8000        then open http://localhost:8000

Two calls on purpose: /api/search returns in about a second, so the engineer reads the passages
while the model is still writing on a CPU. Search is deterministic, so /api/answer finds the same
5 passages. In a follow-up it may read them in another order (see keep_reading_order).

Endpoints only: the work is done by AnswerPipeline and PageRenderer."""

import asyncio
import csv
import io
import logging
import re
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from answer_writer import BOOK_NAMES, make_passage_label, own_clause
from audit_log import AuditLog
from config_loader import PROJECT_DIR, load_config
from evidence import find_evidence, find_headline, find_proof_number, load_table_positions
from follow_up import complete_question
from ollama_client import StoppedError, StopSignal, stop_signal
from page_finder import find_pages, name_topic
from page_renderer import PageRenderer
from pipeline import AnswerPipeline
from spelling import SpellingSuggester

CONFIG = load_config()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

# What an answer response copies as it is from a pipeline result
RESULT_FIELDS = (
    "question", "typed", "after", "answer", "status", "flags", "moves", "numbers", "cited", "timing", "looked_further",
    "off_topic",
)  # fmt: skip

LINK_LABEL = r"^[a-z0-9-]{1,20}$"  # "friend" when the page was opened as /?from=friend
LONGEST_CONVERSATION = 30  # answers opened by one link

pipeline = AnswerPipeline()
spelling = SpellingSuggester([f"{unit['title']} {unit['text']}" for unit in pipeline.index.all_units()])
table_positions = load_table_positions()
renderer = PageRenderer(
    pdf_paths={
        book: PROJECT_DIR / f"Indian railway cilivil engg part {book[-1]}.pdf" for book in ("part1", "part2", "part3")
    },
    cache_dir=PROJECT_DIR / "cache" / "pages",
    width_px=CONFIG["page_image_width_px"],
    jpeg_quality=CONFIG["page_image_jpeg_quality"],
)
audit_log = AuditLog(PROJECT_DIR / "logs" / "audit.jsonl", CONFIG["embedding_model"])
app = FastAPI(title="StructBase")


class Question(BaseModel):
    q: str = Field(min_length=CONFIG["question_min_chars"], max_length=CONFIG["question_max_chars"])
    look_further: bool = False  # read the passages ranked after the first 5
    # For a follow-up: q is the full question from /api/understand. Both are kept in the audit record
    typed: str | None = Field(None, max_length=CONFIG["question_max_chars"])
    after: str | None = Field(None, max_length=32)  # the record id of the answer it follows
    link_label: str | None = Field(None, pattern=LINK_LABEL)


class Event(BaseModel):
    kind: Literal["useful", "not_useful", "stopped", "tables_searched", "table_opened", "audit_opened"]
    about: str = Field(max_length=CONFIG["question_max_chars"])  # a record id, a table id, or the words typed
    comment: str | None = Field(None, max_length=CONFIG["question_max_chars"])  # what was wrong with the answer
    link_label: str | None = Field(None, pattern=LINK_LABEL)


class FollowUp(BaseModel):
    message: str = Field(min_length=1, max_length=CONFIG["question_max_chars"])
    after: str = Field(max_length=32)


class CompleteQuestion(BaseModel):
    question: str


def display_label(unit: dict) -> str:
    """The label the LLM sees, tidied for people: "clause Appendix 19.13" -> "Appendix 19.13"."""
    label = make_passage_label(unit).replace("clause Appendix", "Appendix")
    if any(page is not None and page < 1 for page in unit["printed_pages"]):  # before the book's page 1
        label = re.sub(r"page [-\d, ]+$", f"PDF page {unit['pdf_pages'][0]}", label)
    return label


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
        if fields["title"]:  # some headings were cut at a colon: "Hollow Sections (RHS/SHS) (IS"
            fields["title"] = re.sub(r"\s*\([^()]*$", "", fields["title"]) or fields["title"]
        return cls(**fields, label=display_label(unit))


class SearchResponse(BaseModel):
    sources: list[Passage]


class Topic(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    names: list[str] = Field(min_length=1, max_length=10)


class PageRequest(BaseModel):
    topics: list[Topic] = Field(min_length=1, max_length=4)
    together: bool = False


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
    question: str
    typed: str  # what the engineer wrote: differs from the question for a follow-up
    after: str | None
    answer: str
    status: str
    headline: str | None  # "9.66 kg/m", when the answer is one value
    proof: int | None  # the cited passage to open first: 2 is sources[1]
    page_list: PageList | None  # for "which pages mention ..."
    evidence: dict | None  # where that passage proves the answer (see evidence.py)
    standards: list[str]
    related: list[Passage]
    flags: list[dict]
    moves: list[dict]
    numbers: list[dict]
    cited: list[int]
    timing: dict
    looked_further: bool
    off_topic: bool  # nothing in the books is close, so the model did not read
    missing_clauses: list[str]  # clause numbers in the question that the books do not have
    did_you_mean: list[str]  # the question with its spelling corrected, when no answer was found
    sources: list[Passage]
    record_id: str


def make_response(result: dict, record_id: str) -> AnswerResponse:
    """Everything the page shows for an answer, whether it was written now or read from the audit log."""
    headline = proof = evidence = None
    standards, related = [], []
    page_list = make_page_list(result["page_request"]) if result["page_request"] else None
    if result["cited"] and result["status"] in ("verified", "corrected"):
        proof = find_proof_number(result["answer"], result["cited"], result["moves"])
        passage = result["sources"][proof - 1]
        calculated = [number["number"] for number in result["numbers"] if number.get("calculated")]
        headline = find_headline(result["question"], result["answer"], calculated)
        evidence = find_evidence(result["question"], result["answer"], passage, table_positions)
        standards, related = pipeline.index.find_related(passage)
    return AnswerResponse(
        **{name: result[name] for name in RESULT_FIELDS},
        headline=headline,
        page_list=page_list,
        proof=proof,
        evidence=evidence,
        standards=standards,
        related=[Passage.from_unit(unit) for unit in related],
        missing_clauses=pipeline.index.find_missing_clauses(result["question"]) if result["status"] == "not_found" else [],
        did_you_mean=suggest_questions(result["question"]) if result["status"] == "not_found" else [],
        sources=[Passage.from_unit(unit) for unit in result["sources"]],
        record_id=record_id,
    )


def suggest_questions(question: str) -> list[str]:
    """The question with its misspelt words corrected, where that makes it something the books cover."""
    return [suggestion for suggestion in spelling.suggest(question) if not pipeline.index.is_off_topic(suggestion)]


@app.post("/api/pages")
def pages(request: PageRequest) -> PageList:
    """Every page that mentions the given names. No LLM: for other software, and for the engineer's own names."""
    return make_page_list(request.model_dump())


def make_page_list(page_request: dict) -> PageList:
    found = find_pages(pipeline.index, page_request)
    for group in ("pages", "other_words", "near"):
        found[group] = [
            FoundPage(in_title=page["in_title"], passages=[Passage.from_unit(unit) for unit in page["units"]])
            for page in found[group]
        ]
    return PageList(**found)


@app.post("/api/understand")
def understand(follow_up: FollowUp) -> CompleteQuestion:
    """A follow-up as a full question: "and for 4.0 mm?" -> "What is the weight per metre of ..."."""
    earlier = [
        # An answer that failed the check must not feed its numbers into the next question
        {
            "question": record["question"],
            "answer": record["answer_shown"] if is_usable(record) else "not found",
            "source": name_source(record),
        }
        for record in audit_log.conversation(follow_up.after, CONFIG["earlier_questions_read"])
    ]
    try:
        question = complete_question(pipeline.writer, follow_up.message, earlier, CONFIG["question_max_chars"])
    except OSError as error:
        raise HTTPException(503, f"The language model is not reachable: {error}") from error
    return CompleteQuestion(question=question)


@app.post("/api/every-page")
def every_page(question: Question) -> CompleteQuestion:
    """The question that lists every page on the same topic, for an answer written from only 5 passages."""
    try:
        topic = name_topic(pipeline.writer, question.q)
    except OSError as error:
        raise HTTPException(503, f"The language model is not reachable: {error}") from error
    return CompleteQuestion(question=f"Which pages mention {topic}?")


def name_source(record: dict) -> str | None:
    """The clause or table an answer was read from, as an engineer would name it in the next question."""
    if not record["cited"] or not is_usable(record):
        return None
    proof = find_proof_number(record["answer_shown"], record["cited"], record["citations_added_by_checker"])
    passage = pipeline.index.get_unit_by_name(record["passages"][proof - 1]["id"])
    clause, title = own_clause(passage), passage["title"]
    if passage.get("table_no"):
        return f"Table {passage['table_no']} of {BOOK_NAMES[passage['book']]}"
    if not clause:
        return None
    where = clause if clause.startswith("Appendix") else f"clause {clause}"
    return f"{where} of {BOOK_NAMES[passage['book']]}" + (f" ({title})" if title and len(title) <= 80 else "")


def is_usable(record: dict) -> bool:
    return record["checker_status"] in ("verified", "corrected", "pages")


@app.post("/api/search")
def search(question: Question) -> SearchResponse:
    results = pipeline.find_passages(question.q, question.look_further)
    return SearchResponse(sources=[Passage.from_unit(result) for result in results])


@app.post("/api/answer", response_model=AnswerResponse)
async def answer(question: Question, request: Request):
    """Stops the model when the page stops waiting: it answers one question at a time, so work nobody
    waits for would hold up the next question."""
    signal = StopSignal()
    stop_signal.set(signal)
    work = asyncio.create_task(run_in_threadpool(write_answer, question))
    while not work.done():
        await asyncio.wait([work], timeout=0.5)
        if not signal.is_stopped and await request.is_disconnected():
            signal.stop()
    try:
        return work.result()
    except StoppedError:
        logger.info("stopped by the engineer")
        return Response(status_code=499)  # nobody receives it


def write_answer(question: Question) -> AnswerResponse:
    try:
        result = pipeline.answer(
            question.q, question.look_further, find_known_topics(question.after), find_just_read(question.after)
        )
    except OSError as error:  # Ollama is down or timed out
        raise HTTPException(503, f"The language model is not reachable: {error}") from error
    result |= {"typed": question.typed or question.q, "after": question.after, "link_label": question.link_label}
    record_id = audit_log.record(result)
    logger.info("answered in %.1f s, %s, record %s", result["timing"]["total_s"], result["status"], record_id)
    return make_response(result, record_id)


def find_just_read(record_id: str | None) -> list[str]:
    record = audit_log.find(record_id) if record_id else None
    return [passage["id"] for passage in record["passages"]] if record else []


def find_known_topics(record_id: str | None) -> list[dict]:
    earlier = audit_log.conversation(record_id, LONGEST_CONVERSATION) if record_id else []
    return [topic for record in earlier if record.get("page_request") for topic in record["page_request"]["topics"]]


@app.get("/api/answer/{record_id}")
def saved_answer(record_id: str) -> AnswerResponse:
    """An earlier answer, rebuilt from the audit log: a link to an answer opens at once."""
    return rebuild_answer(audit_record(record_id))


@app.get("/api/conversation/{record_id}")
def conversation(record_id: str) -> list[AnswerResponse]:
    """An answer and the ones before it in the same conversation, oldest first."""
    audit_record(record_id)  # 404 when the link is wrong
    return [rebuild_answer(entry) for entry in audit_log.conversation(record_id, LONGEST_CONVERSATION)]


def rebuild_answer(entry: dict) -> AnswerResponse:
    sources = [
        {**pipeline.index.get_unit_by_name(passage["id"]), "found_by": passage["found_by"]}
        for passage in entry["passages"]
    ]
    result = {
        "question": entry["question"],
        "typed": entry.get("typed") or entry["question"],
        "after": entry.get("after"),
        "answer": entry["answer_shown"],
        "status": entry["checker_status"],
        "page_request": entry.get("page_request"),
        "flags": entry["checker_flags"],
        "moves": entry["citations_added_by_checker"],
        "numbers": entry.get("numbers_checked", []),  # not in records from before this field existed
        "looked_further": entry.get("looked_further", False),
        "off_topic": entry.get("off_topic", False),
        "cited": entry["cited"],
        "timing": entry["timing"],
        "sources": sources,
    }
    return make_response(result, entry["record_id"])


@app.get("/api/record/{record_id}")
def audit_record(record_id: str) -> dict:
    """The full audit trail of one answer: passages and their search ranks, the raw LLM answer,
    the checker's verdict and the timings."""
    entry = audit_log.find(record_id)
    if entry is None:
        raise HTTPException(404, "There is no answer with this link.")
    return entry


@app.post("/api/event", status_code=204)
def save_event(event: Event) -> None:
    """Feedback on an answer, and what else was used on the page. It says nothing about who did it."""
    audit_log.record_event(event.model_dump(exclude_none=True))


# ---------- Table lookup: no LLM, for the page and for other software ----------


def get_table(table_id: str) -> dict:
    table = pipeline.index.get_unit_by_name(table_id)
    if table is None or table["type"] != "table":
        raise HTTPException(404, "There is no table with this id.")
    return table


@app.get("/api/tables")
def find_tables(q: str = Query(min_length=2, max_length=CONFIG["question_max_chars"])) -> list[dict]:
    """Tables matching a few words, best first."""
    return [
        {
            "id": table["id"],
            "title": table["title"],
            "label": display_label(table),
            "columns": table["columns"],
            "row_count": len(table["rows"]),
        }
        for table in pipeline.index.find_tables(q)
    ]


@app.get("/api/tables/{table_id}")
def table(table_id: str) -> dict:
    """One table as data: its columns and rows, its source, and where each row is on the scan."""
    unit = get_table(table_id)
    position = table_positions.get(table_id)
    return {
        "source": Passage.from_unit(unit),
        "columns": unit["columns"],
        "rows": unit["rows"],
        "mixed_rows": position["mixed"] if position else [],
        "position": position,
    }


@app.get("/api/tables/{table_id}/csv")
def table_csv(table_id: str) -> Response:
    """The table for a spreadsheet or program. Each row carries its source and a warning when the
    OCR mixed two printed rows, so a value never travels without them."""
    unit = get_table(table_id)
    mixed = set(table_positions.get(table_id, {}).get("mixed", []))
    file = io.StringIO()
    writer = csv.writer(file)
    writer.writerow([*unit["columns"], "source", "warning"])
    for number, row in enumerate(unit["rows"]):
        writer.writerow([*row, display_label(unit), "check against the scan" if number in mixed else ""])
    headers = {"Content-Disposition": f'attachment; filename="{table_id}.csv"'}
    return Response("\ufeff" + file.getvalue(), media_type="text/csv; charset=utf-8", headers=headers)


@app.get("/page/{book}/{page}")
def page_image(book: str, page: int) -> FileResponse:
    image = renderer.get_page_image(book, page)
    if image is None:
        raise HTTPException(404)
    return FileResponse(image, headers={"Cache-Control": "public, max-age=86400"})


class WebPageFiles(StaticFiles):
    """The browser asks for a newer version each time, so an update never mixes old and new scripts."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


app.mount("/", WebPageFiles(directory=PROJECT_DIR / "static", html=True))
