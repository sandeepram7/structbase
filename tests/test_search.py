"""Search finds passages that were confirmed by eye on the real pages. Needs the index and Ollama.

python -m tests.test_search"""

from answering.book_store import find_clause_numbers
from pipeline import build_pipeline

# A question, and the clause or table that must be among the best passages
KNOWN_ANSWERS = [
    ("How is corrected TPI calculated for an air-conditioned building?", "1.4.5.1"),
    ("What is the factor of safety against sliding of a retaining wall foundation?", "3.9.6"),
    ("Table 1.10", "1.10"),
    ("maximum U value for a roof in hot dry zone", "1.10"),
]
# The words typed under Tables, and the number, clause or id of the table that must come first
KNOWN_TABLES = [
    ("Table 3.7", "3.7"),
    ("1.4.4", "1.4.4"),
    ("Table 5.14B", "part1-t01645"),
    ("clause 13.4.2.5", "13.4.2.5"),
    ("square hollow", "part1-t06533"),
    ("bearing capacity", "3.7"),
]


def main() -> None:
    assert find_clause_numbers("Explain clause 3.9.7") == ["3.9.7"]
    assert find_clause_numbers("what does 3.9.7 say") == ["3.9.7"]
    assert find_clause_numbers("weight of a 72 x 72 x 4.8 mm section") == []  # a size

    search = build_pipeline().search
    assert search.store.find_missing_clauses("What does Clause 99.9.9 in Part 2 say?") == ["99.9.9"]
    assert search.store.find_missing_clauses("Explain clause 3.9.7, section 18.4 and Table 99.9") == []

    for words, wanted in KNOWN_TABLES:
        first = search.store.find_tables(words)[0]
        assert wanted in (first.get("table_no"), first["clause"], first["id"]), (words, first["title"])

    for question, wanted in KNOWN_ANSWERS:
        found = [(passage["clause"], passage.get("table_no")) for passage in search.search(question)]
        assert any(wanted in numbers for numbers in found), (question, found)

    assert search.is_off_topic("Who won the cricket match?")
    assert not search.is_off_topic("What does Snowcem cost?")
    print("PASS: search")


if __name__ == "__main__":
    main()
