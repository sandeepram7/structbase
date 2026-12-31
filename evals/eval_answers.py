"""Measure the answering step on evals/questions.json.

  python -m evals.eval_answers MODEL              all 45 book questions + 10 out-of-book, graphics card
  python -m evals.eval_answers MODEL --cpu 2      CPU only with 2 cores, every 8th question (timing)

Scored per answer:
  cites right          the answer cites [n] and passage n is the correct one (same rule as eval_retrieval)
  wrongly refused      said NOT FOUND although the answer was in the 5 passages
  refused out-of-book  said NOT FOUND for a question the books cannot answer (want 100%)
Every answer is saved to evals/answers/MODEL_DEVICE.jsonl so it can be read by hand."""

import argparse
import json
import statistics
from collections import Counter

from evals.eval_retrieval import is_correct
from pipeline import build_pipeline
from shared.config_loader import PROJECT_DIR

SAVED_SOURCE_FIELDS = ("id", "book", "clause", "printed_pages")


def summarise(model: str, device: str, results: list[dict]) -> dict:
    in_book = [r for r in results if not r.get("out_of_book")]
    out_of_book = [r for r in results if r.get("out_of_book")]
    times = [r["timing"]["total_s"] for r in results]
    # An off-topic question is refused before the LLM reads anything, so it has only a total time
    written = [r["timing"] for r in results if "answer_tokens" in r["timing"]]
    return {
        "model": model,
        "device": device,
        "n": len(in_book),
        "cites_right": f"{sum(r['cites_right'] for r in in_book)}/{len(in_book)}",
        "wrongly_refused": f"{sum(r['not_found'] and r['in_top5'] for r in in_book)}/{len(in_book)}",
        "refused_out_of_book": f"{sum(r['not_found'] for r in out_of_book)}/{len(out_of_book)}",
        "checker": dict(Counter(r["status"] for r in results)),
        "retried": sum(bool(r.get("first_attempt")) for r in results),
        "median_s": statistics.median(times),
        "max_s": max(times),
        "median_answer_tokens": statistics.median(timing["answer_tokens"] for timing in written),
        "median_read_s": statistics.median(timing["read_s"] for timing in written),
        "median_write_s": statistics.median(timing["write_s"] for timing in written),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("model")
    parser.add_argument("--cpu", type=int, metavar="CORES")
    args = parser.parse_args()

    data = json.loads((PROJECT_DIR / "evals/questions.json").read_text(encoding="utf-8"))
    book_questions = data["questions"]
    out_of_book_questions = data["not_in_books"] + data.get("near_topic_not_in_books", [])
    if args.cpu:  # a CPU is slow: a spread of questions is enough to time it
        book_questions, out_of_book_questions = book_questions[::8], out_of_book_questions[:1]

    pipeline = build_pipeline(args.cpu)
    pipeline.writer.model = args.model
    pipeline.answer("warm up")  # the first call loads the model; keep load time out of the numbers

    results = []
    for test in book_questions:
        result = pipeline.answer(test["q"])
        result["not_found"] = result["status"] == "not_found"
        result["cites_right"] = any(is_correct(result["sources"][n - 1], test) for n in result["cited"])
        result["in_top5"] = any(is_correct(source, test) for source in result["sources"])
        results.append(result)
        mark = "OK " if result["cites_right"] else "-- "
        print(f"{mark}{result['timing']['total_s']:5.1f}s  {test['q'][:70]}  [{result['status']}]", flush=True)
    for question in out_of_book_questions:
        result = pipeline.answer(question)
        result["not_found"] = result["status"] == "not_found"
        result["out_of_book"] = True
        results.append(result)
        mark = "OK " if result["not_found"] else "-- "
        print(f"{mark}{result['timing']['total_s']:5.1f}s  {question[:70]}  [{result['status']}]", flush=True)

    summary = summarise(args.model, f"cpu{args.cpu}" if args.cpu else "gpu", results)
    answers_dir = PROJECT_DIR / "evals/answers"
    answers_dir.mkdir(exist_ok=True)
    with open(answers_dir / f"{args.model.replace(':', '_')}_{summary['device']}.jsonl", "w", encoding="utf-8") as file:
        for result in results:
            result["sources"] = [
                {field: source[field] for field in SAVED_SOURCE_FIELDS} for source in result["sources"]
            ]
            file.write(json.dumps(result, ensure_ascii=False) + "\n")
        file.write(json.dumps({"summary": summary}) + "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
