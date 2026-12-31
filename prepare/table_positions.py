"""Step 4: finds where every table row is printed on its page, so that one row can be marked.

  python -m prepare.table_positions      (about a minute)

Output: index/table_positions.json, one entry per table, with all places as fractions of the page:
  page     the PDF page
  tilt     how much lower a line is per page width to the right, because some pages were scanned crooked
  header   [top, bottom] of the column headings, or null
  rows     [top, bottom] of each row, or null where it is not certain
  mixed    rows whose cells the OCR read from different printed lines, so their text can be wrong
  columns  [left, right] of each column, or null

The OCR's boxes can be off by a quarter of a row, so each row is moved onto its own printed ink. A mark
on the wrong row is worse than no mark, so rows that are not certain are left out."""

import json
import logging
import statistics
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pypdfium2

from shared.books import BOOK_NAMES, OCR_DIR, TABLE_POSITIONS_FILE, UNITS_FILE, get_pdf_path

WORKERS = 6
SAME_PLACE = 0.002  # two boxes this close are the same table
logger = logging.getLogger(__name__)

# In pixels of a page drawn at this height
IMAGE_HEIGHT = 1800
DARK = 140  # a pixel darker than this is ink
FURTHEST_SHIFT = 14  # less than one row of the densest table, so a row cannot move onto the next one
SEARCH_DISTANCE = 45
TALLEST_CELL = 45  # a taller cell has more than one line
NARROWEST_CELL = 6
LINE_HEIGHTS = range(7, 35)


@dataclass
class Box:
    left: float
    top: float
    right: float
    bottom: float

    @property
    def centre(self) -> float:
        return (self.left + self.right) / 2

    @property
    def middle(self) -> float:
        return (self.top + self.bottom) / 2

    @property
    def height(self) -> float:
        return self.bottom - self.top

    def move_down(self, distance: float) -> "Box":
        return Box(self.left, self.top + distance, self.right, self.bottom + distance)


@dataclass
class Row:
    """One row after it was moved onto its ink. The typical edges are those of its median cell: one badly
    drawn box must not decide where the row ends."""

    top: float
    bottom: float
    typical_top: float
    typical_bottom: float
    printed_lines: list[tuple[float, float]]  # middle and height of each cell whose ink was found

    @property
    def typical_middle(self) -> float:
        return (self.typical_top + self.typical_bottom) / 2


class PageInk:
    """Where a page is dark. It finds the printed line that belongs to a box."""

    def __init__(self, document: pypdfium2.PdfDocument, page: int):
        pdf_page = document[page - 1]
        bitmap = pdf_page.render(scale=IMAGE_HEIGHT / pdf_page.get_height())
        self.is_dark = np.asarray(bitmap.to_pil().convert("L")) < DARK
        self.height, self.width = self.is_dark.shape

    def find_shift(self, cell: Box) -> float | None:
        """How far the nearest printed line is from a cell with one line. None when there is none near."""
        left, right = int(cell.left * self.width), int(cell.right * self.width)
        if right - left < NARROWEST_CELL or cell.height * self.height > TALLEST_CELL:
            return None

        middle = cell.middle * self.height
        lines = self._find_lines(left, right, around=middle)
        if not lines:
            return None
        shift = min((line - middle for line in lines), key=abs)
        return shift / self.height if abs(shift) <= FURTHEST_SHIFT else None

    def _find_lines(self, left: int, right: int, around: float) -> list[float]:
        """The middles of the printed lines in this strip of the page."""
        top = max(0, int(around) - SEARCH_DISTANCE)
        strip = self.is_dark[top : int(around) + SEARCH_DISTANCE, left:right]
        dark_share = strip.mean(axis=1)

        # Under 3% is empty paper. Over 80% is a ruled line, not text
        has_text = (dark_share > 0.03) & (dark_share < 0.8)
        padded = np.concatenate([[False], has_text, [False]]).astype(int)
        edges = np.flatnonzero(np.diff(padded))
        starts, ends = edges[::2], edges[1::2]
        return [(start + end) / 2 + top for start, end in zip(starts, ends, strict=True) if end - start in LINE_HEIGHTS]


