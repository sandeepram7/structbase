"""Are follow-ups understood, and is the answer to the full question right?

  python evals/eval_follow_ups.py      (about a minute on a graphics card) -> evals/follow_up_report.md

Each follow-up in evals/follow_ups.json goes through the rewrite and then the whole pipeline."""

import json
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))
from config_loader import load_config  # noqa: E402
from follow_up import complete_question  # noqa: E402
from pipeline import AnswerPipeline  # noqa: E402


def main() -> None:
    conversations = json.loads((PROJECT_DIR / "evals/follow_ups.json").read_text(encoding="utf-8"))["conversations"]
    pipeline = AnswerPipeline()
    max_chars = load_config()["question_max_chars"]
    rows, understood, answered = [], 0, 0
    for conversation in conversations:
        earlier = conversation.get("before", []) + [
            {"question": conversation["question"], "answer": conversation["answer"]}
        ]
        just_read = [passage["id"] for passage in pipeline.find_passages(conversation["question"])]
        for test in conversation["follow_ups"]:
            full = complete_question(pipeline.writer, test["message"], earlier, max_chars)
            if test.get("same"):
                is_understood = full == test["message"]
            else:
                is_understood = all(word.lower() in full.lower() for word in test["needs"]) and (
                    test.get("without", "\n") not in full.lower()
                )
            result = pipeline.answer(full, just_read=just_read)
            # An off-topic question is refused before the model is asked, so there is no answer text
            if result["not_found"]:
                result["answer"] = "NOT FOUND"
            is_right = result["status"] != "unverified" and all(
                word.lower() in result["answer"].lower() for word in test["answer"]
            )
            understood += is_understood
            answered += is_right
            marks = [("yes" if ok else "**no**") for ok in (is_understood, is_right)]
            answer = result["answer"][:160].replace("\n", " ").replace("|", "/")
            rows.append(f"| {test['message']} | {full} | {marks[0]} | {marks[1]} | {answer} |")
            print(rows[-1], flush=True)
    report = [
        "# Follow-up questions",
        "",
        f"Understood: **{understood} of {len(rows)}**. Right answer: **{answered} of {len(rows)}**.",
        "",
        "| Typed | Understood as | Understood | Right answer | Answer |",
        "|---|---|---|---|---|",
        *rows,
    ]
    (PROJECT_DIR / "evals/follow_up_report.md").write_text("\n".join(report) + "\n", encoding="utf-8", newline="\n")
    print(report[2])


if __name__ == "__main__":
    main()
