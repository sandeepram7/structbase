"""Answer a question from the books: search -> top 5 passages -> local LLM -> answer with [n] citations.

  python answer.py "your question"              (GPU if Ollama has one)
  python answer.py "your question" --cpu 2      (CPU only, 2 threads: what a small cloud box gives)

The LLM sees only the 5 passages, numbered [1]..[5]. Every [n] in its answer maps back to a passage,
and each passage carries its book, clause, pages and highlight boxes, so the UI can open the page."""
import json, re, sys, time, urllib.request

from search import OLLAMA, Index

MODEL = "qwen3:4b-instruct"  # chosen in stage 6: as accurate as 7B, ~1.7x faster on CPU
BOOK = {"part1": "Part 1", "part2": "Part 2", "part3": "Part 3"}
NOT_FOUND = "NOT FOUND"
# Context window. Must hold the biggest possible prompt, or Ollama silently drops the start of it
# (our rules). Worst case: the 5 largest units (~29k chars) at 2.46 chars/token (densest measured) ~ 12k.
NUM_CTX = 16384
SYSTEM = f"""You answer questions from railway civil engineers using ONLY the numbered sources given, which come from Indian Railways civil engineering books.
Rules:
1. Use only what the sources say. Never add outside knowledge, even if you know it.
2. After each sentence, cite the number of the source it came from in square brackets, like [2]. Put only that number inside the brackets.
3. Copy numbers, units, clause and table numbers exactly as the source writes them.
4. If the sources do not answer the question, reply with exactly: {NOT_FOUND}
5. Answer first in one or two sentences, then any detail the engineer needs."""


def label(h):
    where = f"clause {h['clause']}" if h["clause"] else (h.get("table_no") and f"Table {h['table_no']}") or h["type"]
    pages = ", ".join(str(p) for p in h["printed_pages"] if p) or "?"
    return f"{BOOK[h['book']]}, {where}, page {pages}"


def squeeze(text):
    """Docling pads tables with runs of spaces and dashes. On CPU the model reads ~50 tokens/s,
    so padding costs real seconds: removing it cuts prompts by ~27%. Checked over all 11,396 units:
    no number changes and the words stay in the same order. Passages are never cut: a cut table
    can hide the very row that search matched (we tried a 2,500 char cap; it hid text in 120 tables)."""
    return re.sub(r"-{4,}", "---", re.sub(r"[ \t]{2,}", " ", text))


def prompt(q, hits):
    blocks = [f"[{i}] {label(h)}\n{h['section'] or ''} {h['title']}\n{squeeze(h['text'])}\n(end of source [{i}])" for i, h in enumerate(hits, 1)]
    return "Sources:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {q}"


