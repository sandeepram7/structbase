"""Robustness: do search and answers hold up when the same questions are asked in new words?

  python evals/eval_paraphrases.py      (a few minutes on a graphics card) -> evals/paraphrase_report.md

Each rewrite in evals/paraphrases.json is run through the full pipeline (search, LLM, checker) and
scored three ways, using the original question's answer key and facts:
  in top 5         the correct passage is among the 5 the LLM reads
  wrongly refused  the LLM said "not found" although the books answer it
  correct          the answer states every fact the book gives
The search setup and the seat rule were fixed before these rewrites were written, so this also
tests whether they hold on questions they were not tuned on."""

import json
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))
sys.path.insert(0, str(PROJECT_DIR / "evals"))
from eval_correctness import missing_facts  # noqa: E402
from eval_retrieval import is_correct  # noqa: E402
from pipeline import AnswerPipeline  # noqa: E402


def main() -> None:
    tests = {
        t["q"]: t for t in json.loads((PROJECT_DIR / "evals/questions.json").read_text(encoding="utf-8"))["questions"]
    }
    rewrites = json.loads((PROJECT_DIR / "evals/paraphrases.json").read_text(encoding="utf-8"))["rewrites"]
    pipeline = AnswerPipeline()

    rows, in_top5, refused, correct, total = [], 0, 0, 0, 0
    for original, questions in rewrites.items():
        test = tests[original]
        for question in questions:
            result = pipeline.answer(question)
            rank = next((n for n, unit in enumerate(result["sources"], start=1) if is_correct(unit, test)), None)
            missing = missing_facts(result["answer"], test["facts"])
            total += 1
            in_top5 += rank is not None
            refused += result["not_found"]
            correct += not missing and not result["not_found"]
            verdict = (
                "refused" if result["not_found"] else ("correct" if not missing else f"missing {', '.join(missing)}")
            )
            rows.append(f"| {question} | {rank or 'not in top 5'} | {verdict} | {result['answer'][:120]!r} |")
            print(rows[-1], flush=True)

    report = [
        "# New phrasings of test questions",
        "",
        f"{total} rewrites of {len(rewrites)} questions, run through search, the LLM and the checker.",
        "",
        "| Check | Result |",
        "|---|---|",
        f"| Correct passage in top 5 | {in_top5} of {total} |",
        f"| Wrongly said not found | {refused} of {total} |",
        f"| Answer states the book's fact | {correct} of {total} |",
        "",
        "| Rewrite | Rank of correct passage | Answer | Text |",
        "|---|---|---|---|",
        *rows,
    ]
    (PROJECT_DIR / "evals/paraphrase_report.md").write_text("\n".join(report) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(report[:9]))


if __name__ == "__main__":
    main()
