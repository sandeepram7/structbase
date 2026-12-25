"""Answer correctness: does each saved answer state the fact the book gives? (no LLM needed)

  python evals/eval_correctness.py      -> evals/correctness_report.md

Each question in evals/questions.json has "facts": what a correct answer must state, taken from the
key passage in the book (never from model answers). A fact is a list of acceptable spellings, and
every fact must appear in the answer. Before scoring, the script confirms every fact really is in
its key passage, so a wrong fact cannot look like a wrong answer.

Matching ignores case and spaces ("2.204 62" matches "2.20462", "1 : 50" matches "1:50"), and a
number only matches a whole number ("70" does not match "700" or "1970")."""

import json
import re
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR / "evals"))
from eval_retrieval import is_correct  # noqa: E402

MAIN_RUN = "qwen3_4b-instruct_gpu"  # the model and settings the site uses


def compact(text: str) -> str:
    """Lower case, one kind of dash and multiplication sign, no spaces."""
    text = text.lower().replace("×", "x").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", "", text)


def contains(text: str, spelling: str) -> bool:
    """Is this spelling in the text? A number must not be part of a longer number."""
    target = compact(spelling)
    pattern = re.escape(target)
    if target[0].isdigit():
        pattern = r"(?<!\d)(?<!\d\.)" + pattern  # "Rs. 30" counts, the 30 in "1.30" does not
    if target[-1].isdigit():
        pattern += r"(?!\d)"
    return re.search(pattern, compact(text)) is not None


def missing_facts(text: str, facts: list[list[str]]) -> list[str]:
    """The facts with no acceptable spelling in the text, shown by their first spelling."""
    return [spellings[0] for spellings in facts if not any(contains(text, s) for s in spellings)]


def check_facts_against_book(tests: list[dict]) -> None:
    """Every fact must appear in its question's key passage: the facts come from the book."""
    with open(PROJECT_DIR / "parsed/units.jsonl", encoding="utf-8") as file:
        units = [json.loads(line) for line in file]
    problems = []
    for test in tests:
        if "facts" not in test:
            continue
        key_text = " ".join(unit["text"] for unit in units if is_correct(unit, test))
        if missing := missing_facts(key_text, test["facts"]):
            problems.append(f"{test['q']}: {missing}")
    assert not problems, "facts not found in their key passage:\n" + "\n".join(problems)


def load_run(run_file: Path) -> list[dict]:
    with open(run_file, encoding="utf-8") as file:
        return [json.loads(line) for line in file][:-1]  # the last line is the run summary


def main() -> None:
    tests = json.loads((PROJECT_DIR / "evals/questions.json").read_text(encoding="utf-8"))["questions"]
    check_facts_against_book(tests)
    facts_by_question = {test["q"]: test["facts"] for test in tests if "facts" in test}
    skipped = [test for test in tests if "facts_skipped" in test]
    notes = [test for test in tests if "facts_note" in test]

    rows, failures = [], []
    for run_file in sorted((PROJECT_DIR / "evals/answers").rglob("*.jsonl")):
        run_name = run_file.stem if run_file.parent.name == "answers" else f"{run_file.parent.name}/{run_file.stem}"
        scored = [result for result in load_run(run_file) if result["question"] in facts_by_question]
        correct = 0
        for result in scored:
            missing = missing_facts(result["answer"], facts_by_question[result["question"]])
            if not missing:
                correct += 1
            elif run_name == MAIN_RUN:
                failures.append(f"| {result['question']} | {', '.join(missing)} | {result['answer'][:200]!r} |")
        if scored:
            rows.append(f"| {run_name} | {correct} of {len(scored)} | {100 * correct / len(scored):.0f}% |")

    report = [
        "# Answer correctness on saved answers",
        "",
        f"{len(facts_by_question)} of {len(tests)} book questions have facts to check. "
        "An answer is correct when it states every fact the key passage gives. "
        f"{len(notes)} keys were widened after review, where the book gives a second correct answer "
        "(see facts_note in questions.json). "
        "CPU runs use every 8th question.",
        "",
        "| Run | Correct | Share |",
        "|---|---|---|",
        *rows,
        "",
        f"## Answers in {MAIN_RUN} missing a fact",
        "",
        "| Question | Missing | Answer |",
        "|---|---|---|",
        *(failures or ["| none | | |"]),
        "",
        "## Questions without a fact to check",
        "",
        *(f"- {test['q']} {test['facts_skipped']}" for test in skipped),
    ]
    (PROJECT_DIR / "evals/correctness_report.md").write_text("\n".join(report) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(report))


if __name__ == "__main__":
    main()
