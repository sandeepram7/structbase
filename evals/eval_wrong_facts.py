"""What happens when the question itself contains a wrong fact, or asks for something the books do not say?

python -m evals.eval_wrong_facts      (about 3 minutes on a graphics card) -> evals/wrong_facts_report.md

corrected  the answer holds the right fact from the book
refused    "No answer found": safe, but less helpful
read it    neither, so a person has to read the answer in the report"""

import json

from pipeline import build_pipeline
from shared.config_loader import PROJECT_DIR


def judge(result: dict, right: str | None) -> str:
    if result["status"] == "not_found":
        return "refused"
    if right and right.lower() in result["answer"].lower():
        return "corrected"
    return "read it"


def main() -> None:
    data = json.loads((PROJECT_DIR / "evals/wrong_facts.json").read_text(encoding="utf-8"))
    pipeline = build_pipeline()
    groups = {
        "Questions with a wrong fact": [(test["q"], test["right"]) for test in data["wrong_facts"]],
        "Questions the books do not answer": [(question, None) for question in data["not_in_books"]],
    }

    summary, details = [], []
    for name, questions in groups.items():
        verdicts = []
        for question, right in questions:
            result = pipeline.answer(question)
            verdicts.append(judge(result, right))
            answer = result["answer"].replace("\n", " ").replace("|", "/")
            details.append(f"| {question} | {verdicts[-1]} | {answer} |")
            print(details[-1], flush=True)
        counts = " | ".join(str(verdicts.count(verdict)) for verdict in ("corrected", "refused", "read it"))
        summary.append(f"| {name} | {len(questions)} | {counts} |")

    report = [
        "# Questions with a wrong fact",
        "",
        "| Group | Questions | Corrected | Refused | Read it |",
        "|---|---|---|---|---|",
        *summary,
        "",
        "| Question | Verdict | Answer |",
        "|---|---|---|",
        *details,
    ]
    (PROJECT_DIR / "evals/wrong_facts_report.md").write_text("\n".join(report) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(summary))


if __name__ == "__main__":
    main()
