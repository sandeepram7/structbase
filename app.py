"""Web app: question box -> 5 passages (fast) -> checked answer (slow on CPU) -> page image with highlights.

  uvicorn app:app --port 8000        then open http://localhost:8000

Two calls on purpose: /api/search returns in about a second, so the engineer reads the passages while
the model is still writing on a CPU (30 s to a few minutes). Search is deterministic, so /api/answer
finds the same 5 passages and its [n] match the cards already on screen."""
import threading
from pathlib import Path

import pypdfium2 as pdfium
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from answer import answer, label
from search import Index

ROOT = Path(__file__).parent
PDF = {b: ROOT / f"Indian railway cilivil engg part {b[-1]}.pdf" for b in ("part1", "part2", "part3")}
PAGES = ROOT / "cache" / "pages"
PAGES.mkdir(parents=True, exist_ok=True)
WIDTH = 1000  # px: small print in tables stays readable, ~200 KB a page

ix = Index()
docs = {b: pdfium.PdfDocument(p) for b, p in PDF.items()}
render_lock = threading.Lock()  # pdfium is not thread-safe
app = FastAPI()


class Ask(BaseModel):
    q: str = Field(min_length=3, max_length=500)


def card(h):
    keep = ("id", "type", "book", "clause", "title", "section", "text", "pdf_pages", "printed_pages", "boxes", "found_by")
    return {**{k: h.get(k) for k in keep}, "label": label(h)}


@app.post("/api/search")
def search(a: Ask):
    return {"sources": [card(h) for h in ix.search(a.q)]}


@app.post("/api/answer")
def ask(a: Ask):
    try:
        r = answer(a.q, ix)
    except OSError as e:  # Ollama down or timed out
        raise HTTPException(503, f"The language model is not reachable: {e}")
    return {**{k: r[k] for k in ("answer", "status", "flags", "moves", "cited", "timing")},
            "sources": [card(h) for h in r["sources"]]}


@app.get("/page/{book}/{page}")
def page(book: str, page: int):
    if book not in docs or not 1 <= page <= len(docs[book]):
        raise HTTPException(404)
    f = PAGES / f"{book}-{page}.jpg"
    if not f.exists():
        with render_lock:
            if not f.exists():  # another request may have drawn it while we waited
                pg = docs[book][page - 1]
                tmp = f.with_suffix(".tmp")  # write then rename: never serve a half-written file
                pg.render(scale=WIDTH / pg.get_width()).to_pil().convert("RGB").save(tmp, "JPEG", quality=65)
                tmp.replace(f)
    return FileResponse(f, headers={"Cache-Control": "public, max-age=86400"})


app.mount("/", StaticFiles(directory=ROOT / "static", html=True))
