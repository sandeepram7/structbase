"""Does "Look further" help, and does it stay honest? Reads passages ranked 6 to 15 for:

the 2 rewordings that the first 5 passages could not answer   (want: the right answer)
the 10 questions the books cannot answer                      (want: still refused)

python -m evals.eval_look_further      (about a minute on a graphics card)"""

import json

from pipeline import build_pipeline
from shared.config_loader import PROJECT_DIR

MISSED = ["How much of the world's water is held in the seas?", "Mass per metre of SHS 72x72x4.8?"]


def main() -> None:
    data = json.loads((PROJECT_DIR / "evals/questions.json").read_text(encoding="utf-8"))
    pipeline = build_pipeline()
    for question in MISSED + data["not_in_books"] + data["near_topic_not_in_books"]:
        result = pipeline.answer(question, look_further=True)
        print(f"{result['status']:<11}{len(result['sources']):>3} passages {question}")
        if result["status"] != "not_found":
            print(f"    {result['answer'][:300]}")


if __name__ == "__main__":
    main()
