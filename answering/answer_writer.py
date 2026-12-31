"""Asks the local LLM to write an answer from the passages.

The LLM sees only the passages, numbered [1] to [5], so every [n] in its answer points back to one of
them. Each passage knows its book, clause, page and place on the page."""

import re

from answering.passage_label import make_label
from answering.prompts import ANSWER_PROMPT
from shared.config_loader import load_config
from shared.ollama_client import OllamaClient

CONFIG = load_config()


class AnswerWriter:
    def __init__(self, client: OllamaClient, cpu_threads: int | None = None):
        """cpu_threads keeps the model off the graphics card, to see how a small server would perform."""
        self.client = client
        self.model = CONFIG["answer_model"]
        self.cpu_threads = cpu_threads

    def make_first_messages(self, question: str, passages: list[dict]) -> list[dict]:
        return [
            {"role": "system", "content": ANSWER_PROMPT},
            {"role": "user", "content": build_prompt(question, passages)},
        ]

    def write(self, messages: list[dict]) -> tuple[str, dict]:
        """The text the LLM wrote, and how long it took."""
        # Ollama silently drops the start of a prompt that is too long, and the start holds the rules
        if not self.fits(messages):
            tokens = estimate_tokens(messages)
            raise ValueError(f"prompt too long for the context window (about {tokens} tokens)")

        # The hidden reasoning of qwen3 is far too slow on a CPU
        think = False if self.model.startswith("qwen3") else None
        response = self.client.chat(self.model, messages, self._make_options(), think)

        # A model that always reasons puts its reasoning before </think>
        text = response["message"]["content"].split("</think>")[-1].strip()
        return text, summarise_timing(response)

    def fits(self, messages: list[dict]) -> bool:
        tokens = estimate_tokens(messages) * CONFIG["token_estimate_margin"]
        room = CONFIG["context_window_tokens"] - CONFIG["tokens_kept_for_answer"]
        return tokens <= room

    def _make_options(self) -> dict:
        options = {
            "temperature": 0,  # the likeliest word each time, so the same question gives the same answer
            "num_ctx": CONFIG["context_window_tokens"],
            "num_predict": CONFIG["tokens_kept_for_answer"],  # stops a model that keeps repeating itself
        }
        if self.cpu_threads:
            options["num_gpu"] = 0
            options["num_thread"] = self.cpu_threads
        return options


def build_prompt(question: str, passages: list[dict]) -> str:
    sources = []
    for number, passage in enumerate(passages, start=1):
        lines = [
            f"[{number}] {make_label(passage)}",
            f"{passage['section'] or ''} {passage['title']}",
            remove_table_padding(passage["text"]),
            f"(end of source [{number}])",  # in a long prompt, the model needs reminding which source it is in
        ]
        sources.append("\n".join(lines))

    return "Sources:\n\n" + "\n\n".join(sources) + f"\n\nQuestion: {question}"


def remove_table_padding(text: str) -> str:
    """Table columns are padded with long runs of spaces and dashes. The model would read every one of
    them, which costs seconds on a CPU.

    Only padding is removed. A passage is never cut short, because the row that is needed can be
    anywhere in a table."""
    text = re.sub(r"[ \t]{2,}", " ", text)
    return re.sub(r"-{4,}", "---", text)


def estimate_tokens(messages: list[dict]) -> int:
    """The LLM reads every digit as a token of its own, so a table of numbers costs far more than prose
    of the same length. Digits are therefore counted apart."""
    text = "".join(message["content"] for message in messages)
    digits = sum(character.isdigit() for character in text)
    others = len(text) - digits
    return round(digits * CONFIG["tokens_per_digit"] + others * CONFIG["tokens_per_other_char"])


def summarise_timing(response: dict) -> dict:
    def to_seconds(field: str) -> float:
        nanoseconds = response.get(field, 0)
        return round(nanoseconds / 1e9, 1)

    return {
        "read_s": to_seconds("prompt_eval_duration"),
        "write_s": to_seconds("eval_duration"),
        "load_s": to_seconds("load_duration"),
        "prompt_tokens": response.get("prompt_eval_count"),
        "answer_tokens": response.get("eval_count"),
    }
