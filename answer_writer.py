"""Builds the prompt from the 5 passages and asks the local LLM to write the answer.

The LLM sees only the passages, numbered [1] to [5]. Every [n] in its answer points back to one
passage, and each passage knows its book, clause, pages and highlight boxes, so the web page can
open the right page."""

import re

from config_loader import load_config
from ollama_client import OllamaClient

CONFIG = load_config()
BOOK_NAMES = {"part1": "Part 1", "part2": "Part 2", "part3": "Part 3"}
NOT_FOUND_REPLY = "NOT FOUND"
SYSTEM_PROMPT = f"""You answer questions from railway civil engineers using ONLY the numbered sources given, which come from Indian Railways civil engineering books.
Rules:
1. Use only what the sources say. Never add outside knowledge, even if you know it.
2. After each sentence, cite the number of the source it came from in square brackets, like [2]. Put only that number inside the brackets.
3. Copy numbers, units, clause and table numbers exactly as the source writes them.
4. If the sources do not answer the question, reply with exactly: {NOT_FOUND_REPLY}
5. Answer first in one or two sentences, then any detail the engineer needs."""


APPENDIX_AT_START = re.compile(r"\s*(Appendix \d+\.\d+)\b")


def own_clause(passage: dict) -> str:
    """An untitled table takes the last clause the parser saw, so the table on page 1233 was labelled
    Appendix 19.6 although its own caption says Appendix 19.13. When the passage starts with its own
    appendix number, that number wins (13 passages). Parts of a split appendix ("/2") keep their label."""
    clause = passage["clause"]
    own = APPENDIX_AT_START.match(passage.get("text") or "")
    if own and clause.startswith("Appendix") and clause.split("/")[0] != own.group(1):
        return own.group(1)
    return clause


def make_passage_label(passage: dict) -> str:
    """Where a passage sits in the books: "Part 1, clause 1.4.5.1, page 26"."""
    if passage["clause"]:
        where = f"clause {own_clause(passage)}"
    elif passage.get("table_no"):
        where = f"Table {passage['table_no']}"
    else:
        where = passage["type"]
    pages = ", ".join(str(page) for page in passage["printed_pages"] if page) or "?"
    return f"{BOOK_NAMES[passage['book']]}, {where}, page {pages}"


def remove_table_padding(text: str) -> str:
    """Docling pads table columns with runs of spaces and dashes. On a CPU the model reads about 50
    tokens a second, so padding costs real seconds: removing it cuts prompts by about 27%. Checked
    over all 11,396 units: no number changes and the words stay in the same order.

    Passages are never cut short: a cut table can hide the very row that search matched (a 2,500
    character cap hid text in 120 tables)."""
    without_space_runs = re.sub(r"[ \t]{2,}", " ", text)
    return re.sub(r"-{4,}", "---", without_space_runs)


def build_prompt(question: str, passages: list[dict]) -> str:
    blocks = []
    for number, passage in enumerate(passages, start=1):
        # The closing line helps in long prompts: without it the model once cited [7] with 5 sources
        blocks.append(
            f"[{number}] {make_passage_label(passage)}\n"
            f"{passage['section'] or ''} {passage['title']}\n"
            f"{remove_table_padding(passage['text'])}\n"
            f"(end of source [{number}])"
        )
    return "Sources:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"


STATES_SOMETHING = re.compile(
    r"^(?:please )?(?:confirm|verify|check|is|are|was|were|does|do|did|can|could|should|must|has|have)\b"
    r"|\b(?:right|correct|true|isn't it)\W*$",
    re.IGNORECASE,
)
ORDER_TO_CONFIRM = re.compile(r"^(?:please )?(?:confirm|verify|check)(?: that| whether| if)? ", re.IGNORECASE)


def ask_what_is_right(question: str) -> str | None:
    """ "Confirm that IS 456 specifies the GW groups." -> "IS 456 specifies the GW groups, right? If not, ..."
    The model refuses a wrong statement with NOT FOUND, even when a source shows the right fact. Asked
    like this it corrects it. None when the question states nothing, like "What is ...?"."""
    question = question.strip()
    if not STATES_SOMETHING.search(question):
        return None
    statement = ORDER_TO_CONFIRM.sub("", question).rstrip(" .?")
    return f"{statement[:1].upper()}{statement[1:]}, right? If not, say what the sources say instead."