class TableLocator:
    """Finds the rows of one table on its page."""

    def __init__(self, ocr_table: dict, page_size: dict, ink: PageInk, unit: dict):
        self.data = ocr_table["data"]
        self.ink = ink
        self.row_count = len(unit["rows"])
        self.centre = (unit["boxes"][0]["x0"] + unit["boxes"][0]["x1"]) / 2

        self.cells_by_row, self.cells_by_column = defaultdict(list), defaultdict(list)
        for cell in self.data["table_cells"]:
            if not cell.get("bbox") or not cell["text"].strip():
                continue
            if cell["row_span"] == 1:
                self.cells_by_row[cell["start_row_offset_idx"]].append(make_box(cell, page_size))
            if cell["col_span"] == 1:
                self.cells_by_column[cell["start_col_offset_idx"]].append(make_box(cell, page_size))

    def locate(self) -> dict | None:
        tilt = self._measure_tilt()
        rows = {number: self._place_row(cells, tilt) for number, cells in self.cells_by_row.items()}
        mixed = find_mixed_rows(rows)
        bands = separate_rows(rows)
        if not bands:
            return None

        # The OCR counts the headings as rows, and the unit does not
        first_row, end = self.data["num_rows"] - self.row_count, self.data["num_rows"]
        headings = [bands[number] for number in range(first_row) if number in bands]
        return {
            "tilt": round(tilt, 4),
            "header": round_all([headings[0][0], headings[-1][1]]) if headings else None,
            "rows": [None if number in mixed else round_all(bands.get(number)) for number in range(first_row, end)],
            "mixed": [number - first_row for number in mixed if number >= first_row],
            "columns": [self._find_column(number) for number in range(self.data["num_cols"])],
        }

    def _measure_tilt(self) -> float:
        """The typical slope of the rows, measured from the first to the last printed cell of each."""
        slopes = []
        for cells in self.cells_by_row.values():
            printed = []
            for cell in cells:
                shift = self.ink.find_shift(cell)
                if shift is not None:
                    printed.append((cell.centre, cell.middle + shift))
            if len(printed) < 2:
                continue
            (left_x, left_y), (right_x, right_y) = min(printed), max(printed)
            if right_x - left_x > 0.2:  # over a shorter distance, one pixel changes the slope too much
                slopes.append((right_y - left_y) / (right_x - left_x))
        return statistics.median(slopes) if len(slopes) >= 3 else 0

    def _place_row(self, cells: list[Box], tilt: float) -> Row:
        shifts = [self.ink.find_shift(cell) for cell in cells]
        found_shifts = [shift for shift in shifts if shift is not None]
        row_shift = statistics.median(found_shifts) if found_shifts else 0

        straight = [self._straighten(cell, tilt) for cell in cells]
        tops = [cell.top + row_shift for cell in straight]
        bottoms = [cell.bottom + row_shift for cell in straight]
        return Row(
            top=min(tops),
            bottom=max(bottoms),
            typical_top=statistics.median(tops),
            typical_bottom=statistics.median(bottoms),
            printed_lines=[
                (cell.middle + shift, cell.height)
                for cell, shift in zip(straight, shifts, strict=True)
                if shift is not None
            ],
        )

    def _straighten(self, cell: Box, tilt: float) -> Box:
        """The cell as it would be on a straight page, turned about the centre of the table."""
        return cell.move_down(-tilt * (cell.centre - self.centre))

    def _find_column(self, number: int) -> list[float] | None:
        cells = self.cells_by_column.get(number)
        if not cells:
            return None
        return round_all([min(cell.left for cell in cells), max(cell.right for cell in cells)])


def find_mixed_rows(rows: dict[int, Row]) -> list[int]:
    """Rows whose cells are printed on different lines. On crooked pages the OCR sometimes took a cell
    from the line above, so the text pairs a name with the value of another row."""
    numbers = sorted(rows)
    middles = [rows[number].typical_middle for number in numbers]
    distances = [below - above for above, below in zip(middles, middles[1:], strict=False) if below > above]
    heights = [height for row in rows.values() for _, height in row.printed_lines]
    if not distances or not heights:
        return []

    row_distance = statistics.median(distances)
    tallest_line = 1.4 * statistics.median(heights)
    mixed = []
    for number in numbers:
        lines = [middle for middle, height in rows[number].printed_lines if height <= tallest_line]
        if len(lines) >= 2 and max(lines) - min(lines) > 0.6 * row_distance:
            mixed.append(number)
    return mixed


