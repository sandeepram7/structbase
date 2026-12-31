"""What the LLM is told when its first answer is not good enough.

a number or citation failed the check     it is told exactly what failed
NOT FOUND, although something was stated  it is asked what is right instead"""

import re

# "Confirm that ...", "Is it ...", or "..., right?"
STATES_SOMETHING = re.compile(
    r"^(?:please )?(?:confirm|verify|check|is|are|was|were|does|do|did|can|could|should|must|has|have)\b"
    r"|\b(?:right|correct|true|isn't it)\W*$",
    re.IGNORECASE,
)
ORDER_TO_CONFIRM = re.compile(r"^(?:please )?(?:confirm|verify|check)(?: that| whether| if)? ", re.IGNORECASE)


def make_correction_messages(messages: list[dict], first_answer: str, flags: list[dict]) -> list[dict]:
    """The first messages stay in front, so Ollama does not have to read the passages again."""
    return [
        *messages,
        {"role": "assistant", "content": first_answer},
        {"role": "user", "content": explain_what_failed(flags)},
    ]


def explain_what_failed(flags: list[dict]) -> str:
    bad_numbers = [flag["number"] for flag in flags if "number" in flag]
    if bad_numbers:
        problem = f"These numbers do not appear in the sources: {', '.join(bad_numbers)}."
    else:
        problem = "Your answer did not cite a source by its number."
    return f"{problem} Answer again using only numbers written in the sources, and cite each sentence like [2]."


def ask_what_is_right(question: str) -> str | None:
    """ "Confirm that IS 456 specifies the groups." -> "IS 456 specifies the groups, right? If not, ..."

    The model answers NOT FOUND to a wrong statement, even when a source shows the right fact. Asked
    like this, it corrects the statement. None when the question states nothing: "What is curing?"."""
    question = question.strip()
    if not STATES_SOMETHING.search(question):
        return None

    statement = ORDER_TO_CONFIRM.sub("", question).rstrip(" .?")
    statement = statement[:1].upper() + statement[1:]
    return f"{statement}, right? If not, say what the sources say instead."
