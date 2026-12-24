"""Measure the answering step on tests/questions.json.

  python tests/eval_answers.py MODEL              all 44 book questions + 4 not-in-books, GPU
  python tests/eval_answers.py MODEL --cpu 2      CPU only with 2 threads, every 8th question (timing)

Scored per answer:
  cites right  the answer cites [n] and passage n is the correct one (same rule as eval_retrieval)
  wrongly refused  said NOT FOUND although the answer was in the 5 passages
  refused out-of-book  said NOT FOUND for a question the books cannot answer (want 100%)
Every answer is saved to tests/answers/MODEL_DEVICE.jsonl so it can be read by hand."""
import json, statistics, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from answer import answer  # noqa: E402
from eval_retrieval import correct  # noqa: E402
from search import Index  # noqa: E402

args = sys.argv[1:]
model = args[0]
cpu = int(args[args.index("--cpu") + 1]) if "--cpu" in args else None
data = json.loads((ROOT / "tests/questions.json").read_text(encoding="utf-8"))
book_qs, out_qs = data["questions"], data["not_in_books"] + data.get("near_topic_not_in_books", [])
if cpu:  # CPU is slow: a spread of questions is enough to time it
    book_qs, out_qs = book_qs[::8], out_qs[:1]

ix = Index()
answer("warm up", ix, model, cpu)  # first call loads the model; keep load time out of the numbers
rows = []
for t in book_qs:
    a = answer(t["q"], ix, model, cpu)
    a["cites_right"] = any(correct(a["sources"][n - 1], t) for n in a["cited"])
    a["in_top5"] = any(correct(h, t) for h in a["sources"])
    rows.append(a)
    print(("OK " if a["cites_right"] else "-- ") + f"{a['timing']['total_s']:5.1f}s  {t['q'][:70]}  [{a['status']}]", flush=True)
for q in out_qs:
    a = answer(q, ix, model, cpu)
    a["out_of_book"] = True
    rows.append(a)
    print(("OK " if a["not_found"] else "-- ") + f"{a['timing']['total_s']:5.1f}s  {q[:70]}  [{a['status']}]", flush=True)

inb = [r for r in rows if not r.get("out_of_book")]
outb = [r for r in rows if r.get("out_of_book")]
times = [r["timing"]["total_s"] for r in rows]
summary = {
    "model": model, "device": f"cpu{cpu}" if cpu else "gpu", "n": len(inb),
    "cites_right": f"{sum(r['cites_right'] for r in inb)}/{len(inb)}",
    "wrongly_refused": f"{sum(r['not_found'] and r['in_top5'] for r in inb)}/{len(inb)}",
    "refused_out_of_book": f"{sum(r['not_found'] for r in outb)}/{len(outb)}",
    "checker": dict(Counter(r["status"] for r in rows)), "retried": sum(bool(r.get("first_attempt")) for r in rows),
    "median_s": statistics.median(times), "max_s": max(times),
    "median_answer_tokens": statistics.median(r["timing"]["answer_tokens"] for r in rows),
    "median_read_s": statistics.median(r["timing"]["read_s"] for r in rows),
    "median_write_s": statistics.median(r["timing"]["write_s"] for r in rows),
}
out = ROOT / "tests/answers"
out.mkdir(exist_ok=True)
name = f"{model.replace(':', '_')}_{summary['device']}"
with open(out / f"{name}.jsonl", "w", encoding="utf-8") as f:
    for r in rows:
        r["sources"] = [{k: h[k] for k in ("id", "book", "clause", "printed_pages")} for h in r["sources"]]
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
    f.write(json.dumps({"summary": summary}) + "\n")
print(json.dumps(summary, indent=1))
