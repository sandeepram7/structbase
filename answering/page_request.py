"""Understands requests for a list of pages: "Which pages mention both hollow steel and stainless steel?"

The LLM only reads the request: which topics, their other names, together or not. Finding the pages
is done by code, in page_finder.py."""

import json
import re

from answering.answer_writer import AnswerWriter
from answering.book_store import BookStore
from answering.page_finder import build_expression
from answering.prompts import (
    PAGE_REQUEST_EXAMPLES,
    PAGE_REQUEST_PROMPT,
    TOPIC_EXAMPLES,
    TOPIC_PROMPT,
    make_messages,
)

# Only a question that matches is shown to the LLM, so ordinary questions cost no extra time. It misses
# some wordings on purpose: a wider one would turn ordinary questions into lists. "Find all pages" under
# every answer covers the ones it misses.
ASKS_FOR_PLACES = re.compile(
    r"\b(pages?|clauses|passages|chapters|which (clause|passage|chapter|section)|mentions|references? to|occurrences)\b"
    # "Where is X mentioned?" but not "What do the books mention about X?"
    r"|^(?=.*\b(where|anywhere|everywhere|elsewhere|places?)\b)"
    r".*\b(mention(s|ed)?|talk(s|ed)? about|discuss(es|ed)?|occurs?|appears?|comes? up)\b",
    re.IGNORECASE | re.DOTALL,
)
# The books mix British and American spelling
SPELLINGS = [
    ("aluminium", "aluminum"), ("fibre", "fiber"), ("mould", "mold"), ("grey", "gray"), ("colour", "color"),
    ("sulphate", "sulfate"), ("sulphur", "sulfur"), ("storey", "story"), ("plough", "plow"), ("gauge", "gage"),
]  # fmt: skip
MOST_TOPICS = 4
MOST_NAMES = 5
LONGEST_TOPIC_NAME = 80


class PageRequestReader:
    def __init__(self, writer: AnswerWriter, store: BookStore):
        self.writer = writer
        self.store = store

    def read(self, question: str, known_topics: list[dict]) -> dict | None:
        """{"topics": [...], "together": bool}, or None when no list of pages is asked for.

        known_topics: topics from earlier in the conversation. They keep the names they had there."""
        if not ASKS_FOR_PLACES.search(question):
            return None

        text, _ = self.writer.write(make_messages(PAGE_REQUEST_PROMPT, PAGE_REQUEST_EXAMPLES, question))
        request = parse_reply(text)
        if request is None:
            return None

        known = {topic["name"].lower(): topic for topic in known_topics}
        topics = []
        for topic in request["topics"]:
            topics.append(known.get(topic["name"].lower()) or self.check_names(topic))
        return {"topics": topics, "together": request["together"]}

    def name_topic(self, question: str) -> str:
        """What a question is about, for "Find all pages": "hollow steel section"."""
        text, _ = self.writer.write(make_messages(TOPIC_PROMPT, TOPIC_EXAMPLES, question))
        first_line = text.strip().strip('."').split("\n")[0]
        return first_line[:LONGEST_TOPIC_NAME]

    def check_names(self, topic: dict) -> dict:
        """The topic with only the names that are safe to search for, in both spellings."""
        name = topic["name"]
        other_names = [other for other in topic["names"][1:] if self._is_safe_name(other, name)]

        names = [name, *other_names]
        for spelling in SPELLINGS:
            names += respell(names, spelling)
        return {"name": name, "names": list(dict.fromkeys(names))}

    def _is_safe_name(self, other: str, name: str) -> bool:
        if len(other) <= 2:
            return False

        # "alum" is not aluminium
        is_one_word = " " not in name
        if is_one_word and name.lower().startswith(other.lower()):
            return False

        # An abbreviation counts only if the books use it beside the name: their "HSS" is high speed steel
        if other.isupper():
            both = f"({build_expression([name])}) AND {build_expression([other])}"
            return bool(self.store.find_mentions(both))
        return True


def parse_reply(text: str) -> dict | None:
    """The LLM's JSON as a request. None when it said NO or wrote something that cannot be read: then
    the question is answered the normal way."""
    try:
        reply = json.loads(text[text.index("{") : text.rindex("}") + 1])
        topics = [make_topic(topic) for topic in reply["topics"][:MOST_TOPICS]]
    except (ValueError, KeyError, TypeError):
        return None

    topics = [topic for topic in topics if has_a_word(topic["names"])]
    if not topics:
        return None
    together = bool(reply.get("together")) and len(topics) > 1
    return {"topics": topics, "together": together}


def make_topic(topic: dict) -> dict:
    names = dict.fromkeys([topic["name"], *topic.get("also", [])])
    return {"name": str(topic["name"]), "names": list(names)[:MOST_NAMES]}


def has_a_word(names: list) -> bool:
    return any(re.search(r"\w", str(name)) for name in names)


def respell(names: list[str], spelling: tuple[str, str]) -> list[str]:
    """The names in the other spelling: "aluminium window" -> "aluminum window"."""
    british, american = spelling
    respelled = []
    for name in names:
        for old, new in ((british, american), (american, british)):
            if re.search(rf"\b{old}", name, re.IGNORECASE):
                respelled.append(re.sub(rf"\b{old}", new, name, flags=re.IGNORECASE))
    return respelled
