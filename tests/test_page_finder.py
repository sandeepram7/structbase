"""Reading the LLM's reply and building the search, without the LLM or the index.

python tests/test_page_finder.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from page_finder import ASKS_FOR_PLACES, check_names, find_pages, read_reply, search_expression, understand_request  # noqa: E402

assert read_reply("NO") is None and read_reply("{broken") is None and read_reply('{"topics": []}') is None
request = read_reply('{"topics": [{"name": "a b", "also": ["AB"]}, {"name": "c"}], "together": true}')
assert request["together"] and request["topics"][0]["names"] == ["a b", "AB"]
assert search_expression(["hollow section", "SHS"]) == 'NEAR("hollow" "section", 6) OR "SHS"'
assert understand_request(None, "What is the weight of a 72 x 72 section?") is None  # never reaches the LLM
assert understand_request(None, "What does the book mention about curing?") is None
for asks in ("which page talks about it", "list all mentions of it", "where is it mentioned", "every reference to it"):
    assert ASKS_FOR_PLACES.search(asks), asks


class FakeIndex:
    """Topic "a b" is on pages 5 and 9, topic "c" on 9 and 12."""

    def find_mentions(self, expression: str) -> list[tuple[dict, bool]]:
        pages = (5, 9) if "NEAR" in expression else (9, 12)
        return [({"id": f"{expression}{page}", "book": "part1", "pdf_pages": [page]}, page == 12) for page in pages]

    def find_by_meaning(self, question: str) -> list[int]:
        return []


def found(request: dict) -> list[int]:
    return [page["units"][0]["pdf_pages"][0] for page in find_pages(FakeIndex(), request)["pages"]]


assert found(request) == [9]
assert found({**request, "together": False}) == [12, 5, 9]  # a heading match comes first
aluminium = {"name": "aluminium", "names": ["aluminium", "alum", "Al"]}
assert check_names(FakeIndex(), aluminium)["names"] == ["aluminium", "aluminum"]
print("PASS: page finder")
