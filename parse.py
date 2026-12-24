"""Turn Docling OCR chunks into search units: clauses, tables, figure captions.

Input : ocr_out/partN/pXXXX-YYYY.json (from ocr_all.py)
Output: parsed/units.jsonl   one JSON object per unit
        parsed/stats.txt     counts + weak spots (for the README)

Every unit carries book, clause number, PDF page(s), printed page(s), and highlight
boxes as fractions of the page (x0, y0, x1, y1 from the top-left), so the UI can draw
them on a page image of any size."""
import json, re
from collections import Counter
from pathlib import Path

from docling_core.types.doc import DoclingDocument

ROOT = Path(__file__).parent
OCR, OUT = ROOT / "ocr_out", ROOT / "parsed"
MAX_CHARS = 2000  # ~500 tokens: one unit = one embedding, so a 27-page appendix must be split

# "1.4.5.1 Correction..." but not "1.25 cm plaster": a capital letter or "(" must follow the number
CLAUSE = re.compile(r"^\W{0,2}(\d{1,2}(?:\.\d{1,3}){1,5})\.?\s+([A-Z(].*)", re.S)
APPENDIX = re.compile(r"^\W{0,2}(Appendix\s+\d+(?:\.\d+)*(?:/\d+)?)\s*(.*)", re.S | re.I)
CHAPTER = re.compile(r"Ch\W{0,3}(\d{1,2})\s*:\s*(.+?)\W*$")
TABLE_NO = re.compile(r"Table\s+(\d{1,2}\.\d{1,3})", re.I)
FIG_NO = re.compile(r"Fig(?:ure|\.)?\s+(\d{1,2}\.\d{1,3})", re.I)
IS_CODE = re.compile(r"\bIS\s*[:\-]?\s*\d{3,5}(?:\s*\(\s*Part\s*[\w.]+\s*\))?")


def box(doc, prov):
    """Docling bbox (PDF points) -> fractions of the page, top-left origin."""
    size = doc.pages[prov.page_no].size
    b = prov.bbox.to_top_left_origin(page_height=size.height)
    return {"page": prov.page_no, "x0": round(b.l / size.width, 4), "y0": round(b.t / size.height, 4),
            "x1": round(b.r / size.width, 4), "y1": round(b.b / size.height, 4)}


def refs(text):
    """References a unit makes: IS codes, tables, figures. Kept for the audit trail."""
    return sorted({re.sub(r"\s+", " ", m) for m in IS_CODE.findall(text)}
                  | {f"Table {n}" for n in TABLE_NO.findall(text)}
                  | {f"Figure {n}" for n in FIG_NO.findall(text)})


def new_unit(kind, book, uid, **kw):
    return {"id": f"{book}-{kind[0]}{uid:05d}", "type": kind, "book": book, "clause": None,
            "title": "", "text": "", "chapter": None, "section": None,
            "pdf_pages": [], "printed_pages": [], "boxes": [], **kw}


def add_prov(unit, doc, item):
    for p in item.prov:
        unit["boxes"].append(box(doc, p))
        if p.page_no not in unit["pdf_pages"]:
            unit["pdf_pages"].append(p.page_no)


