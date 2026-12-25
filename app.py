"""Web app: question box -> 5 passages (fast) -> checked answer (slow on CPU) -> page image with highlights.

  uvicorn app:app --port 8000        then open http://localhost:8000

Two calls on purpose: /api/search returns in about a second, so the engineer reads the passages
while the model is still writing on a CPU. Search is deterministic, so /api/answer finds the same
5 passages and its [n] match the cards already on screen.

Endpoints only: the work is done by AnswerPipeline and PageRenderer."""

import csv
import io
import logging

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from answer_writer import estimate_answer_seconds, make_passage_label
from audit_log import AuditLog
from config_loader import PROJECT_DIR, load_config
from evidence import find_evidence, find_headline, find_proof_number, load_table_positions
from page_renderer import PageRenderer
from pipeline import AnswerPipeline

CONFIG = load_config()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

# What an answer response copies as it is from a pipeline result
RESULT_FIELDS = (
    "question", "answer", "status", "flags", "moves", "numbers", "cited", "timing", "looked_further",
)  # fmt: skip

pipeline = AnswerPipeline()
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
app = FastAPI(title="Railway civil engineering books: ask a question")


class Question(BaseModel):
    q: str = Field(min_length=CONFIG["question_min_chars"], max_length=CONFIG["question_max_chars"])
    look_further: bool = False  # read the passages ranked after the first 5


def display_label(unit: dict) -> str:
    """The label the LLM sees, tidied for people: "clause Appendix 19.13" -> "Appendix 19.13"."""
    return make_passage_label(unit).replace("clause Appendix", "Appendix")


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
        return cls(**fields, label=display_label(unit))


class SearchResponse(BaseModel):
    sources: list[Passage]
    estimate_s: int  # how long the answer will take on the live server


class AnswerResponse(BaseModel):
    question: str
    answer: str
    status: str
    headline: str | None  # "9.66 kg/m", when the answer is one value
    proof: int | None  # the cited passage to open first: 2 is sources[1]
    evidence: dict | None  # where that passage proves the answer (see evidence.py)
    standards: list[str]
    related: list[Passage]
    flags: list[dict]
    moves: list[dict]
    numbers: list[dict]
    cited: list[int]
    timing: dict
    looked_further: bool
    sources: list[Passage]
    record_id: str


def make_response(result: dict, record_id: str) -> AnswerResponse:
    """Everything the page shows for an answer, whether it was written now or read from the audit log."""
    headline = proof = evidence = None
    standards, related = [], []
    if result["cited"] and result["status"] in ("verified", "corrected"):
        proof = find_proof_number(result["answer"], result["cited"], result["moves"])
        passage = result["sources"][proof - 1]
        headline = find_headline(result["question"], result["answer"])
        evidence = find_evidence(result["question"], result["answer"], passage, table_positions)
        standards, related = pipeline.index.find_related(passage)
    return AnswerResponse(
        **{name: result[name] for name in RESULT_FIELDS},
        headline=headline,
        proof=proof,
        evidence=evidence,
        standards=standards,
        related=[Passage.from_unit(unit) for unit in related],
        sources=[Passage.from_unit(unit) for unit in result["sources"]],
        record_id=record_id,
    )


@app.post("/api/search")
def search(question: Question) -> SearchResponse:
    results = pipeline.find_passages(question.q, question.look_further)
    return SearchResponse(
        sources=[Passage.from_unit(result) for result in results],
        estimate_s=estimate_answer_seconds(pipeline.writer.first_messages(question.q, results)),
    )


@app.post("/api/answer")
def answer(question: Question) -> AnswerResponse:
    try:
        result = pipeline.answer(question.q, question.look_further)
    except OSError as error:  # Ollama is down or timed out
        raise HTTPException(503, f"The language model is not reachable: {error}") from error
    record_id = audit_log.record(result)
    logger.info("answered in %.1f s, %s, record %s", result["timing"]["total_s"], result["status"], record_id)
    return make_response(result, record_id)


@app.get("/api/answer/{record_id}")
def saved_answer(record_id: str) -> AnswerResponse:
    """An earlier answer, rebuilt from the audit log: a link to an answer opens at once."""
    entry = audit_record(record_id)
    sources = [
        {**pipeline.index.get_unit_by_name(passage["id"]), "found_by": passage["found_by"]}
        for passage in entry["passages"]
    ]
    result = {
        "question": entry["question"],
        "answer": entry["answer_shown"],
        "status": entry["checker_status"],
        "flags": entry["checker_flags"],
        "moves": entry["citations_added_by_checker"],
        "numbers": entry.get("numbers_checked", []),  # not in records from before this field existed
        "looked_further": entry.get("looked_further", False),
        "cited": entry["cited"],
        "timing": entry["timing"],
        "sources": sources,
    }
    return make_response(result, record_id)


@app.get("/api/record/{record_id}")
def audit_record(record_id: str) -> dict:
    """The full audit trail of one answer: passages and their search ranks, the raw LLM answer,
    the checker's verdict and the timings."""
    entry = audit_log.find(record_id)
    if entry is None:
        raise HTTPException(404, "There is no answer with this link.")
    return entry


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


app.mount("/", StaticFiles(directory=PROJECT_DIR / "static", html=True))
