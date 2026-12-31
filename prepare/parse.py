"""Step 2: cuts the OCR output into passages ("units"): clauses, tables and figure captions.

  python -m prepare.parse      (about 25 seconds; needs the docling environment)

Input : ocr_out/partN/pXXXX-YYYY.json
Output: parsed/units.jsonl    one passage per line
        parsed/stats.txt      counts and weak spots

Every unit knows its book, clause, PDF and printed pages, and its boxes on the page as fractions from
0 to 1, so they fit a page image of any size."""

import json
import logging
import re
from collections import Counter

from docling_core.types.doc import DoclingDocument

from prepare.list_order import repair_lists
from shared.books import BOOK_NAMES, FIGURE_NUMBER, OCR_DIR, STATS_FILE, TABLE_NUMBER, UNITS_FILE
from shared.config_loader import load_config

CONFIG = load_config()
LONGEST_CLAUSE_TITLE = 120
logger = logging.getLogger(__name__)

# "1.4.5.1 Correction factors" but not "1.25 cm plaster": a capital letter or "(" must follow the number
CLAUSE_START = re.compile(r"^\W{0,2}(\d{1,2}(?:\.\d{1,3}){1,5})\.?\s+([A-Z(].*)", re.DOTALL)
APPENDIX_START = re.compile(r"^\W{0,2}(Appendix\s+\d+(?:\.\d+)*(?:/\d+)?)\s*(.*)", re.DOTALL | re.IGNORECASE)
CHAPTER_HEADER = re.compile(r"Ch\W{0,3}(\d{1,2})\s*:\s*(.+?)\W*$")
# Some headers were scanned badly ("I.'inl n uil non ngs"), so only a real section name is accepted
SECTION_HEADER = re.compile(r"\W{0,2}\d{1,2}\.\d{1,2}\s+[A-Z]")
IS_CODE = re.compile(r"\bIS\s*[:\-]?\s*\d{3,5}(?:\s*\(\s*Part\s*[\w.]+\s*\))?")


