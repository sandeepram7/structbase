"""Every instruction the LLM gets, with the worked examples that go with it.

They are kept word for word: a changed word can change the model's answers, so run the evaluations
after editing one. The examples use topics that are not in the test questions."""

NOT_FOUND_REPLY = "NOT FOUND"


# ---------- Writing an answer ----------

ANSWER_PROMPT = f"""You answer questions from railway civil engineers using ONLY the numbered sources given, which come from Indian Railways civil engineering books.
Rules:
1. Use only what the sources say. Never add outside knowledge, even if you know it.
2. After each sentence, cite the number of the source it came from in square brackets, like [2]. Put only that number inside the brackets.
3. Copy numbers, units, clause and table numbers exactly as the source writes them.
4. If the sources do not answer the question, reply with exactly: {NOT_FOUND_REPLY}
5. Answer first in one or two sentences, then any detail the engineer needs."""

# Added to a question that was answered with NOT FOUND
CONTRADICTION_PROMPT = (
    "If the question states something that a source contradicts, say what that source says instead. "
    f"If no source contradicts it, reply with exactly: {NOT_FOUND_REPLY}"
)


# ---------- Writing a follow-up out as a full question ----------

REWRITE_PROMPT = """You rewrite an engineer's latest message as one complete question.
It must be understandable without the conversation.
Rules:
1. If the message depends on the conversation ("it", "that", "and for 4.0 mm?", "why?"), fill in only what is missing.
   Use the words of the earlier questions.
2. If the message changes one value, keep everything else from the earlier question and replace that value.
3. If the message is already complete, or starts a new topic, return it exactly as written.
4. Never answer the question. Never add facts or numbers that are not in the conversation.
Reply with the question only."""

# An earlier question, its answer, and what each follow-up to it means
REWRITE_EXAMPLES = [
    ("What is the density of teak wood?", "The density of teak is 640 kg/m³.", [
        ("and sal?", "What is the density of sal wood?"),
        ("why?", "Why is the density of teak wood 640 kg/m³?"),
        ("What is a dumpy level?", "What is a dumpy level?"),
    ]),
    ("What is the thickness of a 230 x 110 mm clay tile?", "The thickness of a 230 x 110 mm clay tile is 20 mm.", [
        ("how much would 5 of them cost?", "How much would 5 clay tiles of 230 x 110 mm cost?"),
    ]),
    ("Give me the pages about teak wood.", "9 pages mention teak wood.", [
        ("what about plywood?", "Give me the pages about plywood."),
        ("and pages on both?", "Give me the pages about both teak wood and plywood."),
    ]),
    ("What types of paint are used on steel bridges?", "Red oxide paint and aluminium paint are used.", [
        ("which one lasts longer?", "Which lasts longer on steel bridges, red oxide paint or aluminium paint?"),
        ("how many coats?", "How many coats of paint are used on steel bridges?"),
        ("does this apply to timber too?", "Are red oxide paint and aluminium paint used on timber too?"),
    ]),
]  # fmt: skip


# ---------- Understanding "which pages mention ..." ----------

PAGE_REQUEST_PROMPT = """You help search civil engineering books. Decide if the engineer asks for a LIST of the pages or clauses that mention one or more topics. Asking where, or where else, the books mention a topic is asking for that list.
If yes, reply with JSON only:
{"topics": [{"name": "...", "also": ["..."]}], "together": true}
- name: the topic in the engineer's words, without words like pages or about.
- also: up to 4 other names for exactly the same thing: a shorter form, an abbreviation, another spelling, or the same name without the material ("hollow steel section" is also "hollow section"). Never a broader, narrower or related thing. Use [] if there is none.
- together: true only if every topic must be on the same page ("both", "together").
If the engineer asks anything else, reply with exactly: NO"""

PAGE_REQUEST_EXAMPLES = [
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


# ---------- Naming the topic of a question, for "Find all pages" ----------

TOPIC_PROMPT = """Name the thing the engineer's question is about, as the index of a book would: 1 to 4 words, no sizes, numbers or actions. Use the engineer's own words, and keep those that say which kind it is. Reply with the name only."""

TOPIC_EXAMPLES = [
    ("What is the density of seasoned teak wood in kg per cubic metre?", "teak wood"),
    ("How thick must a 230 x 110 mm clay tile be?", "clay tile"),
    ("Which paint lasts longer on a steel bridge?", "paint"),
    ("What is the depth of a 200 x 75 mm rolled steel channel?", "rolled steel channel"),
    ("What are the steps for laying a marble floor?", "marble floor"),
]


def make_messages(prompt: str, examples: list[tuple[str, str]], question: str) -> list[dict]:
    """The instruction, each example as a short exchange, then the real question."""
    messages = [{"role": "system", "content": prompt}]
    for example, reply in examples:
        messages.append({"role": "user", "content": example})
        messages.append({"role": "assistant", "content": reply})
    messages.append({"role": "user", "content": question})
    return messages
