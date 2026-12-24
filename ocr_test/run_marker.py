"""OCR test: Marker (Surya models) on the 16 hard pages.
Writes markdown (to read) and JSON (block polygons for highlighting)."""
import sys, time
from pathlib import Path

from marker.config.parser import ConfigParser
from marker.converters.pdf import PdfConverter
from marker.models import create_model_dict
from marker.output import text_from_rendered

src = sys.argv[1] if len(sys.argv) > 1 else "test_pages.pdf"
out = Path("out_marker"); out.mkdir(exist_ok=True)
mode = sys.argv[2] if len(sys.argv) > 2 else "balanced"

models = create_model_dict(load_indra=True, no_server=mode in ("no_ocr", "fast"))
for fmt in ("markdown", "json"):
    cfg = ConfigParser({"output_format": fmt, "mode": mode, "force_ocr": True})
    conv = PdfConverter(config=cfg.generate_config_dict(), artifact_dict=models,
                        processor_list=cfg.get_processors(), renderer=cfg.get_renderer())
    t = time.time()
    rendered = conv(src)
    secs = time.time() - t
    text, ext, _ = text_from_rendered(rendered)
    (out / f"test_pages.{ext}").write_text(text, encoding="utf-8")
    print(f"marker [{mode}] {fmt}: {secs:.0f}s ({secs/16:.1f}s/page)")
