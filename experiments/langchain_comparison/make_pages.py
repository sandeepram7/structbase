"""Writes the OCR text of every page as plain Markdown: the input a standard RAG tutorial starts from.

  envs/docling/Scripts/python experiments/langchain_comparison/make_pages.py

It reads the same OCR output as prepare/parse.py but uses none of our own cutting rules."""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from docling_core.types.doc import DoclingDocument

PROJECT_DIR = Path(__file__).resolve().parents[2]
OUTPUT = PROJECT_DIR / "cache/langchain/pages.jsonl"


def read_batch(path: Path) -> list[dict]:
    document = DoclingDocument.load_from_json(path)
    return [
        {
            "book": path.parent.name,
            "page": number,
            "text": document.export_to_markdown(page_no=number, image_placeholder="", escape_underscores=False),
        }
        for number in sorted(document.pages)
    ]


if __name__ == "__main__":
    paths = sorted((PROJECT_DIR / "ocr_out").glob("part*/p*.json"))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(3) as pool, open(OUTPUT, "w", encoding="utf-8", newline="\n") as file:
        count = 0
        for pages in pool.map(read_batch, paths):
            for page in pages:
                file.write(json.dumps(page, ensure_ascii=False) + "\n")
                count += 1
    print(count, "pages")
