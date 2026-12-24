"""Run the answer checker over every saved answer (no LLM needed) -> evals/checker_report.md

  python evals/eval_checker.py

For each answer it records what the checker decided. The interesting rows are the ones it did not
pass as verified: each is listed with the flagged number, so a person can judge whether the checker
was right (a real problem caught) or too strict (a correct answer flagged)."""

import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))
from checker import check_answer  # noqa: E402

STATUSES = ("verified", "corrected", "unverified", "not_found")
db = sqlite3.connect(PROJECT_DIR / "index/units.db")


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
            text = result.get("raw_answer", result["answer"])
            check = check_answer(result["question"], text, [load_unit(s["id"]) for s in result["sources"]])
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
