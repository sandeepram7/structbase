"""Turns Docling's OCR output into search units: clauses, tables and figure captions.

  python parse.py      (about 25 seconds; needs the docling environment)

Input : ocr_out/partN/pXXXX-YYYY.json  (from ocr_all.py)
Output: parsed/units.jsonl              one JSON object per unit
        parsed/stats.txt                counts and weak spots, for the README

Every unit carries its book, clause number, PDF page(s), printed page(s), and highlight boxes as
fractions of the page (x0, y0, x1, y1 from the top left), so the web page can draw them on a page
image of any size."""

import json
import logging
import re
from collections import Counter

from docling_core.types.doc import DoclingDocument

from config_loader import PROJECT_DIR, load_config

CONFIG = load_config()
OCR_DIR = PROJECT_DIR / "ocr_out"
OUTPUT_DIR = PROJECT_DIR / "parsed"
BOOKS = ("part1", "part2", "part3")
logger = logging.getLogger(__name__)

# "1.4.5.1 Correction factors..." but not "1.25 cm plaster": a capital letter or "(" must follow the number
CLAUSE_START = re.compile(r"^\W{0,2}(\d{1,2}(?:\.\d{1,3}){1,5})\.?\s+([A-Z(].*)", re.DOTALL)
APPENDIX_START = re.compile(r"^\W{0,2}(Appendix\s+\d+(?:\.\d+)*(?:/\d+)?)\s*(.*)", re.DOTALL | re.IGNORECASE)
CHAPTER_HEADER = re.compile(r"Ch\W{0,3}(\d{1,2})\s*:\s*(.+?)\W*$")
# Some headers were scanned badly ("I.'inl n uil non ngs"): only a real section name is accepted
SECTION_HEADER = re.compile(r"\W{0,2}\d{1,2}\.\d{1,2}\s+[A-Z]")
TABLE_NUMBER = re.compile(r"Table\s+(\d{1,2}\.\d{1,3})", re.IGNORECASE)
FIGURE_NUMBER = re.compile(r"Fig(?:ure|\.)?\s+(\d{1,2}\.\d{1,3})", re.IGNORECASE)
IS_CODE = re.compile(r"\bIS\s*[:\-]?\s*\d{3,5}(?:\s*\(\s*Part\s*[\w.]+\s*\))?")


def page_box(doc: DoclingDocument, provenance) -> dict:
    """Docling's box in PDF points -> fractions of the page, measured from the top left."""
    size = doc.pages[provenance.page_no].size
    box = provenance.bbox.to_top_left_origin(page_height=size.height)
    return {
        "page": provenance.page_no,
        "x0": round(box.l / size.width, 4),
        "y0": round(box.t / size.height, 4),
        "x1": round(box.r / size.width, 4),
        "y1": round(box.b / size.height, 4),
    }


def find_references(text: str) -> list[str]:
    """The IS codes, tables and figures a unit mentions, kept for the audit trail."""
    is_codes = {re.sub(r"\s+", " ", code) for code in IS_CODE.findall(text)}
    tables = {f"Table {number}" for number in TABLE_NUMBER.findall(text)}
    figures = {f"Figure {number}" for number in FIGURE_NUMBER.findall(text)}
    return sorted(is_codes | tables | figures)


def number_in(pattern: re.Pattern, text: str) -> str | None:
    match = pattern.search(text)
    return match.group(1) if match else None


def make_unit(kind: str, book: str, unit_number: int, **fields) -> dict:
    return {
        "id": f"{book}-{kind[0]}{unit_number:05d}",
        "type": kind,
        "book": book,
        "clause": None,
        "title": "",
        "text": "",
        "chapter": None,
        "section": None,
        "pdf_pages": [],
        "printed_pages": [],
        "boxes": [],
        **fields,
    }


def add_positions(unit: dict, doc: DoclingDocument, item) -> None:
    for provenance in item.prov:
        unit["boxes"].append(page_box(doc, provenance))
        if provenance.page_no not in unit["pdf_pages"]:
            unit["pdf_pages"].append(provenance.page_no)