def build_retry_feedback(flags: list[dict]) -> str:
    """Tells the LLM exactly what the checker could not verify."""
    bad_numbers = ", ".join(flag["number"] for flag in flags if "number" in flag)
    if bad_numbers:
        problem = f"These numbers do not appear in the sources: {bad_numbers}. "
    else:
        problem = "Your answer did not cite a source by its number. "
    return problem + "Answer again using only numbers written in the sources, and cite each sentence like [2]."


def estimate_prompt_tokens(messages: list[dict]) -> int:
    """Qwen reads every digit as its own token, so a number table costs far more tokens per character
    than prose (1.7 to 4.9 chars per token measured). Counting digits apart from other characters
    fits the 55 saved prompts with a median error of 3% and a worst of 15%."""
    text = "".join(message["content"] for message in messages)
    digits = sum(character.isdigit() for character in text)
    return round(digits * CONFIG["tokens_per_digit"] + (len(text) - digits) * CONFIG["tokens_per_other_char"])


def summarise_timing(response: dict) -> dict:
    """Ollama reports durations in nanoseconds; reading the prompt dominates on a CPU."""
    return {
        "read_s": round(response.get("prompt_eval_duration", 0) / 1e9, 1),
        "write_s": round(response.get("eval_duration", 0) / 1e9, 1),
        "load_s": round(response.get("load_duration", 0) / 1e9, 1),
        "prompt_tokens": response.get("prompt_eval_count"),
        "answer_tokens": response.get("eval_count"),
    }


class AnswerWriter:
    def __init__(self, model: str | None = None, cpu_threads: int | None = None):
        """cpu_threads keeps the model off the graphics card and limits it to that many cores,
        which is how the laptop stands in for a small cloud server."""
        self.model = model or CONFIG["answer_model"]
        self.cpu_threads = cpu_threads
        self.client = OllamaClient(CONFIG["ollama_url"], CONFIG["llm_timeout_seconds"])

    def first_messages(self, question: str, passages: list[dict]) -> list[dict]:
        return [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_prompt(question, passages)},
        ]

    def retry_messages(self, messages: list[dict], first_answer: str, flags: list[dict]) -> list[dict]:
        """The same messages up front, so Ollama reuses the passages it has already read and only
        the writing costs time."""
        return messages + [
            {"role": "assistant", "content": first_answer},
            {"role": "user", "content": build_retry_feedback(flags)},
        ]

    def write(self, messages: list[dict]) -> tuple[str, dict]:
        """The answer text and its timing."""
        # Ollama silently drops the start of a prompt that does not fit, and the start holds the
        # rules, so a prompt that might not fit is refused instead of sent
        if not self.fits(messages):
            raise ValueError(
                f"prompt too long for the context window (about {estimate_prompt_tokens(messages)} tokens)"
            )
        options = {
            "temperature": 0,
            "num_ctx": CONFIG["context_window_tokens"],
            "num_predict": CONFIG["tokens_kept_for_answer"],  # a model that repeats itself must not run on
        }
        if self.cpu_threads:
            options |= {"num_gpu": 0, "num_thread": self.cpu_threads}
        # qwen3's thinking mode writes hundreds of hidden tokens first: far too slow on a CPU
        think = False if self.model.startswith("qwen3") else None
        response = self.client.chat(self.model, messages, options, think)
        # a thinking-only model puts its reasoning before </think>; the answer is what follows
        text = response["message"]["content"].split("</think>")[-1].strip()
        return text, summarise_timing(response)

    @staticmethod
    def fits(messages: list[dict]) -> bool:
        tokens = estimate_prompt_tokens(messages) * CONFIG["token_estimate_margin"]
        return tokens <= CONFIG["context_window_tokens"] - CONFIG["tokens_kept_for_answer"]
