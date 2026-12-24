"""Run the stage 7 checker over every saved answer (no LLM needed) -> tests/checker_report.md

For each answer it records what the checker decided. The interesting rows are the ones it did not
pass as verified: each is printed with the flagged number so a person can judge whether the checker
was right (a real problem caught) or too strict (a correct answer flagged)."""
import json, sqlite3, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from answer import check  # noqa: E402

db = sqlite3.connect(ROOT / "index/units.db")
unit = lambda uid: json.loads(db.execute("select json from units where id=?", (uid,)).fetchone()[0])

out, detail = ["# Checker results on saved answers", "", "| Run | verified | corrected | unverified | not_found |",
               "|---|---|---|---|---|"], []
for f in sorted((ROOT / "tests/answers").rglob("*.jsonl")):
    rows = [json.loads(l) for l in open(f, encoding="utf-8")][:-1]
    counts = Counter()
    for r in rows:
        text = r.get("raw_answer", r["answer"])
        c = check(r["question"], text, [unit(s["id"]) for s in r["sources"]])
        counts[c["status"]] += 1
        if c["status"] in ("corrected", "unverified") or (c["status"] == "not_found") != bool(r.get("out_of_book")):
            what = "; ".join(f"{m['number']} cited {m['cited']} but found in [{m['found_in']}]" for m in c["moves"]) or \
                   "; ".join(fl.get("number", fl.get("reason")) for fl in c["flags"]) or "said not found"
            detail.append(f"| {f.parent.name}/{f.stem} | {r['question'][:60]} | {c['status']} | {what} | {text[:160]!r} |")
    name = f"{f.parent.name}/{f.stem}"
    out.append(f"| {name} | " + " | ".join(str(counts[s]) for s in ("verified", "corrected", "unverified", "not_found")) + " |")
out += ["", "## Every answer not passed as verified", "", "| Run | Question | Status | Why | Answer |", "|---|---|---|---|---|", *detail]
(ROOT / "tests/checker_report.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out))
