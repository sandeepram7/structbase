"""Writes a follow-up out as a full question: "and for 4.0 mm?" -> "What is the weight per metre of a
72 x 72 x 4.0 mm square hollow steel section?"

Search cannot see the conversation, so it needs the full question. Only the question is carried
forward: the new answer is written from the books alone, so a mistake in an earlier answer cannot
spread into a later one."""

import re

from answering.answer_writer import AnswerWriter
from answering.citations import CITATION
from answering.number_reader import extract_values
from answering.prompts import REWRITE_EXAMPLES, REWRITE_PROMPT
from shared.config_loader import load_config

CONFIG = load_config()
POINTS_BACK = re.compile(
    r"\b(?:that|this|the same|the above) (clause|section|paragraph|passage|table)\b", re.IGNORECASE
)
ANSWER_CHARS_READ = 400


def complete_question(writer: AnswerWriter, message: str, earlier: list[dict]) -> str:
    """The message as a full question, or as it was typed when it is complete already.

    earlier: the last questions, their answers, and the clause or table each answer came from."""
    if not earlier:
        return message

    with_source = fill_in_source(message, earlier)
    if with_source and len(with_source) <= CONFIG["question_max_chars"]:
        return with_source

    text, _ = writer.write(build_messages(message, earlier))
    rewritten = tidy_reply(text)
    if is_safe_rewrite(rewritten, message, earlier):
        return rewritten
    return message


def fill_in_source(message: str, earlier: list[dict]) -> str | None:
    """ "What are the exceptions to that clause?" -> "... to clause 3.9.7 of Part 1 (Overturning)?"

    Such a message looks complete, so the LLM would leave it alone. The source of the last answer is
    known, so code can fill it in."""
    points_back = POINTS_BACK.search(message)
    sources = [turn["source"] for turn in earlier if turn.get("source")]
    if not points_back or not sources:
        return None

    last_source = sources[-1]
    asks_for_table = points_back.group(1).lower() == "table"
    if asks_for_table and not last_source.startswith("Table"):
        return None
    return message[: points_back.start()] + last_source + message[points_back.end() :]


def is_safe_rewrite(rewritten: str, message: str, earlier: list[dict]) -> bool:
    """A rewrite may not lose a number the engineer typed, or bring in one that nobody wrote."""
    if not rewritten or len(rewritten) > CONFIG["question_max_chars"]:
        return False
    if plain_words(rewritten) == plain_words(message):  # a new topic: keep it as the engineer wrote it
        return False

    typed = extract_values(message)
    known = typed.copy()
    for turn in earlier:
        known |= extract_values(f"{turn['question']} {turn['answer']}")
    used = extract_values(rewritten)
    return typed <= used <= known


def build_messages(message: str, earlier: list[dict]) -> list[dict]:
    messages = [{"role": "system", "content": REWRITE_PROMPT}]
    for question, answer, follow_ups in REWRITE_EXAMPLES:
        turns = [{"question": question, "answer": answer}]
        for example, complete in follow_ups:
            messages.append({"role": "user", "content": write_request(example, turns)})
            messages.append({"role": "assistant", "content": complete})

            # Follow-ups about lists of pages build on each other: "and pages on both?"
            if question.startswith("Give me the pages"):
                turns = [*turns, {"question": complete, "answer": "12 pages mention it."}]

    messages.append({"role": "user", "content": write_request(message, earlier)})
    return messages


def write_request(message: str, earlier: list[dict]) -> str:
    turns = []
    for turn in earlier:
        answer = CITATION.sub("", turn["answer"]).strip()[:ANSWER_CHARS_READ]
        turns.append(f"Question: {turn['question']}\nAnswer: {answer}")
    conversation = "\n".join(turns)
    return f"Conversation so far:\n{conversation}\n\nLatest message: {message}\n\nComplete question:"


def tidy_reply(text: str) -> str:
    first_line = text.strip().strip('"').split("\n")[0]
    return first_line.removeprefix("Complete question:").strip()


def plain_words(text: str) -> str:
    return " ".join(re.findall(r"\w+(?:\.\w+)*", text.lower()))
