"""Web app: question box -> 5 passages (fast) -> checked answer (slow on CPU) -> page image with highlights.

  uvicorn app:app --port 8000        then open http://localhost:8000

Two calls on purpose: /api/search returns in about a second, so the engineer reads the passages
while the model is still writing on a CPU. Search is deterministic, so /api/answer finds the same
5 passages and its [n] match the cards already on screen.

Endpoints only: the work is done by AnswerPipeline and PageRenderer."""

import logging

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from answer_writer import make_passage_label
from config_loader import PROJECT_DIR, load_config
from page_renderer import PageRenderer
from pipeline import AnswerPipeline

CONFIG = load_config()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

pipeline = AnswerPipeline()
renderer = PageRenderer(
    pdf_paths={
        book: PROJECT_DIR / f"Indian railway cilivil engg part {book[-1]}.pdf" for book in ("part1", "part2", "part3")
    },
    cache_dir=PROJECT_DIR / "cache" / "pages",
    width_px=CONFIG["page_image_width_px"],
    jpeg_quality=CONFIG["page_image_jpeg_quality"],
)
app = FastAPI(title="Railway civil engineering books: ask a question")


class Question(BaseModel):
    q: str = Field(min_length=CONFIG["question_min_chars"], max_length=CONFIG["question_max_chars"])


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
    found_by: dict[str, int]
    label: str

    @classmethod
    def from_search_result(cls, result: dict) -> "Passage":
        fields = {name: result.get(name) for name in cls.model_fields if name != "label"}
        return cls(**fields, label=make_passage_label(result))


class SearchResponse(BaseModel):
    sources: list[Passage]


class AnswerResponse(BaseModel):
    answer: str
    status: str
    flags: list[dict]
    moves: list[dict]
    cited: list[int]
    timing: dict
    sources: list[Passage]


@app.post("/api/search")
def search(question: Question) -> SearchResponse:
    results = pipeline.index.search(question.q)
    return SearchResponse(sources=[Passage.from_search_result(result) for result in results])


@app.post("/api/answer")
def answer(question: Question) -> AnswerResponse:
    try:
        result = pipeline.answer(question.q)
    except OSError as error:  # Ollama is down or timed out
        raise HTTPException(503, f"The language model is not reachable: {error}") from error
    logger.info("answered in %.1f s, %s: %s", result["timing"]["total_s"], result["status"], question.q)
    return AnswerResponse(
        answer=result["answer"],
        status=result["status"],
        flags=result["flags"],
        moves=result["moves"],
        cited=result["cited"],
        timing=result["timing"],
        sources=[Passage.from_search_result(passage) for passage in result["sources"]],
    )


@app.get("/page/{book}/{page}")
def page_image(book: str, page: int) -> FileResponse:
    image = renderer.get_page_image(book, page)
    if image is None:
        raise HTTPException(404)
    return FileResponse(image, headers={"Cache-Control": "public, max-age=86400"})


app.mount("/", StaticFiles(directory=PROJECT_DIR / "static", html=True))
