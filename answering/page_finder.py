"""Lists every page that mentions a topic, or two topics together.

An ordinary answer is written from the 5 best passages, so it can never give a complete list. This
goes through every passage of the books instead, with plain code and no LLM."""

import re

from answering.search import HybridSearch

WORDS_APART = 6  # "hollow steel section" also matches "hollow sections of steel"
PAGES_APART = 3  # when no page has both topics, pages this close to each other are offered
NEAR_PAGES_LISTED = 5
OTHER_WORDS_LISTED = 5


class PageFinder:
    def __init__(self, search: HybridSearch):
        self.search = search
        self.store = search.store

    def find(self, request: dict) -> dict:
        """The pages for a request, those with a topic in a heading first, then in book order."""
        topics = request["topics"]
        mentions_by_topic = [self._find_mentions(topic["names"]) for topic in topics]

        page_sets = [set(mentions) for mentions in mentions_by_topic]
        wanted = set.intersection(*page_sets) if request["together"] else set.union(*page_sets)
        pages = [make_page(page, mentions_by_topic) for page in wanted]
        pages.sort(key=lambda page: (not page["in_title"], get_page(page["units"][0])))

        other_words = []
        if len(topics) == 1:
            other_words = self._find_other_words(topics[0]["name"], page_sets[0])
        near = []
        if request["together"] and len(topics) > 1 and not pages:
            near = find_near_pages(*mentions_by_topic[:2])

        return {
            **request,
            "counts": [len(mentions) for mentions in mentions_by_topic],
            "pages": pages,
            "other_words": other_words,
            "near": near,
        }

    def _find_mentions(self, names: list[str]) -> dict:
        """Page -> its passages that have one of the names, and whether the name is in the title."""
        mentions = {}
        for passage, in_title in self.store.find_mentions(build_expression(names)):
            mentions.setdefault(get_page(passage), []).append((passage, in_title))
        return mentions

    def _find_other_words(self, name: str, listed_pages: set) -> list[dict]:
        """Passages close in meaning to the topic, on pages that do not have its name."""
        closest = [self.store.get_by_row(row) for row in self.search.find_by_meaning(name)]
        missed = [passage for passage in closest if get_page(passage) not in listed_pages]
        return [{"units": [passage], "in_title": False} for passage in missed[:OTHER_WORDS_LISTED]]


def get_page(passage: dict) -> tuple[str, int]:
    return passage["book"], passage["pdf_pages"][0]


def make_page(page: tuple[str, int], mentions_by_topic: list[dict]) -> dict:
    """One page of the list. A passage that has both topics is listed once."""
    passages, in_title = {}, False
    for mentions in mentions_by_topic:
        for passage, is_title_match in mentions.get(page, []):
            passages[passage["id"]] = passage
            in_title = in_title or is_title_match
    return {"units": list(passages.values()), "in_title": in_title}


def find_near_pages(first: dict, second: dict) -> list[dict]:
    """Pages of two topics that lie close together, closest first."""
    pairs = []
    for book, page in first:
        for other_book, other_page in second:
            distance = abs(page - other_page)
            if book == other_book and distance <= PAGES_APART:
                pairs.append((distance, book, page, other_page))

    near = []
    for _, book, page, other_page in sorted(pairs)[:NEAR_PAGES_LISTED]:
        first_passage, _ = first[book, page][0]
        second_passage, _ = second[book, other_page][0]
        near.append({"units": [first_passage, second_passage], "in_title": False})
    return near


def build_expression(names: list[str]) -> str:
    """["hollow section", "SHS"] -> 'NEAR("hollow" "section", 6) OR "SHS"', in SQLite's search syntax."""
    parts = []
    for name in names:
        words = [f'"{word}"' for word in re.findall(r"\w+", str(name))]
        if len(words) == 1:
            parts.append(words[0])
        elif words:
            parts.append(f"NEAR({' '.join(words)}, {WORDS_APART})")
    return " OR ".join(parts)


def describe(result: dict) -> str:
    """The list in one sentence, for the audit record and for understanding the next follow-up."""
    names = [topic["name"] for topic in result["topics"]]
    topics = "both " + " and ".join(names) if result["together"] else " or ".join(names)

    count = len(result["pages"])
    if count == 0:
        return f"No pages mention {topics}."
    if count == 1:
        return f"1 page mentions {topics}."
    return f"{count} pages mention {topics}."
