"""Are page lists complete, and are requests understood?

  python evals/eval_page_finder.py      (about a minute on a graphics card)

The list is compared with a separate plain reading of every piece (no search index): each page whose text
has the topic's words must be listed."""

import json
import re
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))
from page_finder import check_names, describe, find_pages, understand_request  # noqa: E402
from pipeline import AnswerPipeline  # noqa: E402

# request -> a pattern per topic that every listed page must be found by
REQUESTS = {
    "give me the pages that talk about hollow steel sections": [r"hollow (steel )?sections?\b"],
    "Which pages mention stainless steel?": [r"stainless steel"],
    "I need pages that talk about both glass and stainless steel": [r"\bglass(es)?\b", r"stainless steel"],
    "all pages on aluminium": [r"\balumini?um\b"],
    "list the clauses on termite control": [r"termite control"],
    "pages about both bamboo and termites": [r"\bbamboos?\b", r"\btermites?\b"],
}
NOT_LISTS = [
    "What do clauses 5.2 and 5.3 say about curing?",
    "How many clauses does IS 456 have on durability?",
    "In which places should expansion joints be provided?",
]


def main() -> None:
    with open(PROJECT_DIR / "parsed/units.jsonl", encoding="utf-8") as file:
        units = [json.loads(line) for line in file]
    pipeline = AnswerPipeline()
    for question, patterns in REQUESTS.items():
        request = understand_request(pipeline.writer, question)
        if request is None:
            print(f"NOT UNDERSTOOD  {question}")
            continue
        request["topics"] = [check_names(pipeline.index, topic) for topic in request["topics"]]
        result = find_pages(pipeline.index, request)
        listed = {(page["units"][0]["book"], page["units"][0]["pdf_pages"][0]) for page in result["pages"]}
        expected = set.intersection(
            *(
                {(u["book"], u["pdf_pages"][0]) for u in units if re.search(pattern, u["text"], re.IGNORECASE)}
                for pattern in patterns
            )
        )
        print(f"{len(expected & listed)} of {len(expected)} expected pages listed, {len(listed)} in all.  {question}")
        print(f"    {describe(result)} Names: {[topic['names'] for topic in request['topics']]}")
    for question in NOT_LISTS:
        is_list = understand_request(pipeline.writer, question) is not None
        print(f"{'WRONG: a list' if is_list else 'ok, not a list'}  {question}")


if __name__ == "__main__":
    main()
