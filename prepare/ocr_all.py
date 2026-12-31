"""Step 1: reads the three scanned books with Docling OCR, a batch of pages at a time.

  python -m prepare.ocr_all      (about 40 minutes on a graphics card; needs the docling environment)

Each batch is saved as JSON, with the place of every fragment on its page, and as markdown for
reading. Batches that are already saved are skipped, so the script can be stopped and run again."""

import logging
import os
import time
from pathlib import Path

# Both must be set before Docling is imported: its formula model needs parts that Windows does not have
os.environ.setdefault("USE_HUB_KERNELS", "NO")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import pypdfium2  # noqa: E402
from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions  # noqa: E402
from docling.datamodel.base_models import InputFormat  # noqa: E402
from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode  # noqa: E402
from docling.document_converter import DocumentConverter, PdfFormatOption  # noqa: E402

from shared.books import BOOK_NAMES, OCR_DIR, get_pdf_path  # noqa: E402
from shared.config_loader import load_config  # noqa: E402

CONFIG = load_config()
logger = logging.getLogger("ocr_all")


class BookOcr:
    """Keeps the OCR models loaded, because loading them takes far longer than reading a page."""

    def __init__(self):
        options = PdfPipelineOptions(
            do_ocr=True,
            do_table_structure=True,
            do_formula_enrichment=True,  # writes formulas as LaTeX
            accelerator_options=AcceleratorOptions(device=AcceleratorDevice.CUDA),
        )
        options.ocr_options.force_full_page_ocr = True  # the scans have no text of their own
        options.table_structure_options.mode = TableFormerMode.ACCURATE
        self.converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})

    def read_book(self, book: str) -> None:
        pdf = get_pdf_path(book)
        folder = OCR_DIR / book
        folder.mkdir(parents=True, exist_ok=True)

        for first_page, last_page in split_into_batches(count_pages(pdf)):
            output = folder / f"p{first_page:04d}-{last_page:04d}.json"
            if output.exists():
                continue
            started = time.time()
            try:
                self._read_batch(pdf, first_page, last_page, output)
            except Exception:  # one bad batch must not stop the whole run; the next run tries it again
                logger.exception("FAILED %s pages %d-%d", book, first_page, last_page)
                continue
            logger.info("%s pages %d-%d done in %.0f s", book, first_page, last_page, time.time() - started)

    def _read_batch(self, pdf: Path, first_page: int, last_page: int, output: Path) -> None:
        document = self.converter.convert(pdf, page_range=(first_page, last_page)).document
        output.with_suffix(".md").write_text(document.export_to_markdown(), encoding="utf-8")
        document.save_as_json(output)  # written last: when it exists, the batch is complete


def count_pages(pdf: Path) -> int:
    with pypdfium2.PdfDocument(pdf) as document:
        return len(document)


def split_into_batches(page_count: int) -> list[tuple[int, int]]:
    """[(1, 50), (51, 100), ...]"""
    size = CONFIG["ocr_pages_per_batch"]
    return [(first, min(first + size - 1, page_count)) for first in range(1, page_count + 1, size)]


def main() -> None:
    OCR_DIR.mkdir(exist_ok=True)
    # Docling logs a lot, so only this script reports at INFO level
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler(OCR_DIR / "run.log")],
    )
    logger.setLevel(logging.INFO)

    ocr = BookOcr()
    for book in BOOK_NAMES:
        ocr.read_book(book)


if __name__ == "__main__":
    main()
