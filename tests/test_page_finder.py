"""Reading a request for a list of pages, and building the list. No LLM and no index needed.

python -m tests.test_page_finder"""

from answering.page_finder import PageFinder, build_expression
from answering.page_request import ASKS_FOR_PLACES, PageRequestReader, parse_reply


class FakeStore:
    """Topic "a b" is on pages 5 and 9, and topic "c" on 9 and 12, where it is in the title."""

    def find_mentions(self, expression: str) -> list[tuple[dict, bool]]:
        pages = (5, 9) if "NEAR" in expression else (9, 12)
        return [({"id": f"{expression}{page}", "book": "part1", "pdf_pages": [page]}, page == 12) for page in pages]


class FakeSearch:
    store = FakeStore()

    def find_by_meaning(self, question: str) -> list[int]:
        return []


def list_pages(request: dict) -> list[int]:
    result = PageFinder(FakeSearch()).find(request)
    return [page["units"][0]["pdf_pages"][0] for page in result["pages"]]


for unreadable in ("NO", "{broken", '{"topics": []}'):
    assert parse_reply(unreadable) is None

request = parse_reply('{"topics": [{"name": "a b", "also": ["AB"]}, {"name": "c"}], "together": true}')
assert request["together"]
assert request["topics"][0]["names"] == ["a b", "AB"]
assert build_expression(["hollow section", "SHS"]) == 'NEAR("hollow" "section", 6) OR "SHS"'

reader = PageRequestReader(writer=None, store=FakeStore())  # without a writer, asking the LLM would fail
assert reader.read("What is the weight of a 72 x 72 section?", []) is None
assert reader.read("What does the book mention about curing?", []) is None
for question in (
    "which page talks about it",
    "list all mentions of it",
    "where is it mentioned",
    "every reference to it",
):
    assert ASKS_FOR_PLACES.search(question), question

assert list_pages(request) == [9]
assert list_pages({**request, "together": False}) == [12, 5, 9]  # a page with the topic in a heading comes first

aluminium = {"name": "aluminium", "names": ["aluminium", "alum", "Al"]}
assert reader.check_names(aluminium)["names"] == ["aluminium", "aluminum"]
print("PASS: page finder")
