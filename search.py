"""Hybrid search over parsed/units.jsonl.

  build:  python search.py build    -> index/units.db (SQLite FTS5) + index/emb.npy (vectors)
  check:  python search.py          -> runs known questions, asserts the right clause comes back

Three ways to find a unit, merged with reciprocal rank fusion (RRF):
  exact   clause / table / figure numbers and IS codes named in the question
  keyword BM25 over the unit text (SQLite FTS5, built into Python)
  meaning cosine similarity of qwen3-embedding vectors (served by Ollama, offline)
Every hit records which method found it and at what rank: that is the audit trail."""
import json, os, re, sqlite3, sys, urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).parent
IDX = ROOT / "index"
OLLAMA = os.environ.get("OLLAMA_URL", "http://localhost:11434")
EMBED_MODEL = "qwen3-embedding:0.6b"
# Qwen3 embedding expects an instruction on the query side only
QUERY_PREFIX = "Instruct: Given a question about civil engineering codes and practice, retrieve the passage that answers it\nQuery: "
RRF_K = 60  # standard RRF constant: dampens the gap between rank 1 and rank 2

# A clause number is named after "clause"/"section"/"para", or has 2+ dots (3.9.7). A bare "4.8" is
# far more often a size or value ("72 x 72 x 4.8 mm") than a clause, and exact hits jump to rank 1.
CLAUSE_NO = re.compile(r"(?:\b(?:clause|cl\.|section|sec\.|para(?:graph)?)\s*(\d{1,2}(?:\.\d{1,3}){1,5})\b)"
                       r"|(?<![\d.])(\d{1,2}(?:\.\d{1,3}){2,5})\b(?![\d.]*\s*(?:mm|cm|m|kg|kn|n|mpa)\b)", re.I)
TABLE_NO = re.compile(r"Table\s+(\d{1,2}\.\d{1,3})", re.I)
FIG_NO = re.compile(r"Fig(?:ure|\.)?\s+(\d{1,2}\.\d{1,3})", re.I)
IS_CODE = re.compile(r"\bIS\s*[:\-]?\s*(\d{3,5})", re.I)


