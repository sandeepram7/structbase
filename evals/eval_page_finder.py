"""Are page lists complete, and are requests understood?

  python -m evals.eval_page_finder      (about a minute on a graphics card)

1. The list is compared with a separate plain reading of every piece (no search index): each page whose text
   has the topic's words must be listed.
2. Wordings written without looking at the word filter (evals/routing.json). It is known to miss many lists.
   What matters is that no ordinary question is taken for one.
3. "Find all pages": does the list for a question's topic hold the page with its answer?"""

import json
import re

from answering.page_finder import describe
from pipeline import AnswerPipeline, build_pipeline
from shared.books import UNITS_FILE
from shared.config_loader import PROJECT_DIR

# request -> a pattern per topic that every listed page must be found by
REQUESTS = {
    "give me the pages that talk about hollow steel sections": [r"hollow (steel )?sections?\b"],
    "Which pages mention stainless steel?": [r"stainless steel"],
    "I need pages that talk about both glass and stainless steel": [r"\bglass(es)?\b", r"stainless steel"],
    "all pages on aluminium": [r"\balumini?um\b"],
    "list the clauses on termite control": [r"termite control"],
    "pages about both bamboo and termites": [r"\bbamboos?\b", r"\btermites?\b"],
    # The same need in other words
    "where is the term hollow steel mentioned": [r"hollow steel"],
    'Is "hollow steel" mentioned anywhere else?': [r"hollow steel"],
    "Is that the only place where stainless steel is mentioned?": [r"stainless steel"],
    "where do the books talk about termite control": [r"termite control"],
    "does bamboo come up anywhere in the books": [r"\bbamboos?\b"],
    "what are all the places that discuss geotextiles": [r"\bgeotextiles?\b"],
    # Other everyday ways to ask for a list
    "which page talks about hollow steel": [r"hollow steel"],
    "list all mentions of stainless steel": [r"stainless steel"],
    "every reference to termite control in the books": [r"termite control"],
    "Which section covers bamboo?": [r"\bbamboos?\b"],
}
NOT_LISTS = [
    "What do clauses 5.2 and 5.3 say about curing?",
    "How many clauses does IS 456 have on durability?",
    "In which places should expansion joints be provided?",
    "Where should weep holes be provided?",
    "where is the square hollow used",
    "Where do cracks appear in a masonry wall?",
    "What is the minimum cover mentioned for slabs?",
    "What does the book mention about curing of concrete?",
    "Can geotextiles be used anywhere other than embankments?",
    "Which section is used for door frames in houses?",
    "What is on page 967 of part 1?",
    "What is the weight of a one page site report?",
    "Which clause gives the minimum curing period?",
]


def read_json(name: str) -> dict:
    return json.loads((PROJECT_DIR / "evals" / name).read_text(encoding="utf-8"))


def check_routing(pipeline: AnswerPipeline) -> None:
    for group, wordings in read_json("routing.json").items():
        if group == "_about":
            continue
        wrong = [q for q in wordings if (pipeline.page_requests.read(q, []) is not None) != (group == "lists")]
        print(f"new wordings, {group}: {len(wordings) - len(wrong)} of {len(wordings)} right. Wrong: {wrong}")


def check_every_page(pipeline: AnswerPipeline) -> None:
    tests = [test for test in read_json("questions.json")["questions"] if test["pages"]]
    missed = []
    for test in tests:
        topic_name = pipeline.page_requests.name_topic(test["q"])
        request = pipeline.page_requests.read(f"Which pages mention {topic_name}?", [])
        topics = request["topics"] if request else []
        found = pipeline.page_finder.find({"topics": topics, "together": False})["pages"] if topics else []
        units = [unit for page in found for unit in page["units"]]
        if not any(unit["book"] == test["book"] and set(unit["pdf_pages"]) & set(test["pages"]) for unit in units):
            missed.append(f"{test['q']} -> {[topic['name'] for topic in topics]}, {len(found)} pages")
    print(
        f"see every page: {len(tests) - len(missed)} of {len(tests)} lists hold the answer's page. Not:",
        *missed,
        sep="\n  ",
    )


def main() -> None:
    with open(UNITS_FILE, encoding="utf-8") as file:
        units = [json.loads(line) for line in file]
    pipeline = build_pipeline()
    check_routing(pipeline)
    check_every_page(pipeline)
    for question, patterns in REQUESTS.items():
        request = pipeline.page_requests.read(question, [])
        if request is None:
            print(f"NOT UNDERSTOOD  {question}")
            continue
        result = pipeline.page_finder.find(request)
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
        is_list = pipeline.page_requests.read(question, []) is not None
        print(f"{'WRONG: a list' if is_list else 'ok, not a list'}  {question}")


if __name__ == "__main__":
    main()