class BookParser:
    """Walks through one book in reading order and groups its fragments into units.

    It remembers where it is: the clause being filled, the chapter and the section."""

    def __init__(self, book: str):
        self.book = book
        self.units = []
        self.unit_count = 0
        self.clause = None
        self.clause_lines = []  # the fragments of the open clause, each with its boxes
        self.chapter = None
        self.section = None
        self.printed_page_by_pdf_page = {}

    def parse(self) -> list[dict]:
        for path in sorted((OCR_DIR / self.book).glob("p*.json")):
            self._parse_batch(DoclingDocument.load_from_json(path))
        self._close_clause()

        self._drop_misread_page_numbers()
        self._fill_printed_pages()
        return self.units

    def _parse_batch(self, doc: DoclingDocument) -> None:
        sections, chapters = self._read_page_headers_and_footers(doc)
        # A caption is kept with its table or picture, not as loose text
        owned_captions = {caption.cref for item in (*doc.tables, *doc.pictures) for caption in item.captions}

        for item, _level in doc.iterate_items():
            kind = item.label.value
            if kind == "caption" and item.self_ref in owned_captions:
                continue

            self._follow_page(item, sections, chapters)
            if kind == "table":
                self._add_table(doc, item)
            elif kind == "picture":
                self._add_figure(doc, item)
            else:
                self._add_text(doc, item)

    # ---------- Where in the book we are ----------

    def _read_page_headers_and_footers(self, doc: DoclingDocument) -> tuple[dict, dict]:
        """The section and the chapter of each page, from its header. The footer holds the printed page
        number, which is kept for the end."""
        sections, chapters = {}, {}
        for text in doc.texts:
            if not text.prov:
                continue
            page = text.prov[0].page_no
            words = text.text.strip()

            if text.label.value == "page_footer" and words.isdigit():
                self.printed_page_by_pdf_page[page] = int(words)
            elif text.label.value == "page_header":
                chapter = CHAPTER_HEADER.search(text.text)
                if chapter:
                    chapters[page] = int(chapter.group(1))
                elif SECTION_HEADER.match(text.text):
                    sections[page] = text.text.strip(" .")
        return sections, chapters

    def _follow_page(self, item, sections: dict, chapters: dict) -> None:
        """Only every second page names its chapter, and the others their section, so each is kept until
        the next one."""
        page = item.prov[0].page_no if item.prov else None
        self.chapter = chapters.get(page, self.chapter)
        self.section = sections.get(page, self.section)

    # ---------- Tables and figures: one unit each ----------

    def _add_table(self, doc: DoclingDocument, item) -> None:
        caption = item.caption_text(doc)
        table = item.export_to_dataframe(doc)
        unit = self._make_unit(
            "table",
            title=caption,
            clause=self._get_clause_number(),
            table_no=find_number(TABLE_NUMBER, caption),
            fallback=item.data.num_rows * item.data.num_cols <= 1,  # the OCR could not find the rows
            # Lists and not dicts, because two columns can have the same heading
            columns=[str(column) for column in table.columns],
            rows=table.astype(str).values.tolist(),
        )
        unit["text"] = f"{caption}\n{item.export_to_markdown(doc)}".strip()
        unit["context"] = self.clause["title"] if self.clause else ""
        unit["refs"] = find_references(unit["text"])
        add_positions(unit, doc, item)
        self.units.append(unit)

    def _add_figure(self, doc: DoclingDocument, item) -> None:
        """A drawing cannot be read, but its caption can be found."""
        caption = item.caption_text(doc)
        if not caption:
            return

        unit = self._make_unit(
            "figure",
            title=caption,
            text=caption,
            clause=self._get_clause_number(),
            figure_no=find_number(FIGURE_NUMBER, caption),
        )
        unit["refs"] = find_references(caption)
        add_positions(unit, doc, item)
        self.units.append(unit)

    # ---------- Text: added to the open clause until the next one starts ----------

    def _add_text(self, doc: DoclingDocument, item) -> None:
        line = read_line(item)
        if not line:
            return

        start = self._find_clause_start(line)
        if start:
            number, words = start
            title = re.split(r"[:.]\s", words, maxsplit=1)[0][:LONGEST_CLAUSE_TITLE]
            self._open_clause(clause=number, title=title)
        elif self.clause is None:
            self._open_clause(title="(front matter)")
        elif len(self.clause["text"]) + len(line) > CONFIG["max_clause_chars"]:
            self._open_next_part()

        self.clause["text"] += line + "\n"
        add_positions(self.clause, doc, item)
        self.clause_lines.append({"text": line, "boxes": [make_page_box(doc, place) for place in item.prov]})

    def _find_clause_start(self, line: str) -> tuple[str, str] | None:
        """The number of a new clause or appendix, and the words after it."""
        appendix = APPENDIX_START.match(line)
        clause = CLAUSE_START.match(line)
        if not clause:
            return appendix.groups() if appendix else None

        # A clause belongs to this chapter or the next one, whose first pages have no chapter header.
        # So "2.5 Kg" in chapter 6 does not start clause 2.5
        clause_chapter = int(clause.group(1).split(".")[0])
        if self.chapter is None:
            return clause.groups()
        if clause_chapter not in (self.chapter, self.chapter + 1):
            return None
        self.chapter = clause_chapter
        return clause.groups()

    def _open_clause(self, **fields) -> None:
        self._close_clause()
        self.clause = self._make_unit("clause", **fields)
        self.clause_lines = []

    def _open_next_part(self) -> None:
        """Continues a long clause in a new unit. One vector cannot stand for many topics at once."""
        kept = {field: self.clause[field] for field in ("clause", "title", "chapter")}
        part = self.clause.get("part", 1) + 1
        self._open_clause(**kept, part=part)

    def _close_clause(self) -> None:
        if self.clause and self.clause["text"].strip():
            lines = repair_lists(self.clause_lines)
            self.clause["text"] = "".join(line["text"] + "\n" for line in lines)
            self.clause["boxes"] = [box for line in lines for box in line["boxes"]]
            self.clause["refs"] = find_references(self.clause["text"])
            self.units.append(self.clause)

    def _get_clause_number(self) -> str | None:
        return self.clause["clause"] if self.clause else None

    def _make_unit(self, kind: str, **fields) -> dict:
        self.unit_count += 1
        return {
            "id": f"{self.book}-{kind[0]}{self.unit_count:05d}",
            "type": kind,
            "book": self.book,
            "clause": None,
            "title": "",
            "text": "",
            "chapter": self.chapter,
            "section": self.section,
            "pdf_pages": [],
            "printed_pages": [],
            "boxes": [],
            **fields,
        }

    # ---------- Printed page numbers ----------

    def _drop_misread_page_numbers(self) -> None:
        """Printed and PDF page numbers rise together, so their difference stays the same. When both
        neighbours of a page agree and the page itself does not, the OCR misread it: "66" for "70"."""
        printed = self.printed_page_by_pdf_page
        pages = sorted(printed)
        difference = {page: printed[page] - page for page in pages}

        for before, page, after in zip(pages, pages[1:], pages[2:], strict=False):
            neighbours_agree = difference[before] == difference[after]
            if neighbours_agree and difference[page] != difference[before]:
                del printed[page]

    def _fill_printed_pages(self) -> None:
        """A page without a printed number is counted from the nearest page that has one, and is listed
        in guessed_pages."""
        printed = self.printed_page_by_pdf_page
        for unit in self.units:
            for page in unit["pdf_pages"]:
                if page in printed:
                    unit["printed_pages"].append(printed[page])
                    continue
                nearest = min(printed, key=lambda known_page: abs(known_page - page))
                unit["printed_pages"].append(printed[nearest] + page - nearest)
                unit.setdefault("guessed_pages", []).append(page)


