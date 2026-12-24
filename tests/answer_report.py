"""Compare every saved answer run in tests/answers/*.jsonl -> tests/answer_report.md

Two ways to score a citation:
  strict  the cited passage is the exact one in the answer key (book + page + key phrase)
  fair    the cited passage contains the key phrase, whatever its page: the books repeat facts
          in neighbouring clauses, and citing either is a correct reference for an engineer"""
import json, re, sqlite3, statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from answer import is_not_found  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
db = sqlite3.connect(ROOT / "index/units.db")
keys = {t["q"]: t for t in json.loads((ROOT / "tests/questions.json").read_text(encoding="utf-8"))["questions"]}
norm = lambda s: re.sub(r"\s+", " ", s.lower())
text = lambda uid: json.loads(db.execute("select json from units where id=?", (uid,)).fetchone()[0])["text"]

out = ["# Answer test results", "",
       "Each model answered from the same top 5 passages. strict = cited the exact passage in the answer key. "
       "fair = cited a passage that contains the answer. Times are per answer; CPU runs use every 8th question.", "",
       "| Model | Device | Questions | Cites right (strict) | Cites right (fair) | Wrongly said not found | Refused out-of-book | Median time | Slowest | Median answer length (tokens) |",
       "|---|---|---|---|---|---|---|---|---|---|"]
misses = []
for f in sorted((ROOT / "tests/answers").glob("*.jsonl")):
    rows = [json.loads(l) for l in open(f, encoding="utf-8")]
    s = rows.pop()["summary"]
    for r in rows:  # re-judge with the current rule, so older runs are scored the same way
        r["not_found"] = is_not_found(r["answer"], r["cited"])
    inb = [r for r in rows if not r.get("out_of_book")]
    outb = [r for r in rows if r.get("out_of_book")]
    refused_in = sum(r["not_found"] and r["in_top5"] for r in inb)
    refused_out = sum(r["not_found"] for r in outb)
    fair = [r for r in inb if r["cites_right"] or any(
        norm(keys[r["question"]]["key"]) in norm(text(r["sources"][n - 1]["id"])) for n in r["cited"])]
    out.append(f"| {s['model']} | {s['device']} | {len(inb)} | {s['cites_right']} | {len(fair)}/{len(inb)} | "
               f"{refused_in}/{len(inb)} | {refused_out}/{len(outb)} | {s['median_s']:.1f}s | {s['max_s']:.1f}s | "
               f"{s['median_answer_tokens']:.0f} |")
    if s["device"] == "gpu":
        misses += [f"| {s['model']} | {r['question']} | {'said not found' if r['not_found'] else 'cited ' + str(r['cited'])} |"
                   for r in inb if r not in fair]
out += ["", "## Real misses (GPU runs, fair scoring)", "", "| Model | Question | What it did |", "|---|---|---|", *misses]
(ROOT / "tests/answer_report.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out))
