"""Lists every page that mentions a topic, or two topics together: "pages that talk about both hollow
steel sections and stainless steel".

The normal way of answering reads only the 5 best passages, so it can never give a complete list. Here
the LLM does the understanding (which topics, their other names, together or not) and plain code does the
finding, over every piece of the books. The names searched for are shown and can be changed, and passages
that seem to be about the topic in other words are offered separately."""

import json
import re

from answer_writer import AnswerWriter
from search import SearchIndex

# Only questions with one of these are looked at, so ordinary questions cost no extra time. The LLM then decides.
# It misses many wordings on purpose: catching more made ordinary questions into lists (evals/routing.json).
# "Find all pages" under every answer covers the ones it misses.
ASKS_FOR_PLACES = re.compile(
    r"\b(pages?|clauses|passages|chapters|which (clause|passage|chapter|section)|mentions|references? to|occurrences)\b"
    # "Where is X mentioned?", "Is that the only place it is discussed?", but not "What do the books mention about X?"
    r"|^(?=.*\b(where|anywhere|everywhere|elsewhere|places?)\b)"
    r".*\b(mention(s|ed)?|talk(s|ed)? about|discuss(es|ed)?|occurs?|appears?|comes? up)\b",
    re.IGNORECASE | re.DOTALL,
)
NEAR_WORDS = 6  # "hollow steel section" also matches "hollow sections of steel"
OTHER_WORDS_LISTED = 5
# The books mix British and American spelling: "aluminum" is far more common in them than "aluminium"
SPELLINGS = [
    ("aluminium", "aluminum"), ("fibre", "fiber"), ("mould", "mold"), ("grey", "gray"), ("colour", "color"),
    ("sulphate", "sulfate"), ("sulphur", "sulfur"), ("storey", "story"), ("plough", "plow"), ("gauge", "gage"),
]  # fmt: skip
NEAR_PAGES = 3  # when no page has both topics, pages this close to each other are offered

PROMPT = """You help search civil engineering books. Decide if the engineer asks for a LIST of the pages or clauses that mention one or more topics. Asking where, or where else, the books mention a topic is asking for that list.
If yes, reply with JSON only:
{"topics": [{"name": "...", "also": ["..."]}], "together": true}
- name: the topic in the engineer's words, without words like pages or about.
- also: up to 4 other names for exactly the same thing: a shorter form, an abbreviation, another spelling, or the same name without the material ("hollow steel section" is also "hollow section"). Never a broader, narrower or related thing. Use [] if there is none.
- together: true only if every topic must be on the same page ("both", "together").
If the engineer asks anything else, reply with exactly: NO"""  # noqa: E501
EXAMPLES = [
    (
        "Which pages mention reinforced concrete?",
        '{"topics": [{"name": "reinforced concrete", "also": ["reinforced cement concrete", "RCC"]}],'
        ' "together": false}',
    ),
    (
        "Give me the pages about both teak wood and plywood.",
        '{"topics": [{"name": "teak wood", "also": ["teak"]}, {"name": "plywood", "also": []}], "together": true}',
    ),
    (
        "Where is the word bitumen mentioned?",
        '{"topics": [{"name": "bitumen", "also": []}], "together": false}',
    ),
    (
        "Is plywood discussed anywhere else?",
        '{"topics": [{"name": "plywood", "also": []}], "together": false}',
    ),
    ("How many pages can a site diary have?", "NO"),
    ("Where is bitumen applied on a flat roof?", "NO"),
    ("Where does efflorescence appear on brick walls?", "NO"),
    ("What do clauses 5.2 and 5.3 say about curing?", "NO"),
]


TOPIC_PROMPT = """Name the thing the engineer's question is about, as the index of a book would: 1 to 4 words, no sizes, numbers or actions. Use the engineer's own words, and keep those that say which kind it is. Reply with the name only."""  # noqa: E501
TOPIC_EXAMPLES = [
    ("What is the density of seasoned teak wood in kg per cubic metre?", "teak wood"),
    ("How thick must a 230 x 110 mm clay tile be?", "clay tile"),
    ("Which paint lasts longer on a steel bridge?", "paint"),
    ("What is the depth of a 200 x 75 mm rolled steel channel?", "rolled steel channel"),
    ("What are the steps for laying a marble floor?", "marble floor"),
]


def make_messages(prompt: str, examples: list[tuple[str, str]], question: str) -> list[dict]:
    messages = [{"role": "system", "content": prompt}]
    for example, reply in examples:
        messages += [{"role": "user", "content": example}, {"role": "assistant", "content": reply}]
    return [*messages, {"role": "user", "content": question}]


def name_topic(writer: AnswerWriter, question: str) -> str:
    """What a question is about, for "Find all pages": "hollow steel section"."""
    text, _ = writer.write(make_messages(TOPIC_PROMPT, TOPIC_EXAMPLES, question))
    return text.strip().strip('."').split("\n")[0][:80]


