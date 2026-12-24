"""Measure retrieval on tests/questions.json.

For each question we look at the top 10 results and find the rank of the first correct one
(right book, right page, contains the key phrase). Reported:
  hit@1  share of questions whose first result is correct
  hit@5  share with a correct result in the top 5 (the LLM will read the top 5)
  MRR    mean of 1/rank (rank 1 -> 1.0, rank 2 -> 0.5, not found -> 0)
Four setups are compared, to show what each part of the search adds.
Writes tests/retrieval_report.md."""
import json, re, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from search import Index  # noqa: E402

SETUPS = {
    "keyword only": ("keyword",),
    "meaning only": ("meaning",),
    "keyword + meaning": ("keyword", "meaning"),
    "exact + keyword + meaning": ("exact", "keyword", "meaning"),
    "final (+ seat rule)": ("exact", "keyword", "meaning"),
}
norm = lambda s: re.sub(r"\s+", " ", s.lower())


def correct(hit, t):
    return (hit["book"] == t["book"] and (not t["pages"] or set(hit["pdf_pages"]) & set(t["pages"]))
            and norm(t["key"]) in norm(hit["text"]))


def main():
    tests = json.loads((ROOT / "tests/questions.json").read_text(encoding="utf-8"))["questions"]
    ix = Index()

    # 1. the answer key itself must be right: the key phrase must exist on the listed pages
    all_units = [json.loads(r[0]) for r in ix.db.execute("select json from units")]
    bad = [t["q"] for t in tests if not any(correct(u, t) for u in all_units)]
    assert not bad, f"answer key not found on its pages: {bad}"

    # 2. score each setup
    rows, detail = [], defaultdict(dict)
    for name, methods in SETUPS.items():
        by_style = defaultdict(list)
        for t in tests:
            hits = ix.search(t["q"], k=5 if name.startswith("final") else 10, methods=methods,
                             seats=name.startswith("final"))
            rank = next((i for i, h in enumerate(hits, 1) if correct(h, t)), None)
            by_style[t["style"]].append(rank)
            by_style["all"].append(rank)
            detail[t["q"]][name] = rank
        for style, ranks in by_style.items():
            n = len(ranks)
            rows.append((name, style, n, sum(r == 1 for r in ranks if r) / n,
                         sum(r <= 5 for r in ranks if r) / n, sum(1 / r for r in ranks if r) / n))

    # 3. report
    out = ["# Retrieval test results", "",
           f"{len(tests)} questions. The LLM reads the top 5, so hit@5 is the number that matters most. hit@1 = correct passage ranked first. hit@5 = correct passage in the top 5. "
           "MRR = average of 1/rank (1.0 is perfect).", "",
           "| Setup | Questions | n | hit@1 | hit@5 | MRR |", "|---|---|---|---|---|---|"]
    order = ["all", "exact", "words", "paraphrase", "table"]
    for name in SETUPS:
        for style in order:
            for r in rows:
                if r[0] == name and r[1] == style:
                    out.append(f"| {name} | {style} | {r[2]} | {r[3]:.0%} | {r[4]:.0%} | {r[5]:.2f} |")
    out += ["", "## Rank of the correct passage per question (- = not in top 10)", "",
            "| Question | " + " | ".join(SETUPS) + " |", "|---|" + "---|" * len(SETUPS)]
    for q, ranks in detail.items():
        out.append(f"| {q} | " + " | ".join(str(ranks[n] or "-") for n in SETUPS) + " |")
    (ROOT / "tests/retrieval_report.md").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out[:6 + len(SETUPS) * len(order)]))


if __name__ == "__main__":
    main()
