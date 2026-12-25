"""Answers a question from the books: search -> write -> check, with one retry if the check fails.

  python pipeline.py "your question"            (graphics card, if Ollama has one)
  python pipeline.py "your question" --cpu 2    (CPU only, 2 cores: what a small cloud server gives)

This file only puts the workers in order. Each step lives in its own file:
search.py finds the passages, answer_writer.py asks the LLM, checker.py checks the numbers."""

import argparse
import time

from answer_writer import AnswerWriter, make_passage_label
from checker import check_answer
from config_loader import load_config
from search import SearchIndex

CONFIG = load_config()


class AnswerPipeline:
    def __init__(self, index: SearchIndex | None = None, writer: AnswerWriter | None = None):
        self.index = index or SearchIndex()
        self.writer = writer or AnswerWriter()

    def find_passages(self, question: str, look_further: bool = False) -> list[dict]:
        """The 5 best passages, or, when those did not answer, the ones ranked after them."""
        best = self.index.search(question)
        if not look_further:
            return best
        already_read = {passage["id"] for passage in best}
        wanted = CONFIG["look_further_passages"]
        ranked = self.index.search(question, top_k=len(best) + wanted)
        passages = [passage for passage in ranked if passage["id"] not in already_read][:wanted]
        while len(passages) > 1 and not self.writer.fits(self.writer.first_messages(question, passages)):
            passages.pop()  # the lowest ranked goes first
        return passages

    def answer(self, question: str, look_further: bool = False) -> dict:
        passages = self.find_passages(question, look_further)
        started = time.time()

        messages = self.writer.first_messages(question, passages)
        answer_text, timing = self.writer.write(messages)
        check = check_answer(question, answer_text, passages)

        first_attempt = None
        if check["status"] == "unverified":  # one retry, telling the LLM exactly what failed
            first_attempt = {"answer": answer_text, "flags": check["flags"]}
            retry = self.writer.retry_messages(messages, answer_text, check["flags"])
            answer_text, first_attempt["retry_timing"] = self.writer.write(retry)
            check = check_answer(question, answer_text, passages)

        return {
            "question": question,
            "raw_answer": answer_text,
            "answer": check["answer"],
            "status": check["status"],
            "flags": check["flags"],
            "moves": check["moves"],
            "numbers": check["numbers"],
            "looked_further": look_further,
            "not_found": check["status"] == "not_found",
            "cited": check["cited"],
            "sources": passages,
            "model": self.writer.model,
            "first_attempt": first_attempt,
            "timing": {"total_s": round(time.time() - started, 1), **timing},
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Answer a question from the books.")
    parser.add_argument("question")
    parser.add_argument("--cpu", type=int, metavar="CORES", help="run on the CPU with this many cores")
    args = parser.parse_args()

    result = AnswerPipeline(writer=AnswerWriter(cpu_threads=args.cpu)).answer(args.question)
    print(result["answer"], "\n")
    for number in result["cited"]:
        print(f"[{number}] {make_passage_label(result['sources'][number - 1])}")
    print(result["status"], result["timing"])
