"""Reads the 3 scanned books with Docling OCR, a batch of pages at a time.

  python ocr_all.py      (about 40 minutes on a graphics card; needs the docling environment)

Each batch is saved as JSON (keeps page numbers and boxes for highlighting) and as markdown.
Run it again any time: batches already on disk are skipped, so a crash or sleep loses at most one
batch, and a failed batch is retried on the next run."""

import logging
import os
import subprocess
import time
from pathlib import Path

# Must be set before Docling is imported: the formula model's Triton kernels do not exist on Windows
os.environ.setdefault("USE_HUB_KERNELS", "NO")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions  # noqa: E402
from docling.datamodel.base_models import InputFormat  # noqa: E402
from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode  # noqa: E402
from docling.document_converter import DocumentConverter, PdfFormatOption  # noqa: E402

from config_loader import PROJECT_DIR, load_config  # noqa: E402

CONFIG = load_config()
OUTPUT_DIR = PROJECT_DIR / "ocr_out"
BOOKS = {f"part{i}": PROJECT_DIR / f"Indian railway cilivil engg part {i}.pdf" for i in (1, 2, 3)}
logger = logging.getLogger("ocr_all")


def count_pages(pdf: Path) -> int:
    info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout
    pages_line = next(line for line in info.splitlines() if line.startswith("Pages:"))
    return int(pages_line.split()[-1])


class BookOcr:
    def __init__(self):
        options = PdfPipelineOptions(
            do_ocr=True,
            do_table_structure=True,
            do_formula_enrichment=True,  # writes standalone formulas as LaTeX
            accelerator_options=AcceleratorOptions(device=AcceleratorDevice.CUDA),
        )
        options.ocr_options.force_full_page_ocr = True  # the scans have no text layer to fall back on
        options.table_structure_options.mode = TableFormerMode.ACCURATE  # tables matter most here
        self.converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})

    def convert_batch(self, pdf: Path, first_page: int, last_page: int, output_stem: Path) -> None:
        document = self.converter.convert(pdf, page_range=(first_page, last_page)).document
        output_stem.with_suffix(".md").write_text(document.export_to_markdown(), encoding="utf-8")
        document.save_as_json(
            output_stem.with_suffix(".json")
        )  # written last: its presence means the batch is complete

    def convert_book(self, name: str, pdf: Path) -> None:
        (OUTPUT_DIR / name).mkdir(exist_ok=True)
        total_pages = count_pages(pdf)
        batch_size = CONFIG["ocr_pages_per_batch"]
        for first_page in range(1, total_pages + 1, batch_size):
            last_page = min(first_page + batch_size - 1, total_pages)
            output_stem = OUTPUT_DIR / name / f"p{first_page:04d}-{last_page:04d}"
            if output_stem.with_suffix(".json").exists():
                continue
            started = time.time()
            try:
                self.convert_batch(pdf, first_page, last_page, output_stem)
            except Exception:  # one bad batch must not stop a 40 minute run; the next run retries it
                logger.exception("FAILED %s pages %d-%d", name, first_page, last_page)
                continue
            logger.info("%s pages %d-%d done in %.0f s", name, first_page, last_page, time.time() - started)


def main() -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    # Docling logs a lot at INFO level: keep libraries at WARNING and only this script at INFO
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.StreamHandler(), logging.FileHandler(OUTPUT_DIR / "run.log")],
    )
    logger.setLevel(logging.INFO)
    ocr = BookOcr()
    for name, pdf in BOOKS.items():
        ocr.convert_book(name, pdf)


if __name__ == "__main__":
    main()