def parse_book(book):
    units, uid = [], 0
    clause = None          # the clause unit currently being filled
    chapter = (None, None)  # (number, name), from the "Ch. 1: ..." page header
    cur_section = None      # from the odd-page header, carried over even pages
    printed = {}            # pdf page -> printed page, read from the page footers

    def close():
        if clause and clause["text"].strip():
            clause["refs"] = refs(clause["text"])
            units.append(clause)

    for path in sorted((OCR / book).glob("p*.json")):
        doc = DoclingDocument.load_from_json(path)

        # Furniture: footer = printed page number, headers = chapter / section names
        section, chap_at = {}, {}
        for t in doc.texts:
            if not t.prov:
                continue
            pg = t.prov[0].page_no
            if t.label.value == "page_footer" and t.text.strip().isdigit():
                printed[pg] = int(t.text.strip())
            elif t.label.value == "page_header":
                m = CHAPTER.search(t.text)
                if m:
                    chap_at[pg] = (int(m.group(1)), m.group(2).strip())
                elif re.match(r"\W{0,2}\d{1,2}\.\d{1,2}\s+[A-Z]", t.text):  # skip garbled headers
                    section[pg] = t.text.strip(" .")
        # captions are emitted with their table/picture, not as loose text
        owned = {c.cref for it in (*doc.tables, *doc.pictures) for c in it.captions}

        for item, _ in doc.iterate_items():
            label = item.label.value
            if label == "caption" and item.self_ref in owned:
                continue
            pg = item.prov[0].page_no if item.prov else None
            if pg in chap_at:  # even pages carry "Ch. N: ..." in the header
                chapter = chap_at[pg]
            cur_section = section.get(pg, cur_section)

            if label == "table":
                uid += 1
                cap = item.caption_text(doc)
                df = item.export_to_dataframe(doc)
                t = new_unit("table", book, uid, title=cap, chapter=chapter[0], section=cur_section,
                             clause=clause["clause"] if clause else None,
                             table_no=(TABLE_NO.search(cap) or [None, None])[1],
                             fallback=item.data.num_rows * item.data.num_cols <= 1,
                             # list form, not dicts: OCR'd headers repeat ("Min.", "Max." under two groups)
                             columns=[str(c) for c in df.columns], rows=df.astype(str).values.tolist())
                t["text"] = f"{cap}\n{item.export_to_markdown(doc)}".strip()
                t["context"] = clause["title"] if clause else ""
                t["refs"] = refs(t["text"])
                add_prov(t, doc, item)
                units.append(t)
                continue

            if label == "picture":
                cap = item.caption_text(doc)
                if cap:  # drawing itself is skipped (brief: "skip drawings"), caption stays searchable
                    uid += 1
                    f = new_unit("figure", book, uid, title=cap, text=cap, chapter=chapter[0],
                                 section=cur_section, clause=clause["clause"] if clause else None,
                                 figure_no=(FIG_NO.search(cap) or [None, None])[1])
                    f["refs"] = refs(cap)
                    add_prov(f, doc, item)
                    units.append(f)
                continue

            text = getattr(item, "text", "").strip()
            if label == "formula":
                text = f"$${text}$$" if text else getattr(item, "orig", "").strip()
            marker = getattr(item, "marker", "") or ""
            head = f"{marker} {text}".strip() if marker.strip("-•·* ") else text  # keep "1.4.5.3", "i)", "(a)"; drop bullets
            if not head:
                continue

            m = CLAUSE.match(head) or APPENDIX.match(head)
            # a clause number must belong to the current chapter or the next one (a chapter's
            # opening pages have no "Ch." header yet); stops "2.5 Kg" style false starts
            if m and CLAUSE.match(head) and chapter[0]:
                ch = int(m.group(1).split(".")[0])
                if ch == chapter[0] + 1:
                    chapter = (ch, None)
                elif ch != chapter[0]:
                    m = None
            if m:
                close()
                uid += 1
                title = re.split(r"[:.]\s", m.group(2), maxsplit=1)[0][:120]
                clause = new_unit("clause", book, uid, clause=m.group(1), title=title,
                                  chapter=chapter[0], section=cur_section)
            elif clause is None:  # text before the first clause of the book (preface, contents)
                uid += 1
                clause = new_unit("clause", book, uid, title="(front matter)", chapter=chapter[0])
            elif len(clause["text"]) + len(head) > MAX_CHARS:  # long appendix/reference list: split
                close()
                uid += 1
                clause = new_unit("clause", book, uid, clause=clause["clause"], title=clause["title"],
                                  chapter=clause["chapter"], section=cur_section,
                                  part=clause.get("part", 1) + 1)
            clause["text"] += head + "\n"
            add_prov(clause, doc, item)
    close()

    # A footer whose offset (printed - pdf) disagrees with both neighbours, while they agree with
    # each other, is an OCR misread ("66" for "70"): drop it and treat that page as having no footer
    pages = sorted(printed)
    off = {p: printed[p] - p for p in pages}
    for a, p, b in zip(pages, pages[1:], pages[2:]):
        if off[a] == off[b] != off[p]:
            del printed[p]
    # Pages with no footer (chapter openers, full-page figures): take the nearest footer's number
    # and add the page distance. guessed_pages lists them so the UI/README can say so.
    for u in units:
        for pg in u["pdf_pages"]:
            if pg in printed:
                u["printed_pages"].append(printed[pg])
            else:
                near = min(printed, key=lambda k: abs(k - pg))
                u["printed_pages"].append(printed[near] + pg - near)
                u.setdefault("guessed_pages", []).append(pg)
    return units


def check(units):
    """Spot checks against pages read by eye during the OCR test."""
    by_clause = {(u["book"], u["clause"]): u for u in units if u["type"] == "clause"}
    c = by_clause[("part1", "1.4.5.1")]
    assert "Corrected TPI" in c["text"] and 50 in c["pdf_pages"] and 26 in c["printed_pages"], c
    t = next(u for u in units if u["type"] == "table" and u.get("table_no") == "1.10" and u["book"] == "part1")
    assert t["pdf_pages"] == [50] and not t["fallback"] and t["rows"][0][:3] == ["Roof", "2.33", "100"], t["rows"]
    assert "3.9.6" in {u["clause"] for u in units if u["book"] == "part1"}
    assert all(0 <= b[k] <= 1 for u in units for b in u["boxes"] for k in ("x0", "y0", "x1", "y1"))
    print("checks passed")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    units = [u for book in ("part1", "part2", "part3") for u in parse_book(book)]
    with open(OUT / "units.jsonl", "w", encoding="utf-8") as f:
        for u in units:
            f.write(json.dumps(u, ensure_ascii=False) + "\n")

    kinds = Counter((u["book"], u["type"]) for u in units)
    tables = [u for u in units if u["type"] == "table"]
    lines = [f"{b} {k}: {n}" for (b, k), n in sorted(kinds.items())]
    lines += [f"tables without a caption: {sum(not t['title'] for t in tables)} of {len(tables)}",
              "tables that fell back to one text cell: "
              + ", ".join(f"{t['book']} p{t['pdf_pages'][0]}" for t in tables if t["fallback"]),
              f"units with a guessed printed page (no footer on that page): {sum('guessed_pages' in u for u in units)}",
              f"longest clause (chars): {max(len(u['text']) for u in units if u['type'] == 'clause')}"]
    (OUT / "stats.txt").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    check(units)
