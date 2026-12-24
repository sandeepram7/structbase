"""Measure retrieval on evals/questions.json.

  python evals/eval_retrieval.py      (about 2 minutes; writes evals/retrieval_report.md)

For each question we look at the top 10 results and find the rank of the first correct one
(right book, right page, contains the key phrase). Reported:
  hit@1  share of questions whose first result is correct
  hit@5  share with a correct result in the top 5 (the LLM reads the top 5)
  MRR    mean of 1/rank (rank 1 -> 1.0, rank 2 -> 0.5, not found -> 0)
Five setups are compared, to show what each part of the search adds."""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))
from search import SearchIndex  # noqa: E402

SETUPS = {
    "keyword only": ("keyword",),
    "meaning only": ("meaning",),
    "keyword + meaning": ("keyword", "meaning"),
    "exact + keyword + meaning": ("exact", "keyword", "meaning"),
    "final (+ seat rule)": ("exact", "keyword", "meaning"),
}
STYLE_ORDER = ["all", "exact", "words", "paraphrase", "table"]


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower())


def is_correct(result: dict, test: dict) -> bool:
    """Right book, on one of the listed pages (if any), and containing the key phrase."""
    right_page = not test["pages"] or set(result["pdf_pages"]) & set(test["pages"])
    return result["book"] == test["book"] and bool(right_page) and normalise(test["key"]) in normalise(result["text"])


def main() -> None:
    tests = json.loads((PROJECT_DIR / "evals/questions.json").read_text(encoding="utf-8"))["questions"]
    index = SearchIndex()

    # 1. the answer key itself must be right: every key phrase must exist on its listed pages
    all_units = index.all_units()
    broken_keys = [test["q"] for test in tests if not any(is_correct(unit, test) for unit in all_units)]
    assert not broken_keys, f"answer key not found on its pages: {broken_keys}"

    # 2. score each setup
    rows, rank_by_question = [], defaultdict(dict)
    for setup, methods in SETUPS.items():
        is_final = setup.startswith("final")
        ranks_by_style = defaultdict(list)
        for test in tests:
            results = index.search(test["q"], top_k=5 if is_final else 10, methods=methods, use_seat_rule=is_final)
            rank = next(
                (position for position, result in enumerate(results, start=1) if is_correct(result, test)), None
            )
            ranks_by_style[test["style"]].append(rank)
            ranks_by_style["all"].append(rank)
            rank_by_question[test["q"]][setup] = rank
        for style, ranks in ranks_by_style.items():
            found = [rank for rank in ranks if rank]
            count = len(ranks)
            rows.append(
                (
                    setup,
                    style,
                    count,
                    sum(rank == 1 for rank in found) / count,
                    sum(rank <= 5 for rank in found) / count,
                    sum(1 / rank for rank in found) / count,
                )
            )

    # 3. report
    report = [
        "# Retrieval test results",
        "",
        f"{len(tests)} questions. The LLM reads the top 5, so hit@5 is the number that matters most. "
        "hit@1 = correct passage ranked first. hit@5 = correct passage in the top 5. "
        "MRR = average of 1/rank (1.0 is perfect).",
        "",
        "| Setup | Questions | n | hit@1 | hit@5 | MRR |",
        "|---|---|---|---|---|---|",
    ]
    for setup in SETUPS:
        for style in STYLE_ORDER:
            for row in rows:
                if row[0] == setup and row[1] == style:
                    report.append(f"| {setup} | {style} | {row[2]} | {row[3]:.0%} | {row[4]:.0%} | {row[5]:.2f} |")
    report += [
        "",
        "## Rank of the correct passage per question (- = not in top 10)",
        "",
        "| Question | " + " | ".join(SETUPS) + " |",
        "|---|" + "---|" * len(SETUPS),
    ]
    for question, ranks in rank_by_question.items():
        report.append(f"| {question} | " + " | ".join(str(ranks[setup] or "-") for setup in SETUPS) + " |")
    (PROJECT_DIR / "evals/retrieval_report.md").write_text("\n".join(report), encoding="utf-8", newline="\n")
    print("\n".join(report[: 6 + len(SETUPS) * len(STYLE_ORDER)]))


if __name__ == "__main__":
    main()
