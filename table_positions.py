"""Finds where every table row is printed on the scanned page, so the page can mark one row.

  python table_positions.py      (about a minute; needs ocr_out/, parsed/units.jsonl and the PDFs)

Output: index/table_positions.json   {unit id: {page, header, rows, columns}}
  page     PDF page
  tilt     how much lower a line is per page width to the right; bands turn about the table's centre
  header   [top, bottom] of the column headings, or null
  rows     [top, bottom] for each row of the unit's "rows", or null where it is not certain
  mixed    rows whose cells the OCR took from different printed lines: their text cannot be trusted
  columns  [left, right] for each column, or null
All as fractions of the page, like the highlight boxes.

The OCR's cell boxes are right on most pages but drift by up to a quarter of a row on some dense
tables, so each row is moved onto its own printed ink. A mark on the wrong row is worse than no
mark: a table whose rows do not come out in order gets none, and the page marks the whole table."""

import json
import logging
import statistics
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pypdfium2

from config_loader import PROJECT_DIR

BOOKS = ("part1", "part2", "part3")
OUTPUT_FILE = PROJECT_DIR / "index" / "table_positions.json"
IMAGE_HEIGHT_PX = 1800
DARK = 140  # grey level below which a pixel is ink
WORKERS = 6
SEARCH_PX = 14  # how far a row may be moved: less than one row of the densest table (22 px)
logger = logging.getLogger(__name__)


def page_ink(document: pypdfium2.PdfDocument, page: int) -> np.ndarray:
    pdf_page = document[page - 1]
    bitmap = pdf_page.render(scale=IMAGE_HEIGHT_PX / pdf_page.get_height())
    return np.asarray(bitmap.to_pil().convert("L")) < DARK


def cell_box(cell: dict, size: dict) -> tuple[float, float, float, float]:
    """left, top, right, bottom as fractions of the page. Cell boxes are measured from the top left."""
    box = cell["bbox"]
    return box["l"] / size["width"], box["t"] / size["height"], box["r"] / size["width"], box["b"] / size["height"]


def ink_shift(ink: np.ndarray, box: tuple[float, float, float, float]) -> float | None:
    """How far (fraction of the page) the printed line nearest this one-line cell is from the box."""
    height, width = ink.shape
    left, right = int(box[0] * width), int(box[2] * width)
    middle = (box[1] + box[3]) / 2 * height
    top = max(0, int(middle) - 45)
    if right - left < 6 or (box[3] - box[1]) * height > 45:
        return None
    share = ink[top : int(middle) + 45, left:right].mean(axis=1)
    is_text = np.concatenate([[False], (share > 0.03) & (share < 0.8), [False]])  # above 0.8 is a ruled line
    edges = np.flatnonzero(np.diff(is_text.astype(int)))
    lines = [
        (start + end) / 2 + top for start, end in zip(edges[::2], edges[1::2], strict=True) if 7 <= end - start <= 34
    ]
    if not lines:
        return None
    shift = min((line - middle for line in lines), key=abs)
    return shift / height if abs(shift) <= SEARCH_PX else None


def measure_tilt(ink: np.ndarray, rows: list[list[tuple]]) -> float:
    """How much lower (fraction of the page height) a line is per page width to the right. Some pages
    were scanned slightly crooked, enough for a straight mark to end up on the next row."""
    slopes = []
    for boxes in rows:
        printed = [
            ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2 + shift)
            for box in boxes
            if (shift := ink_shift(ink, box)) is not None
        ]
        if len(printed) >= 2:
            (left_x, left_y), (right_x, right_y) = min(printed), max(printed)
            if right_x - left_x > 0.2:
                slopes.append((right_y - left_y) / (right_x - left_x))
    return statistics.median(slopes) if len(slopes) >= 3 else 0


def level(box: tuple, tilt: float, centre: float) -> tuple:
    """The box as it would be on a straight page, turned about the table's centre."""
    drop = tilt * ((box[0] + box[2]) / 2 - centre)
    return box[0], box[1] - drop, box[2], box[3] - drop


def snapped_row(ink: np.ndarray, boxes: list[tuple], tilt: float, centre: float) -> dict:
    """A row's extent after moving it onto its ink. "Typical" edges are the median cell's: one badly
    drawn box often spills into the next row, and must not decide where this row ends."""
    printed = [(box, shift) for box in boxes if (shift := ink_shift(ink, box)) is not None]
    shift = statistics.median(shift for _, shift in printed) if printed else 0
    levelled = [(level(box, tilt, centre), shift) for box, shift in printed]
    boxes = [level(box, tilt, centre) for box in boxes]
    tops, bottoms = [box[1] + shift for box in boxes], [box[3] + shift for box in boxes]
    return {
        "band": [min(tops), max(bottoms)],
        "typical_top": statistics.median(tops),
        "typical_bottom": statistics.median(bottoms),
        "lines": [((box[1] + box[3]) / 2 + own_shift, box[3] - box[1]) for box, own_shift in levelled],
    }


def find_mixed_rows(rows: dict[int, dict]) -> list[int]:
    """Rows whose cells are printed on different lines. On crooked pages the OCR sometimes took one
    cell from the row above, so the row's text pairs a name with another row's value."""
    ordered = sorted(rows)
    middles = [(rows[row]["typical_top"] + rows[row]["typical_bottom"]) / 2 for row in ordered]
    gaps = [below - above for above, below in zip(middles, middles[1:], strict=False) if below > above]
    heights = [height for row in rows.values() for _, height in row["lines"]]
    if not gaps or not heights:
        return []
    row_gap, one_line = statistics.median(gaps), 1.4 * statistics.median(heights)
    mixed = []
    for row in ordered:
        lines = [middle for middle, height in rows[row]["lines"] if height <= one_line]
        if len(lines) >= 2 and max(lines) - min(lines) > 0.6 * row_gap:
            mixed.append(row)
    return mixed


