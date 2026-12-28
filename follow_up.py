"""Turns a follow-up into a full question: "and for 4.0 mm?" -> "What is the weight per metre of a
72 x 72 x 4.0 mm square hollow steel section?"

Only the question is carried forward. The new answer is still written from the books alone and checked
against them, so a mistake in an earlier answer cannot spread into a later one. The page shows the full
question, so a wrong guess about what "it" means is seen, not hidden."""

import re

from answer_writer import AnswerWriter
from checker import CITATION, extract_numbers

REWRITE_PROMPT = """You rewrite an engineer's latest message as one complete question.
It must be understandable without the conversation.
Rules:
1. If the message depends on the conversation ("it", "that", "and for 4.0 mm?", "why?"), fill in only what is missing.
   Use the words of the earlier questions.
2. If the message changes one value, keep everything else from the earlier question and replace that value.
3. If the message is already complete, or starts a new topic, return it exactly as written.
4. Never answer the question. Never add facts or numbers that are not in the conversation.
Reply with the question only."""
# Worked examples, on topics outside the test set (evals/follow_ups.json)
EXAMPLES = [
    ("What is the density of teak wood?", "The density of teak is 640 kg/m³.", [
        ("and sal?", "What is the density of sal wood?"),
        ("why?", "Why is the density of teak wood 640 kg/m³?"),
        ("What is a dumpy level?", "What is a dumpy level?"),
    ]),
    ("What is the thickness of a 230 x 110 mm clay tile?", "The thickness of a 230 x 110 mm clay tile is 20 mm.", [
        ("how much would 5 of them cost?", "How much would 5 clay tiles of 230 x 110 mm cost?"),
    ]),
    ("Give me the pages about teak wood.", "9 pages mention teak wood.", [
        ("what about plywood?", "Give me the pages about plywood."),
        ("and pages on both?", "Give me the pages about both teak wood and plywood."),
    ]),
    ("What types of paint are used on steel bridges?", "Red oxide paint and aluminium paint are used.", [
        ("which one lasts longer?", "Which lasts longer on steel bridges, red oxide paint or aluminium paint?"),
        ("how many coats?", "How many coats of paint are used on steel bridges?"),
        ("does this apply to timber too?", "Are red oxide paint and aluminium paint used on timber too?"),
    ]),
]  # fmt: skip

POINTS_BACK = re.compile(r"\b(?:that|this|the same|the above) (clause|section|paragraph|passage|table)\b", re.IGNORECASE)


def name_what_is_meant(message: str, earlier: list[dict]) -> str:
    """ "What are the exceptions to that clause?" -> "... to clause 19.2.6.9 of Part 1 (Pressure, ...)?"
    The model gives such a message back unchanged, because it looks complete. The clause is on record, so
    plain code fills it in."""
    source = next((turn["source"] for turn in reversed(earlier) if turn.get("source")), None)
    points_back = POINTS_BACK.search(message)
    if not source or not points_back or (points_back.group(1).lower() == "table" and not source.startswith("Table")):
        return message
    return message[: points_back.start()] + source + message[points_back.end() :]


def write_request(message: str, earlier: list[dict]) -> str:
    turns = "\n".join(
        f"Question: {turn['question']}\nAnswer: {CITATION.sub('', turn['answer']).strip()[:400]}" for turn in earlier
    )
    return f"Conversation so far:\n{turns}\n\nLatest message: {message}\n\nComplete question:"


def build_messages(message: str, earlier: list[dict]) -> list[dict]:
    messages = [{"role": "system", "content": REWRITE_PROMPT}]
    for question, answer, follow_ups in EXAMPLES:
        turns = [{"question": question, "answer": answer}]
        for example, complete in follow_ups:
            messages.append({"role": "user", "content": write_request(example, turns)})
            messages.append({"role": "assistant", "content": complete})
            if question.startswith("Give me the pages"):  # the second message there needs the first
                turns = [*turns, {"question": complete, "answer": "12 pages mention it."}]
    return [*messages, {"role": "user", "content": write_request(message, earlier)}]


def complete_question(writer: AnswerWriter, message: str, earlier: list[dict], max_chars: int) -> str:
    """The message as a full question. Falls back to the message as typed when the rewrite is empty,
    too long, loses a number the engineer typed, or brings in one that nobody wrote."""
    if not earlier:
        return message
    named = name_what_is_meant(message, earlier)
    if named != message and len(named) <= max_chars:
        return named
    text, _ = writer.write(build_messages(message, earlier))
    rewritten = text.strip().strip('"').split("\n")[0].removeprefix("Complete question:").strip()
    typed = set(extract_numbers(message).values())
    known = typed.union(*(extract_numbers(f"{turn['question']} {turn['answer']}").values() for turn in earlier))
    used = set(extract_numbers(rewritten).values())
    is_unchanged = words_only(rewritten) == words_only(message)  # a new topic: keep it as the engineer wrote it
    if not rewritten or is_unchanged or len(rewritten) > max_chars or not typed <= used <= known:
        return message
    return rewritten


def words_only(text: str) -> str:
    return " ".join(re.findall(r"\w+(?:\.\w+)*", text.lower()))