def chat(messages, model=MODEL, cpu_threads=None):
    chars = sum(len(m["content"]) for m in messages)
    if chars / 2.4 > NUM_CTX - 1024:  # 1024 left for the answer
        raise ValueError(f"prompt too long for the context window ({chars} chars): raise NUM_CTX")
    opts = {"temperature": 0, "num_ctx": NUM_CTX}
    if cpu_threads:
        opts |= {"num_gpu": 0, "num_thread": cpu_threads}
    body = {"model": model, "messages": messages, "stream": False, "options": opts}
    if model.startswith("qwen3"):
        body["think"] = False  # thinking mode writes hundreds of hidden tokens: far too slow on CPU
    req = urllib.request.Request(f"{OLLAMA}/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.load(r)


def is_not_found(text, cited):
    """Small models sometimes explain before refusing ("...not in the sources. NOT FOUND")."""
    return NOT_FOUND in text.upper() and not cited


CITE = re.compile(r"\[([\d,\s]+)\]")
NUM = re.compile(r"\d+(?:[.,]\d+)*")
WORDS = "two three four five six seven eight nine ten eleven twelve".split()
WORD_NUM = re.compile(r"\b(?:" + "|".join(WORDS) + r")\b", re.I)


def citations(text, n_hits):
    return sorted({int(n) for grp in CITE.findall(text) for n in re.findall(r"\d+", grp) if 1 <= int(n) <= n_hits})


def numbers(text):
    """raw number -> comparable value: '1,000' -> 1000.0, '9.66' -> 9.66, '10.11.3.6' stays text."""
    out = {m.group(): float(m.group().replace(" ", ""))  # the books group digits: "2.204 62" = 2.20462
           for m in re.finditer(r"\d+\.\d{3}(?: \d{1,3})+\b", text)}
    for raw in NUM.findall(text):
        v = raw.replace(",", "") if re.fullmatch(r"\d{1,3}(?:,\d{3})+", raw) else raw
        try:
            out[raw] = float(v)
        except ValueError:
            out[raw] = v
    for m in WORD_NUM.finditer(text):  # "two coats" must match "2 coats" ("one" is skipped: mostly a pronoun)
        out[m.group()] = float(WORDS.index(m.group().lower()) + 2)
    return out


def check(q, text, hits):
    """Stage 7. Every number in the answer must appear in a passage its sentence cites.
    verified    all numbers found where cited
    corrected   a number was found only in another of the 5 passages: its citation is added there
    unverified  a number is in none of the 5 passages, or the answer cites nothing valid
    not_found   the LLM said the books do not answer this
    Numbers from the question itself are allowed (the engineer's own "72 x 72 x 4.8")."""
    # "...pipes. [1]" -> "...pipes [1]." so each citation stays with the sentence it belongs to
    text = re.sub(r"\s*([.!?])((?:\s*\[[\d,\s]+\])+)", r"\2\1", text)
    cited = citations(text, len(hits))
    if is_not_found(text, cited):
        return {"status": "not_found", "answer": text, "cited": [], "flags": [], "moves": []}
    if not cited:
        return {"status": "unverified", "answer": text, "cited": [], "moves": [],
                "flags": [{"reason": "no valid citation"}]}
    # what each passage may vouch for: its text plus its label (clause, table, page numbers)
    vouch = [set(numbers(f"{label(h)} {h['section'] or ''} {h['title']} {h.get('table_no') or ''} {h['text']}").values())
             for h in hits]
    asked = set(numbers(q).values())
    flags, moves, out = [], [], text
    for s in re.split(r"(?<=[.!?])\s+", text):
        own = citations(s, len(hits)) or cited  # a sentence without [n] leans on the answer's citations
        add = set()
        claim = re.sub(r"(?m)^\s*\d{1,2}[.)](?=\s|$)", " ", CITE.sub(" ", s))  # list markers "1." are not facts
        for raw, v in numbers(claim).items():
            if v in asked or any(v in vouch[c - 1] for c in own):
                continue
            elsewhere = [i for i in range(1, len(hits) + 1) if v in vouch[i - 1]]
            if elsewhere:
                moves.append({"number": raw, "cited": own, "found_in": elsewhere[0]})
                add.add(elsewhere[0])
            else:
                flags.append({"number": raw, "sentence": s})
        if add:  # keep the sentence's own citations (they may support its other facts), add the right one
            out = out.replace(s, s.rstrip(".") + "".join(f" [{n}]" for n in sorted(add)) + ("." if s.endswith(".") else ""), 1)
    status = "unverified" if flags else "corrected" if moves else "verified"
    return {"status": status, "answer": out, "cited": citations(out, len(hits)), "flags": flags, "moves": moves}


def answer(q, ix, model=MODEL, cpu_threads=None, k=5):
    hits = ix.search(q, k=k)
    t = time.time()
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt(q, hits)}]
    r = chat(msgs, model, cpu_threads)
    text = r["message"]["content"].split("</think>")[-1].strip()  # thinking-only models leak their reasoning
    c, first = check(q, text, hits), None
    if c["status"] == "unverified":  # one retry, telling the model exactly what failed
        bad = ", ".join(f["number"] for f in c["flags"] if "number" in f)
        fix = (f"These numbers do not appear in the sources: {bad}. " if bad else
               "Your answer did not cite a source by its number. ") + \
              "Answer again using only numbers written in the sources, and cite each sentence like [2]."
        first = {"answer": text, "flags": c["flags"]}
        # same messages up front, so Ollama reuses the passages it has already read: only writing costs time
        r2 = chat(msgs + [{"role": "assistant", "content": text}, {"role": "user", "content": fix}], model, cpu_threads)
        first["retry_timing"] = {"read_tokens": r2.get("prompt_eval_count"), "read_s": round(r2.get("prompt_eval_duration", 0) / 1e9, 1),
                                 "write_s": round(r2.get("eval_duration", 0) / 1e9, 1)}
        text = r2["message"]["content"].split("</think>")[-1].strip()
        c = check(q, text, hits)
    return {
        "question": q, "raw_answer": text, "answer": c["answer"], "status": c["status"],
        "flags": c["flags"], "moves": c["moves"], "not_found": c["status"] == "not_found",
        "cited": c["cited"], "sources": hits, "model": model, "first_attempt": first,
        "timing": {"total_s": round(time.time() - t, 1),
                   "read_s": round(r.get("prompt_eval_duration", 0) / 1e9, 1),
                   "write_s": round(r.get("eval_duration", 0) / 1e9, 1),
                   "load_s": round(r.get("load_duration", 0) / 1e9, 1),
                   "prompt_tokens": r.get("prompt_eval_count"), "answer_tokens": r.get("eval_count")},
    }