class BookParser:
    """Walks one book's OCR output in reading order and groups the fragments into units.

    It remembers where it is as it goes: the clause being filled, the chapter and section from the
    page headers, and the printed page numbers from the page footers."""

    def __init__(self, book: str):
        self.book = book
        self.units = []
        self.unit_count = 0
        self.clause = None  # the clause unit currently being filled
        self.chapter = (None, None)  # (number, name) from the "Ch. 1: ..." page header
        self.section = None  # from the odd page header, carried over even pages
        self.printed_page_by_pdf_page = {}

    def parse(self) -> list[dict]:
        for path in sorted((OCR_DIR / self.book).glob("p*.json")):
            doc = DoclingDocument.load_from_json(path)
            sections, chapters = self._read_page_headers_and_footers(doc)
            # captions are kept with their table or picture, not as loose text
            owned_captions = {caption.cref for item in (*doc.tables, *doc.pictures) for caption in item.captions}
            for item, _level in doc.iterate_items():
                if item.label.value == "caption" and item.self_ref in owned_captions:
                    continue
                self._follow_page(item, sections, chapters)
                if item.label.value == "table":
                    self._add_table(doc, item)
                elif item.label.value == "picture":
                    self._add_figure(doc, item)
                else:
                    self._add_text(doc, item)
        self._close_clause()
        self._drop_misread_page_numbers()
        self._fill_printed_pages()
        return self.units

    def _read_page_headers_and_footers(self, doc: DoclingDocument) -> tuple[dict, dict]:
        """Headers and footers are not content, but the footer holds the printed page number and
        the headers name the chapter and section."""
        sections, chapters = {}, {}
        for text in doc.texts:
            if not text.prov:
                continue
            page = text.prov[0].page_no
            if text.label.value == "page_footer" and text.text.strip().isdigit():
                self.printed_page_by_pdf_page[page] = int(text.text.strip())
            elif text.label.value == "page_header":
                chapter = CHAPTER_HEADER.search(text.text)
                if chapter:
                    chapters[page] = (int(chapter.group(1)), chapter.group(2).strip())
                elif SECTION_HEADER.match(text.text):
                    sections[page] = text.text.strip(" .")
        return sections, chapters

    def _follow_page(self, item, sections: dict, chapters: dict) -> None:
        page = item.prov[0].page_no if item.prov else None
        if page in chapters:  # even pages carry "Ch. N: ..." in the header
            self.chapter = chapters[page]
        self.section = sections.get(page, self.section)

    def _next_unit_number(self) -> int:
        self.unit_count += 1
        return self.unit_count

    def _current_clause_number(self) -> str | None:
        return self.clause["clause"] if self.clause else None

    def _add_table(self, doc: DoclingDocument, item) -> None:
        caption = item.caption_text(doc)
        table = item.export_to_dataframe(doc)
        unit = make_unit(
            "table",
            self.book,
            self._next_unit_number(),
            title=caption,
            chapter=self.chapter[0],
            section=self.section,
            clause=self._current_clause_number(),
            table_no=number_in(TABLE_NUMBER, caption),
            fallback=item.data.num_rows * item.data.num_cols <= 1,  # Docling could not find the rows
            # lists, not dicts: OCR'd headers repeat ("Min.", "Max." under two groups)
            columns=[str(column) for column in table.columns],
            rows=table.astype(str).values.tolist(),
        )
        unit["text"] = f"{caption}\n{item.export_to_markdown(doc)}".strip()
        unit["context"] = self.clause["title"] if self.clause else ""
        unit["refs"] = find_references(unit["text"])
        add_positions(unit, doc, item)
        self.units.append(unit)

    def _add_figure(self, doc: DoclingDocument, item) -> None:
        """The drawing itself is skipped (the brief says to skip drawings); its caption stays searchable."""
        caption = item.caption_text(doc)
        if not caption:
            return
        unit = make_unit(
            "figure",
            self.book,
            self._next_unit_number(),
            title=caption,
            text=caption,
            chapter=self.chapter[0],
            section=self.section,
            clause=self._current_clause_number(),
            figure_no=number_in(FIGURE_NUMBER, caption),
        )
        unit["refs"] = find_references(caption)
        add_positions(unit, doc, item)
        self.units.append(unit)

    def _add_text(self, doc: DoclingDocument, item) -> None:
        line = self._line_text(item)
        if not line:
            return

        clause_start = CLAUSE_START.match(line)
        start = clause_start or APPENDIX_START.match(line)
        # A clause number must belong to the current chapter or the next one (a chapter's opening
        # pages have no "Ch." header yet). This stops "2.5 Kg" in chapter 6 from starting clause 2.5.
        if clause_start and self.chapter[0]:
            clause_chapter = int(clause_start.group(1).split(".")[0])
            if clause_chapter == self.chapter[0] + 1:
                self.chapter = (clause_chapter, None)
            elif clause_chapter != self.chapter[0]:
                start = None

        if start:
            self._close_clause()
            title = re.split(r"[:.]\s", start.group(2), maxsplit=1)[0][:120]
            self.clause = make_unit(
                "clause",
                self.book,
                self._next_unit_number(),
                clause=start.group(1),
                title=title,
                chapter=self.chapter[0],
                section=self.section,
            )
        elif self.clause is None:  # text before the first clause of the book (preface, contents)
            self.clause = make_unit(
                "clause", self.book, self._next_unit_number(), title="(front matter)", chapter=self.chapter[0]
            )
        elif len(self.clause["text"]) + len(line) > CONFIG["max_clause_chars"]:  # a long appendix: split it
            self._close_clause()
            previous = self.clause
            self.clause = make_unit(
                "clause",
                self.book,
                self._next_unit_number(),
                clause=previous["clause"],
                title=previous["title"],
                chapter=previous["chapter"],
                section=self.section,
                part=previous.get("part", 1) + 1,
            )
        self.clause["text"] += line + "\n"
        add_positions(self.clause, doc, item)

    @staticmethod
    def _line_text(item) -> str:
        """The text of a fragment, keeping list labels like "1.4.5.3", "i)" and "(a)" but not bullets."""
        text = getattr(item, "text", "").strip()
        if item.label.value == "formula":
            text = f"$${text}$$" if text else getattr(item, "orig", "").strip()
        # Docling sometimes moves a clause number out of the text into a separate "marker" field
        marker = getattr(item, "marker", "") or ""
        if marker.strip("-•·* "):
            return f"{marker} {text}".strip()
        return text

    def _close_clause(self) -> None:
        if self.clause and self.clause["text"].strip():
            self.clause["refs"] = find_references(self.clause["text"])
            self.units.append(self.clause)

    def _drop_misread_page_numbers(self) -> None:
        """A footer whose offset (printed - pdf) disagrees with both neighbours, while they agree
        with each other, is an OCR misread ("66" for "70"): that page is treated as having no footer."""
        printed = self.printed_page_by_pdf_page
        pages = sorted(printed)
        offset = {page: printed[page] - page for page in pages}
        for before, page, after in zip(pages, pages[1:], pages[2:], strict=False):  # each page with its two neighbours
            if offset[before] == offset[after] != offset[page]:
                del printed[page]

    def _fill_printed_pages(self) -> None:
        """Pages with no footer (chapter openers, full page figures) take the nearest footer's
        number plus the page distance. guessed_pages lists them, so the README can say so."""
        printed = self.printed_page_by_pdf_page
        for unit in self.units:
            for page in unit["pdf_pages"]:
                if page in printed:
                    unit["printed_pages"].append(printed[page])
                else:
                    nearest = min(printed, key=lambda footer_page: abs(footer_page - page))
                    unit["printed_pages"].append(printed[nearest] + page - nearest)
                    unit.setdefault("guessed_pages", []).append(page)