def understand_request(writer: AnswerWriter, question: str) -> dict | None:
    """{"topics": [...], "together": bool} when a list of places is asked for, else None."""
    if not ASKS_FOR_PLACES.search(question):
        return None
    text, _ = writer.write(make_messages(PROMPT, EXAMPLES, question))
    return read_reply(text)


def read_reply(text: str) -> dict | None:
    try:
        reply = json.loads(text[text.index("{") : text.rindex("}") + 1])
        topics = [
            {"name": str(topic["name"]), "names": list(dict.fromkeys([topic["name"], *topic.get("also", [])]))[:5]}
            for topic in reply["topics"][:4]
        ]
    except (ValueError, KeyError, TypeError):
        return None  # not a list request, or not readable: the question is answered the normal way
    topics = [topic for topic in topics if any(re.search(r"\w", str(name)) for name in topic["names"])]
    return {"topics": topics, "together": bool(reply.get("together")) and len(topics) > 1} if topics else None


def check_names(index: SearchIndex, topic: dict) -> dict:
    """Keeps the LLM's other names only when they are safe to search for, and adds the other spelling."""
    name = topic["name"]
    names = [name]
    for other in topic["names"][1:]:
        if len(other) <= 2 or (" " not in name and name.lower().startswith(other.lower())):
            continue  # "Al" and "alum" are not aluminium
        if other.isupper() and not index.find_mentions(
            f"({search_expression([name])}) AND {search_expression([other])}"
        ):
            continue  # the books never use these letters next to the name: there "HSS" is high speed steel
        names.append(other)
    for one, two in SPELLINGS:
        for spelled in list(names):
            for old, new in ((one, two), (two, one)):
                if re.search(rf"\b{old}", spelled, re.IGNORECASE):
                    names.append(re.sub(rf"\b{old}", new, spelled, flags=re.IGNORECASE))
    return {"name": name, "names": list(dict.fromkeys(names))}


def search_expression(names: list[str]) -> str:
    """["hollow section", "SHS"] -> 'NEAR("hollow" "section", 6) OR "SHS"'. Word endings are ignored by the index."""
    parts = []
    for name in names:
        words = [f'"{word}"' for word in re.findall(r"\w+", str(name))]
        if words:
            parts.append(words[0] if len(words) == 1 else f"NEAR({' '.join(words)}, {NEAR_WORDS})")
    return " OR ".join(parts)


def find_pages(index: SearchIndex, request: dict) -> dict:
    """Every page for the request, those with a topic in a heading first, then in book order."""
    pages_by_topic = []
    for topic in request["topics"]:
        pages = {}
        for unit, in_title in index.find_mentions(search_expression(topic["names"])):
            pages.setdefault((unit["book"], unit["pdf_pages"][0]), []).append((unit, in_title))
        pages_by_topic.append(pages)

    if request["together"]:
        wanted = set.intersection(*(set(pages) for pages in pages_by_topic))
    else:
        wanted = set.union(*(set(pages) for pages in pages_by_topic))

    found = []
    for page in wanted:
        hits = [hit for pages in pages_by_topic for hit in pages.get(page, [])]
        units = list({unit["id"]: unit for unit, _ in hits}.values())
        found.append({"units": units, "in_title": any(in_title for _, in_title in hits)})
    found.sort(key=lambda page: (not page["in_title"], page["units"][0]["book"], page["units"][0]["pdf_pages"][0]))
    return {
        **request,
        "counts": [len(pages) for pages in pages_by_topic],
        "pages": found,
        "other_words": find_other_words(index, request, pages_by_topic),
        "near": find_near_pages(pages_by_topic) if request["together"] and not found else [],
    }


def find_other_words(index: SearchIndex, request: dict, pages_by_topic: list[dict]) -> list[dict]:
    """Passages closest in meaning to the topic whose pages the word search did not find."""
    if len(request["topics"]) > 1:
        return []
    ranked = [index.get_unit(rowid) for rowid in index.find_by_meaning(request["topics"][0]["name"])]
    missed = [unit for unit in ranked if (unit["book"], unit["pdf_pages"][0]) not in pages_by_topic[0]]
    return [{"units": [unit], "in_title": False} for unit in missed[:OTHER_WORDS_LISTED]]


def find_near_pages(pages_by_topic: list[dict]) -> list[dict]:
    """Pages of the first two topics that lie close together, closest first."""
    first, second = pages_by_topic[:2]
    pairs = [
        (abs(page - other), book, page, other)
        for book, page in first
        for other_book, other in second
        if book == other_book and abs(page - other) <= NEAR_PAGES
    ]
    return [
        {"units": [first[book, page][0][0], second[book, other][0][0]], "in_title": False}
        for _, book, page, other in sorted(pairs)[:5]
    ]


def describe(result: dict) -> str:
    """One sentence for the audit record and for understanding the next follow-up."""
    names = (" and " if result["together"] else " or ").join(topic["name"] for topic in result["topics"])
    topics = f"both {names}" if result["together"] else names
    count = len(result["pages"])
    if count == 1:
        return f"1 page mentions {topics}."
    return f"{count or 'No'} pages mention {topics}."