def selftest():
    """Run: python answer.py --selftest   (no LLM needed)"""
    h = lambda text, clause="1.1": {"book": "part1", "clause": clause, "type": "clause", "printed_pages": [26],
                                    "section": "", "title": "", "table_no": None, "text": text}
    hits = [h("Cure for 7 to 10 days."), h("97% of earth's water is in the oceans.", "1.8.1.1")]
    q = "How long to cure?"
    assert check(q, "Cure for 7 to 10 days [1].", hits)["status"] == "verified"
    c = check(q, "97% of water is in the oceans [1].", hits)  # right number, wrong passage
    assert c["status"] == "corrected" and c["cited"] == [1, 2] and "[2]" in c["answer"], c
    c = check(q, "Cure for 14 days [1].", hits)  # number in no passage
    assert c["status"] == "unverified" and c["flags"][0]["number"] == "14", c
    assert check(q, "Cure for 7 days [7].", hits)["status"] == "unverified"  # citation out of range
    assert check(q, "NOT FOUND", hits)["status"] == "not_found"
    assert check("weight of 72 x 72 x 4.8?", "A 72 x 72 x 4.8 section: see [1].", hits)["status"] == "verified"
    assert check(q, "See clause 1.8.1.1 [2].", hits)["status"] == "verified"  # label numbers are allowed
    assert numbers("1,000 and 2.204 62")["1,000"] == 1000.0
    assert check(q, "Cure for seven to ten days [1].", hits)["status"] == "verified"  # number words
    kg = [h("1 kg = 2.204 62 lb")]
    assert check(q, "1 kg is 2.20462 lb [1].", kg)["status"] == "verified"  # same value, other grouping
    c = check(q, "Cure for 7 to 10 days. [1] Then 97% is water. [2]", hits)  # citation after the full stop
    assert c["status"] == "verified" and c["answer"] == "Cure for 7 to 10 days [1]. Then 97% is water [2].", c
    assert check(q, "Steps:\n1. Cure it for 7 days [1].\n2. Keep wet [1].", hits)["status"] == "verified"  # list markers
    print("checker self-test passed")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--selftest"]:
        sys.exit(selftest())
    cpu = int(args[args.index("--cpu") + 1]) if "--cpu" in args else None
    q = " ".join(a for i, a in enumerate(args) if a != "--cpu" and (i == 0 or args[i - 1] != "--cpu"))
    a = answer(q, Index(), cpu_threads=cpu)
    print(a["answer"], "\n")
    for n in a["cited"]:
        print(f"[{n}] {label(a['sources'][n - 1])}")
    print(a["timing"])