# ---------- Reading one fragment ----------


def read_line(item) -> str:
    """The text of a fragment, with list labels such as "i)" and "(a)" but without bullets."""
    text = getattr(item, "text", "").strip()
    if item.label.value == "formula":
        text = f"$${text}$$" if text else getattr(item, "orig", "").strip()

    # The OCR sometimes moves a clause number out of the text into the marker
    marker = getattr(item, "marker", "") or ""
    is_only_a_bullet = not marker.strip("-•·* ")
    return text if is_only_a_bullet else f"{marker} {text}".strip()


def find_number(pattern: re.Pattern, text: str) -> str | None:
    match = pattern.search(text)
    return match.group(1) if match else None


def find_references(text: str) -> list[str]:
    """The IS codes, tables and figures a unit mentions."""
    codes = {re.sub(r"\s+", " ", code) for code in IS_CODE.findall(text)}
    tables = {f"Table {number}" for number in TABLE_NUMBER.findall(text)}
    figures = {f"Figure {number}" for number in FIGURE_NUMBER.findall(text)}
    return sorted(codes | tables | figures)


def add_positions(unit: dict, doc: DoclingDocument, item) -> None:
    for place in item.prov:
        unit["boxes"].append(make_page_box(doc, place))
        if place.page_no not in unit["pdf_pages"]:
            unit["pdf_pages"].append(place.page_no)


def make_page_box(doc: DoclingDocument, place) -> dict:
    """The box in PDF points -> fractions of the page, from its top left corner."""
    size = doc.pages[place.page_no].size
    box = place.bbox.to_top_left_origin(page_height=size.height)
    return {
        "page": place.page_no,
        "x0": round(box.l / size.width, 4),
        "y0": round(box.t / size.height, 4),
        "x1": round(box.r / size.width, 4),
        "y1": round(box.b / size.height, 4),
    }


# ---------- Counts and checks ----------


def describe(units: list[dict]) -> list[str]:
    kinds = Counter((unit["book"], unit["type"]) for unit in units)
    tables = [unit for unit in units if unit["type"] == "table"]
    without_caption = sum(not table["title"] for table in tables)
    without_rows = [f"{table['book']} p{table['pdf_pages'][0]}" for table in tables if table["fallback"]]
    guessed = sum("guessed_pages" in unit for unit in units)
    longest = max(len(unit["text"]) for unit in units if unit["type"] == "clause")

    lines = [f"{book} {kind}: {count}" for (book, kind), count in sorted(kinds.items())]
    lines.append(f"tables without a caption: {without_caption} of {len(tables)}")
    lines.append(f"tables that fell back to one text cell: {', '.join(without_rows)}")
    lines.append(f"units with a guessed printed page (no footer on that page): {guessed}")
    lines.append(f"longest clause (chars): {longest}")
    return lines


def check_known_facts(units: list[dict]) -> None:
    """Facts read by eye on the real pages. If one is missing, the parser is broken."""
    part_1 = [unit for unit in units if unit["book"] == "part1"]
    clauses = {unit["clause"]: unit for unit in part_1 if unit["type"] == "clause"}
    tables = {unit["table_no"]: unit for unit in part_1 if unit["type"] == "table"}

    clause = clauses["1.4.5.1"]
    assert "Corrected TPI" in clause["text"], clause
    assert 50 in clause["pdf_pages"] and 26 in clause["printed_pages"], clause
    assert "3.9.6" in clauses

    table = tables["1.10"]
    assert table["pdf_pages"] == [50] and not table["fallback"], table
    assert table["rows"][0][:3] == ["Roof", "2.33", "100"], table

    for unit in units:
        for box in unit["boxes"]:
            assert all(0 <= box[corner] <= 1 for corner in ("x0", "y0", "x1", "y1")), unit
    logger.info("known facts found")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    units = []
    for book in BOOK_NAMES:
        units += BookParser(book).parse()
    check_known_facts(units)

    UNITS_FILE.parent.mkdir(exist_ok=True)
    with open(UNITS_FILE, "w", encoding="utf-8") as file:
        for unit in units:
            file.write(json.dumps(unit, ensure_ascii=False) + "\n")
    stats = "\n".join(describe(units))
    STATS_FILE.write_text(stats, encoding="utf-8", newline="\n")
    logger.info(stats)


if __name__ == "__main__":
    main()
