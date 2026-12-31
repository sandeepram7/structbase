"""Compare every saved answer run in evals/answers/*.jsonl -> evals/answer_report.md

  python -m evals.answer_report

Two ways to score a citation:
  strict  the cited passage is the exact one in the answer key (book + page + key phrase)
  fair    the cited passage contains the key phrase, whatever its page: the books repeat facts
          in neighbouring clauses, and citing either is a correct reference for an engineer"""

import json
import sqlite3

from answering.prompts import NOT_FOUND_REPLY
from evals.eval_retrieval import normalise
from shared.books import DATABASE_FILE
from shared.config_loader import PROJECT_DIR

db = sqlite3.connect(DATABASE_FILE)


def unit_text(unit_id: str) -> str:
    row = db.execute("select json from units where id=?", (unit_id,)).fetchone()
    return json.loads(row[0])["text"]


def cites_key_phrase(result: dict, key: str) -> bool:
    return any(normalise(key) in normalise(unit_text(result["sources"][n - 1]["id"])) for n in result["cited"])


def main() -> None:
    tests = json.loads((PROJECT_DIR / "evals/questions.json").read_text(encoding="utf-8"))["questions"]
    key_by_question = {test["q"]: test["key"] for test in tests}
    report = [
        "# Answer test results",
        "",
        "Each model answered from the same top 5 passages. strict = cited the exact passage in the answer key. "
        "fair = cited a passage that contains the answer. Times are per answer; CPU runs use every 8th question.",
        "",
        "| Model | Device | Questions | Cites right (strict) | Cites right (fair) | Wrongly said not found "
        "| Refused out-of-book | Median time | Slowest | Median answer length (tokens) |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    misses = []
    for run_file in sorted((PROJECT_DIR / "evals/answers").glob("*.jsonl")):
        with open(run_file, encoding="utf-8") as file:
            results = [json.loads(line) for line in file]
        summary = results.pop()["summary"]
        for result in results:  # re-judge with the current rule, so older runs are scored the same way
            is_refusal = NOT_FOUND_REPLY in result["answer"].upper() and not result["cited"]
            result["not_found"] = is_refusal or result.get("off_topic", False)
        in_book = [r for r in results if not r.get("out_of_book")]
        out_of_book = [r for r in results if r.get("out_of_book")]
        refused_in_book = sum(r["not_found"] and r["in_top5"] for r in in_book)
        refused_out_of_book = sum(r["not_found"] for r in out_of_book)
        fair = [r for r in in_book if r["cites_right"] or cites_key_phrase(r, key_by_question[r["question"]])]
        report.append(
            f"| {summary['model']} | {summary['device']} | {len(in_book)} | {summary['cites_right']} | "
            f"{len(fair)}/{len(in_book)} | {refused_in_book}/{len(in_book)} | "
            f"{refused_out_of_book}/{len(out_of_book)} | "
            f"{summary['median_s']:.1f}s | {summary['max_s']:.1f}s | {summary['median_answer_tokens']:.0f} |"
        )
        if summary["device"] == "gpu":
            for result in in_book:
                if result not in fair:
                    what = "said not found" if result["not_found"] else f"cited {result['cited']}"
                    misses.append(f"| {summary['model']} | {result['question']} | {what} |")
    report += [
        "",
        "## Real misses (GPU runs, fair scoring)",
        "",
        "| Model | Question | What it did |",
        "|---|---|---|",
        *misses,
    ]
    (PROJECT_DIR / "evals/answer_report.md").write_text("\n".join(report), encoding="utf-8", newline="\n")
    print("\n".join(report))


if __name__ == "__main__":
    main()