def describe(units: list[dict]) -> list[str]:
    """Counts and weak spots, written to parsed/stats.txt."""
    kinds = Counter((unit["book"], unit["type"]) for unit in units)
    tables = [unit for unit in units if unit["type"] == "table"]
    lines = [f"{book} {kind}: {count}" for (book, kind), count in sorted(kinds.items())]
    lines += [
        f"tables without a caption: {sum(not table['title'] for table in tables)} of {len(tables)}",
        "tables that fell back to one text cell: "
        + ", ".join(f"{table['book']} p{table['pdf_pages'][0]}" for table in tables if table["fallback"]),
        f"units with a guessed printed page (no footer on that page): {sum('guessed_pages' in unit for unit in units)}",
        f"longest clause (chars): {max(len(unit['text']) for unit in units if unit['type'] == 'clause')}",
    ]
    return lines


def run_spot_checks(units: list[dict]) -> None:
    """Facts read by eye on the real pages during the OCR test."""
    clauses = {(unit["book"], unit["clause"]): unit for unit in units if unit["type"] == "clause"}
    tpi = clauses[("part1", "1.4.5.1")]
    assert "Corrected TPI" in tpi["text"] and 50 in tpi["pdf_pages"] and 26 in tpi["printed_pages"], tpi
    table = next(u for u in units if u["type"] == "table" and u.get("table_no") == "1.10" and u["book"] == "part1")
    assert table["pdf_pages"] == [50] and not table["fallback"] and table["rows"][0][:3] == ["Roof", "2.33", "100"]
    assert "3.9.6" in {unit["clause"] for unit in units if unit["book"] == "part1"}
    assert all(0 <= box[corner] <= 1 for unit in units for box in unit["boxes"] for corner in ("x0", "y0", "x1", "y1"))
    logger.info("spot checks passed")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    OUTPUT_DIR.mkdir(exist_ok=True)
    units = []
    for book in BOOKS:
        units += BookParser(book).parse()
    with open(OUTPUT_DIR / "units.jsonl", "w", encoding="utf-8") as file:
        for unit in units:
            file.write(json.dumps(unit, ensure_ascii=False) + "\n")
    stats = describe(units)
    (OUTPUT_DIR / "stats.txt").write_text("\n".join(stats), encoding="utf-8")
    logger.info("\n".join(stats))
    run_spot_checks(units)


if __name__ == "__main__":
    main()
