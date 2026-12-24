"""OCR test: Docling (MIT licence) on the 16 hard pages.
Writes markdown (to read) and JSON (to keep page + bbox provenance)."""
import json, sys, time
from pathlib import Path

from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
from docling.document_converter import DocumentConverter, PdfFormatOption

src = Path(sys.argv[1] if len(sys.argv) > 1 else "test_pages.pdf")
formula = "formula" in sys.argv[2:]  # optional: formula add-on (CodeFormula model)
out = Path("out_docling_formula" if formula else "out_docling"); out.mkdir(exist_ok=True)

opts = PdfPipelineOptions(
    do_ocr=True,
    do_table_structure=True,
    accelerator_options=AcceleratorOptions(device=AcceleratorDevice.CUDA),
)
opts.ocr_options.force_full_page_ocr = True  # no text layer exists, OCR every page
opts.table_structure_options.mode = TableFormerMode.ACCURATE
opts.do_formula_enrichment = formula

conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
t = time.time()
doc = conv.convert(src).document
secs = time.time() - t

(out / "test_pages.md").write_text(doc.export_to_markdown(), encoding="utf-8")
doc.save_as_json(out / "test_pages.json")
print(f"docling: {secs:.0f}s for {len(doc.pages)} pages ({secs/len(doc.pages):.1f}s/page)")
print("ocr engine:", type(opts.ocr_options).__name__)