def separate_rows(rows: dict[int, Row]) -> dict[int, list[float]]:
    """[top, bottom] of each row, without overlaps. Two rows that cannot be told apart are both left out.
    When that happens to more than a fifth of them, the whole table was misread."""
    bands = {number: [rows[number].top, rows[number].bottom] for number in sorted(rows)}
    numbers = list(bands)

    unsafe = set()
    for upper, lower in zip(numbers, numbers[1:], strict=False):
        if bands[lower][0] >= bands[upper][1]:
            continue
        border = (rows[upper].typical_bottom + rows[lower].typical_top) / 2
        if rows[upper].typical_middle < border < rows[lower].typical_middle:
            bands[upper][1] = bands[lower][0] = border
        else:
            unsafe |= {upper, lower}

    if len(unsafe) > len(rows) / 5:
        return {}
    return {number: band for number, band in bands.items() if number not in unsafe}


def make_box(cell: dict, page_size: dict) -> Box:
    """A cell of the OCR output, in fractions of the page from its top left corner."""
    box, width, height = cell["bbox"], page_size["width"], page_size["height"]
    return Box(box["l"] / width, box["t"] / height, box["r"] / width, box["b"] / height)


def round_all(values: list[float] | None) -> list[float] | None:
    return [round(value, 4) for value in values] if values else None


# ---------- Going through the books ----------


def locate_batch(path: Path) -> dict:
    """The positions of every table in one file of OCR output. Runs in a process of its own."""
    book = path.parent.name
    tables_by_page = load_tables_by_page(book)
    document = pypdfium2.PdfDocument(get_pdf_path(book))
    ocr = json.loads(path.read_text(encoding="utf-8"))

    positions = {}
    for ocr_table in ocr["tables"]:
        page = ocr_table["prov"][0]["page_no"]
        page_size = ocr["pages"][str(page)]["size"]
        unit = find_unit(ocr_table, page_size, tables_by_page[page])
        runs_over_two_pages = len(ocr_table["prov"]) > 1
        if unit is None or unit["fallback"] or runs_over_two_pages:
            continue

        position = TableLocator(ocr_table, page_size, PageInk(document, page), unit).locate()
        if position:
            positions[unit["id"]] = {"page": page, **position}
    return positions


def load_tables_by_page(book: str) -> dict[int, list[dict]]:
    tables = defaultdict(list)
    with open(UNITS_FILE, encoding="utf-8") as file:
        for line in file:
            unit = json.loads(line)
            if unit["type"] == "table" and unit["book"] == book:
                tables[unit["pdf_pages"][0]].append(unit)
    return tables


def find_unit(ocr_table: dict, page_size: dict, units: list[dict]) -> dict | None:
    """The unit made from this OCR table: the one with the same top left corner."""
    box = ocr_table["prov"][0]["bbox"]
    left = box["l"] / page_size["width"]
    top = 1 - box["t"] / page_size["height"]  # the box of a whole table is measured from the bottom
    for unit in units:
        corner = unit["boxes"][0]
        if abs(corner["x0"] - left) < SAME_PLACE and abs(corner["y0"] - top) < SAME_PLACE:
            return unit
    return None


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    files = [path for book in BOOK_NAMES for path in sorted((OCR_DIR / book).glob("p*.json"))]

    positions = {}
    with ProcessPoolExecutor(WORKERS) as pool:
        for found in pool.map(locate_batch, files):
            positions |= found
    TABLE_POSITIONS_FILE.write_text(json.dumps(positions, separators=(",", ":")), encoding="utf-8")

    rows = [row for position in positions.values() for row in position["rows"]]
    located = [row for row in rows if row]
    mixed = [row for position in positions.values() for row in position["mixed"]]
    logger.info("%d tables, %d of their %d rows located", len(positions), len(located), len(rows))
    logger.info("%d rows mix cells from different lines", len(mixed))


if __name__ == "__main__":
    main()
