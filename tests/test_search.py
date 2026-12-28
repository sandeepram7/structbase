"""Quick check that search finds passages we confirmed by eye on the real pages.
Needs the index and Ollama running (for meaning search).

  python tests/test_search.py

The full measurement with 45 questions is evals/eval_retrieval.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from search import SearchIndex, find_clause_numbers  # noqa: E402

KNOWN_ANSWERS = [
    ("How is corrected TPI calculated for an air-conditioned building?", "part1", "1.4.5.1"),
    ("What is the factor of safety against sliding of a retaining wall foundation?", "part1", "3.9.6"),
    ("Table 1.10", "part1", "1.10"),
    ("maximum U value for a roof in hot dry zone", "part1", "1.10"),
]

# What is typed under Tables -> the number, clause or id of the table that must come first
KNOWN_TABLES = [
    ("Table 3.7", "3.7"),
    ("1.4.4", "1.4.4"),
    ("Table 5.14B", "part1-t01645"),
    ("clause 13.4.2.5", "13.4.2.5"),
    ("square hollow", "part1-t06533"),
    ("bearing capacity", "3.7"),
]


def main() -> None:
    # clause numbers: named or with two dots count; sizes and values do not
    assert find_clause_numbers("Explain clause 3.9.7") == find_clause_numbers("what does 3.9.7 say") == ["3.9.7"]
    assert find_clause_numbers("weight of a 72 x 72 x 4.8 mm section") == find_clause_numbers("is 2.5 m enough") == []

    index = SearchIndex()
    assert index.find_missing_clauses("What does Clause 99.9.9 in Part 2 say about bearings?") == ["99.9.9"]
    assert index.find_missing_clauses("Explain clause 3.9.7, section 18.4 and Table 99.9") == []
    for typed, wanted in KNOWN_TABLES:
        found = index.find_tables(typed)[0]
        assert wanted in (found.get("table_no"), found["clause"], found["id"]), (typed, found["title"])

    failures = 0
    for question, book, wanted in KNOWN_ANSWERS:
        results = index.search(question)
        found = any(r["book"] == book and wanted in (r["clause"], r.get("table_no")) for r in results)
        failures += not found
        print("PASS" if found else "FAIL", question)
        for r in results:
            print(f"   {r['id']} clause={r['clause']} table={r.get('table_no')} {r['found_by']} {r['title'][:60]}")
    assert not failures, f"{failures} search checks failed"


if __name__ == "__main__":
    main()