def embed(texts):
    req = urllib.request.Request(f"{OLLAMA}/api/embed", method="POST",
                                 data=json.dumps({"model": EMBED_MODEL, "input": texts}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        v = np.array(json.load(r)["embeddings"], dtype=np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def search_text(u):
    """What gets indexed: the unit text plus where it sits, so 'retaining wall sliding'
    can match a clause whose own text never repeats the section name."""
    where = f"Clause {u['clause']} {u['title']}" if u["clause"] else u["title"]
    return f"{u['section'] or ''} | {where}\n{u.get('context', '')}\n{u['text']}"


def build():
    IDX.mkdir(exist_ok=True)
    units = [json.loads(l) for l in open(ROOT / "parsed/units.jsonl", encoding="utf-8")]
    db_path = IDX / "units.db"
    db_path.unlink(missing_ok=True)
    db = sqlite3.connect(db_path)
    db.execute("create table units(rowid integer primary key, id text unique, type text, book text,"
               " clause text, table_no text, figure_no text, refs text, json text)")
    db.execute("create virtual table fts using fts5(body, tokenize='porter unicode61')")  # porter: walls ~ wall
    for i, u in enumerate(units):
        db.execute("insert into units values(?,?,?,?,?,?,?,?,?)",
                   (i, u["id"], u["type"], u["book"], u["clause"], u.get("table_no"), u.get("figure_no"),
                    " ".join(u.get("refs", [])), json.dumps(u, ensure_ascii=False)))
        db.execute("insert into fts(rowid, body) values(?,?)", (i, search_text(u)))
    db.commit()

    vecs = []
    for s in range(0, len(units), 64):
        vecs.append(embed([search_text(u) for u in units[s:s + 64]]))
        print(f"embedded {min(s + 64, len(units))}/{len(units)}", end="\r", flush=True)
    np.save(IDX / "emb.npy", np.vstack(vecs))  # row i = units.rowid i
    print(f"\nindex built: {len(units)} units")


class Index:
    def __init__(self):
        self.db = sqlite3.connect(IDX / "units.db", check_same_thread=False)
        self.emb = np.load(IDX / "emb.npy")

    def unit(self, rowid):
        return json.loads(self.db.execute("select json from units where rowid=?", (rowid,)).fetchone()[0])

    def exact(self, q):
        rows = []
        for n in TABLE_NO.findall(q):
            rows += self.db.execute("select rowid from units where table_no=?", (n,)).fetchall()
        for n in FIG_NO.findall(q):
            rows += self.db.execute("select rowid from units where figure_no=?", (n,)).fetchall()
        q_wo = TABLE_NO.sub("", FIG_NO.sub("", q))
        for n in (a or b for a, b in CLAUSE_NO.findall(q_wo)):
            rows += self.db.execute("select rowid from units where clause=? and type='clause'", (n,)).fetchall()
        for n in IS_CODE.findall(q):
            rows += self.db.execute("select rowid from units where refs like ?", (f"%IS%{n}%",)).fetchall()
        return list(dict.fromkeys(r[0] for r in rows))[:20]

    def keyword(self, q, k=50):
        words = re.findall(r"[A-Za-z0-9]+", q)
        if not words:
            return []
        match = " OR ".join(f'"{w}"' for w in words)  # quoted: user text can't inject FTS syntax
        return [r[0] for r in self.db.execute(
            "select rowid from fts where fts match ? order by bm25(fts) limit ?", (match, k))]

    def meaning(self, q, k=50):
        scores = self.emb @ embed([QUERY_PREFIX + q])[0]
        return [int(i) for i in np.argsort(-scores)[:k]]

    def search(self, q, k=5, methods=("exact", "keyword", "meaning"), seats=True):
        ranked = {m: getattr(self, m)(q) for m in methods}  # methods: lets the test switch parts off
        score, found_by = {}, {}
        for method, ids in ranked.items():
            for rank, rid in enumerate(ids, 1):
                # exact hits get a head start: a named clause/table should never be outranked
                score[rid] = score.get(rid, 0) + (1.0 if method == "exact" else 0) + 1 / (RRF_K + rank)
                found_by.setdefault(rid, {})[method] = rank
        top = sorted(score, key=score.get, reverse=True)[:k]
        # Seat rule: each method's own first choice always stays in the top k. Fusion alone lets two
        # lukewarm agreements beat one confident pick: meaning search ranks the kg/lb table 1st but
        # keyword search misses it ("lb", not "pounds"); keyword search alone finds brand names like
        # "Snowcem" that meaning search does not know. Measured in tests/eval_retrieval.py.
        if seats:
            best = [ranked[m][0] for m in ("meaning", "keyword") if ranked.get(m)]
            seated = list(dict.fromkeys(b for b in best if b not in top))
            top = top[:k - len(seated)] + seated
        return [{**self.unit(r), "score": round(score[r], 4), "found_by": found_by[r]} for r in top]


def check():
    """Known questions -> the clause/table we read on the real page must be in the top 5."""
    pick = lambda q: [a or b for a, b in CLAUSE_NO.findall(q)]
    assert pick("Explain clause 3.9.7") == pick("what does 3.9.7 say") == ["3.9.7"]
    assert pick("weight of a 72 x 72 x 4.8 mm section") == pick("is 2.5 m enough") == []
    ix = Index()
    cases = [
        ("How is corrected TPI calculated for an air-conditioned building?", ("part1", "1.4.5.1")),
        ("What is the factor of safety against sliding of a retaining wall foundation?", ("part1", "3.9.6")),
        ("Table 1.10", ("part1", "1.10")),
        ("maximum U value for a roof in hot dry zone", ("part1", "1.10")),
    ]
    fails = 0
    for q, (book, want) in cases:
        hits = ix.search(q, k=5)
        ok = any(h["book"] == book and want in (h["clause"], h.get("table_no")) for h in hits)
        fails += not ok
        print("PASS" if ok else "FAIL", q)
        for h in hits:
            print(f"   {h['id']} clause={h['clause']} table={h.get('table_no')} {h['found_by']} {h['title'][:60]}")
    assert not fails, f"{fails} retrieval checks failed"


if __name__ == "__main__":
    build() if sys.argv[1:] == ["build"] else check()