def separate_rows(rows: dict[int, dict]) -> dict[int, list]:
    """The [top, bottom] of each row. Where two rows overlap, the border goes between their typical
    edges; two rows that still collide are left out, because either could be marked wrongly. If more
    than a fifth collide, the table was misread and none of its rows is trusted."""
    ordered, unsafe = sorted(rows), set()
    for upper, lower in zip(ordered, ordered[1:], strict=False):
        first, second = rows[upper], rows[lower]
        if second["band"][0] >= first["band"][1]:
            continue
        border = (first["typical_bottom"] + second["typical_top"]) / 2
        first_middle = (first["typical_top"] + first["typical_bottom"]) / 2
        second_middle = (second["typical_top"] + second["typical_bottom"]) / 2
        if first_middle < border < second_middle:
            first["band"][1] = second["band"][0] = border
        else:
            unsafe |= {upper, lower}
    if len(unsafe) > len(rows) / 5:
        return {}
    return {row: rows[row]["band"] for row in ordered if row not in unsafe}


def table_centre(unit: dict) -> float:
    return (unit["boxes"][0]["x0"] + unit["boxes"][0]["x1"]) / 2


def locate_rows(table: dict, size: dict, ink: np.ndarray, row_count: int, centre: float) -> dict:
    cells = [cell for cell in table["data"]["table_cells"] if cell.get("bbox") and cell["text"].strip()]
    by_row, by_column = defaultdict(list), defaultdict(list)
    for cell in cells:
        if cell["row_span"] == 1:
            by_row[cell["start_row_offset_idx"]].append(cell_box(cell, size))
        if cell["col_span"] == 1:
            by_column[cell["start_col_offset_idx"]].append(cell_box(cell, size))

    tilt = measure_tilt(ink, list(by_row.values()))
    rows = {row: snapped_row(ink, boxes, tilt, centre) for row, boxes in by_row.items()}
    mixed = find_mixed_rows(rows)
    bands = separate_rows(rows)

    if not bands:
        return {}
    header_rows = table["data"]["num_rows"] - row_count
    header = [bands[row] for row in range(header_rows) if row in bands]
    columns = [
        [min(box[0] for box in by_column[c]), max(box[2] for box in by_column[c])] if c in by_column else None
        for c in range(table["data"]["num_cols"])
    ]
    rounded = lambda band: band and [round(value, 4) for value in band]  # noqa: E731
    return {
        "tilt": round(tilt, 4),
        "header": rounded([header[0][0], header[-1][1]] if header else None),
        "rows": [
            None if row in mixed else rounded(bands.get(row)) for row in range(header_rows, table["data"]["num_rows"])
        ],
        "mixed": [row - header_rows for row in mixed if row >= header_rows],
        "columns": [rounded(column) for column in columns],
    }


def locate_batch(path: Path) -> dict:
    """Rows of every table in one OCR batch (50 pages)."""
    book = path.parent.name
    with open(PROJECT_DIR / "parsed" / "units.jsonl", encoding="utf-8") as file:
        units = [json.loads(line) for line in file]
    units_on_page = defaultdict(list)
    for unit in units:
        if unit["type"] == "table" and unit["book"] == book:
            units_on_page[unit["pdf_pages"][0]].append(unit)

    document = pypdfium2.PdfDocument(PROJECT_DIR / f"Indian railway cilivil engg part {book[-1]}.pdf")
    found = {}
    ocr = json.loads(path.read_text(encoding="utf-8"))
    for table in ocr["tables"]:
        page, box = table["prov"][0]["page_no"], table["prov"][0]["bbox"]
        size = ocr["pages"][str(page)]["size"]
        left, top = box["l"] / size["width"], 1 - box["t"] / size["height"]  # table boxes: from the bottom left
        unit = next(
            (
                u
                for u in units_on_page[page]
                if abs(u["boxes"][0]["x0"] - left) < 0.002 and abs(u["boxes"][0]["y0"] - top) < 0.002
            ),
            None,
        )
        if unit is None or unit["fallback"] or len(table["prov"]) > 1:
            continue
        position = locate_rows(table, size, page_ink(document, page), len(unit["rows"]), table_centre(unit))
        if position:
            found[unit["id"]] = {"page": page, **position}
    return found


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    positions = {}
    batches = [path for book in BOOKS for path in sorted((PROJECT_DIR / "ocr_out" / book).glob("p*.json"))]
    with ProcessPoolExecutor(WORKERS) as pool:
        for found in pool.map(locate_batch, batches):
            positions |= found
    OUTPUT_FILE.write_text(json.dumps(positions, separators=(",", ":")), encoding="utf-8")
    rows = [row for position in positions.values() for row in position["rows"]]
    mixed = [len(position["mixed"]) for position in positions.values()]
    logger.info("%d rows in %d tables mix cells from different lines", sum(mixed), sum(map(bool, mixed)))
    logger.info("%d tables, %d of their %d rows located", len(positions), sum(map(bool, rows)), len(rows))


if __name__ == "__main__":
    main()
