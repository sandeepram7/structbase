"""The web server: one short function for each address the page calls.

  uvicorn app:app --port 8000        then open http://localhost:8000

The page searches first and asks for the answer in a second call, so an engineer can read the
passages while the model is still writing."""

import asyncio
import logging

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from answering.conversation import Conversation
from answering.follow_up import complete_question
from audit_log import AuditLog
from display.answer_view import AnswerView
from display.messages import (
    AnswerResponse,
    CompleteQuestion,
    Event,
    FollowUp,
    PageList,
    PageRequest,
    Passage,
    Question,
    SearchResponse,
)
from display.page_renderer import PageRenderer
from display.table_view import TableView
from pipeline import build_pipeline
from shared.books import BOOK_NAMES, get_pdf_path
from shared.config_loader import PROJECT_DIR, load_config
from shared.ollama_client import OllamaError, StoppedError, StopSignal, stop_signal

CONFIG = load_config()
CLOSED_BY_THE_PAGE = 499
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)

pipeline = build_pipeline()
store = pipeline.search.store
answer_view = AnswerView(store, pipeline.search)
table_view = TableView(store, answer_view.table_positions)
audit_log = AuditLog(PROJECT_DIR / "logs", CONFIG["embedding_model"])
renderer = PageRenderer(
    pdf_paths={book: get_pdf_path(book) for book in BOOK_NAMES},
    cache_dir=PROJECT_DIR / "cache" / "pages",
    width_px=CONFIG["page_image_width_px"],
    jpeg_quality=CONFIG["page_image_jpeg_quality"],
)
app = FastAPI(title="StructBase")


@app.exception_handler(OllamaError)
def report_model_problem(request: Request, error: OllamaError) -> JSONResponse:
    return JSONResponse({"detail": f"The language model is not reachable: {error}"}, status_code=503)


# ---------- Asking a question ----------


@app.post("/api/understand")
def understand(follow_up: FollowUp) -> CompleteQuestion:
    """A follow-up as a full question."""
    conversation = Conversation(audit_log, store, follow_up.after)
    question = complete_question(pipeline.writer, follow_up.message, conversation.get_last_turns())
    return CompleteQuestion(question=question)


@app.post("/api/search")
def search(question: Question) -> SearchResponse:
    """The passages the answer will be written from."""
    passages = pipeline.find_passages(question.q, question.look_further)
    return SearchResponse(sources=[Passage.from_unit(passage) for passage in passages])


@app.post("/api/answer", response_model=AnswerResponse)
async def answer(question: Question, request: Request):
    """Writes the answer, and stops the model when the page no longer waits for it. The model works on
    one question at a time, so work that nobody waits for would hold up the next question."""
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
        return Response(status_code=CLOSED_BY_THE_PAGE)


def write_answer(question: Question) -> AnswerResponse:
    conversation = Conversation(audit_log, store, question.after)
    result = pipeline.answer(
        question.q,
        look_further=question.look_further,
        known_topics=conversation.get_known_topics(),
        just_read=conversation.get_passages_just_read(),
    )

    typed = question.typed or question.q
    record_id = audit_log.record_answer(result, typed, question.after, question.link_label)
    logger.info("answered in %.1f s, %s, record %s", result["timing"]["total_s"], result["status"], record_id)
    return answer_view.show({**result, "typed": typed, "after": question.after}, record_id)


# ---------- Lists of pages ----------


@app.post("/api/pages")
def list_pages(request: PageRequest) -> PageList:
    """Every page that mentions the given names. No LLM."""
    return answer_view.list_pages(request.model_dump())


@app.post("/api/every-page")
def make_every_page_question(question: Question) -> CompleteQuestion:
    """The question that lists every page on the topic of another question."""
    topic = pipeline.page_requests.name_topic(question.q)
    return CompleteQuestion(question=f"Which pages mention {topic}?")


# ---------- Earlier answers ----------


@app.get("/api/record/{record_id}")
def get_record(record_id: str) -> dict:
    """The full audit trail of one answer."""
    record = audit_log.find(record_id)
    if record is None:
        raise HTTPException(404, "There is no answer with this link.")
    return record


@app.get("/api/answer/{record_id}")
def get_saved_answer(record_id: str) -> AnswerResponse:
    return answer_view.show_record(get_record(record_id))


@app.get("/api/conversation/{record_id}")
def get_conversation(record_id: str) -> list[AnswerResponse]:
    """An answer and the ones before it in the same conversation, oldest first."""
    get_record(record_id)  # reports a wrong link
    return [answer_view.show_record(record) for record in audit_log.find_conversation(record_id)]


@app.post("/api/event", status_code=204)
def save_event(event: Event) -> None:
    """Feedback on an answer, and what else was used on the page. It does not say who did it."""
    audit_log.record_event(event.model_dump(exclude_none=True))


# ---------- Tables ----------


@app.get("/api/tables")
def find_tables(q: str = Query(min_length=2, max_length=CONFIG["question_max_chars"])) -> list[dict]:
    return table_view.find(q)


@app.get("/api/tables/{table_id}")
def get_table(table_id: str) -> dict:
    table = table_view.show(table_id)
    if table is None:
        raise HTTPException(404, "There is no table with this id.")
    return table


@app.get("/api/tables/{table_id}/csv")
def get_table_csv(table_id: str) -> Response:
    text = table_view.make_csv(table_id)
    if text is None:
        raise HTTPException(404, "There is no table with this id.")

    headers = {"Content-Disposition": f'attachment; filename="{table_id}.csv"'}
    excel_reads_utf8 = "\ufeff"  # without this mark, Excel shows "²" as other characters
    return Response(excel_reads_utf8 + text, media_type="text/csv; charset=utf-8", headers=headers)


# ---------- Book pages and the web page itself ----------


@app.get("/page/{book}/{page}")
def get_page_image(book: str, page: int) -> FileResponse:
    image = renderer.get_page_image(book, page)
    if image is None:
        raise HTTPException(404)
    return FileResponse(image, headers={"Cache-Control": "public, max-age=86400"})


class WebPageFiles(StaticFiles):
    """Makes the browser ask for a newer version each time, so an update never mixes old and new scripts."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


app.mount("/", WebPageFiles(directory=PROJECT_DIR / "static", html=True))
