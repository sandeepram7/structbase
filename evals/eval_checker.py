"""Run the answer checker over every saved answer (no LLM needed) -> evals/checker_report.md

  python -m evals.eval_checker

For each answer it records what the checker decided. The interesting rows are the ones it did not
pass as verified: each is listed with the flagged number, so a person can judge whether the checker
was right (a real problem caught) or too strict (a correct answer flagged)."""

import json
import sqlite3
from collections import Counter

from answering.checker import AnswerChecker
from shared.books import DATABASE_FILE
from shared.config_loader import PROJECT_DIR

STATUSES = ("verified", "corrected", "unverified", "not_found")
db = sqlite3.connect(DATABASE_FILE)


def load_unit(unit_id: str) -> dict:
    row = db.execute("select json from units where id=?", (unit_id,)).fetchone()
    return json.loads(row[0])


def explain(check: dict) -> str:
    """Why the checker did not simply pass this answer."""
    if check["moves"]:
        return "; ".join(f"{m['number']} cited {m['cited']} but found in [{m['found_in']}]" for m in check["moves"])
    if check["flags"]:
        return "; ".join(flag.get("number", flag.get("reason")) for flag in check["flags"])
    return "said not found"


def main() -> None:
    report = [
        "# Checker results on saved answers",
        "",
        "| Run | verified | corrected | unverified | not_found |",
        "|---|---|---|---|---|",
    ]
    details = []
    for run_file in sorted((PROJECT_DIR / "evals/answers").rglob("*.jsonl")):
        run_name = f"{run_file.parent.name}/{run_file.stem}"
        with open(run_file, encoding="utf-8") as file:
            results = [json.loads(line) for line in file][:-1]  # the last line is the run summary
        counts = Counter()
        for result in results:
            if result.get("off_topic"):  # refused before the LLM wrote anything, so there is nothing to check
                counts["not_found"] += 1
                continue
            text = result.get("raw_answer", result["answer"])
            passages = [load_unit(source["id"]) for source in result["sources"]]
            check = AnswerChecker(result["question"], passages).check(text)
            counts[check["status"]] += 1
            surprising_not_found = (check["status"] == "not_found") != bool(result.get("out_of_book"))
            if check["status"] in ("corrected", "unverified") or surprising_not_found:
                question = result["question"][:60]
                details.append(f"| {run_name} | {question} | {check['status']} | {explain(check)} | {text[:160]!r} |")
        report.append(f"| {run_name} | " + " | ".join(str(counts[status]) for status in STATUSES) + " |")
    report += [
        "",
        "## Every answer not passed as verified",
        "",
        "| Run | Question | Status | Why | Answer |",
        "|---|---|---|---|---|",
        *details,
    ]
    (PROJECT_DIR / "evals/checker_report.md").write_text("\n".join(report), encoding="utf-8", newline="\n")
    print("\n".join(report))


if __name__ == "__main__":
    main()
