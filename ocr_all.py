"""Full OCR of the 3 books with Docling, 50 pages per chunk.
Each chunk is saved as JSON (keeps page number + bbox for highlighting) and markdown.
Rerun any time: chunks already on disk are skipped, so a crash or sleep loses at most one chunk.
Run with USE_HUB_KERNELS=NO (the formula model's Triton kernels don't exist on Windows)."""
import logging, os, subprocess, sys, time
from pathlib import Path

os.environ.setdefault("USE_HUB_KERNELS", "NO")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
from docling.document_converter import DocumentConverter, PdfFormatOption

ROOT = Path(__file__).parent
OUT = ROOT / "ocr_out"
CHUNK = 50
BOOKS = {f"part{i}": ROOT / f"Indian railway cilivil engg part {i}.pdf" for i in (1, 2, 3)}

OUT.mkdir(exist_ok=True)
logging.basicConfig(filename=OUT / "run.log", level=logging.WARNING,
                    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("ocr_all")
log.setLevel(logging.INFO)

opts = PdfPipelineOptions(do_ocr=True, do_table_structure=True, do_formula_enrichment=True,
                          accelerator_options=AcceleratorOptions(device=AcceleratorDevice.CUDA))
opts.ocr_options.force_full_page_ocr = True  # scans have no text layer
opts.table_structure_options.mode = TableFormerMode.ACCURATE
conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})


def n_pages(pdf: Path) -> int:
    info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout
    return int(next(l.split()[-1] for l in info.splitlines() if l.startswith("Pages:")))


for name, pdf in BOOKS.items():
    total = n_pages(pdf)
    (OUT / name).mkdir(exist_ok=True)
    for start in range(1, total + 1, CHUNK):
        end = min(start + CHUNK - 1, total)
        stem = OUT / name / f"p{start:04d}-{end:04d}"
        if stem.with_suffix(".json").exists():
            continue
        t = time.time()
        try:
            doc = conv.convert(pdf, page_range=(start, end)).document
        except Exception:
            log.exception("FAILED %s pages %d-%d", name, start, end)
            continue  # rerun later retries only the failed chunks
        stem.with_suffix(".md").write_text(doc.export_to_markdown(), encoding="utf-8")
        doc.save_as_json(stem.with_suffix(".json"))  # written last = chunk is complete
        msg = f"{name} {start}-{end} done in {time.time() - t:.0f}s"
        log.info(msg)
        print(msg, flush=True)
