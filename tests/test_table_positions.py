"""Rows marked on the scan sit where the table is, in order. Needs parsed/ and index/, no LLM.

  python tests/test_table_positions.py"""

import json
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))
from evidence import load_table_positions  # noqa: E402

with open(PROJECT_DIR / "parsed/units.jsonl", encoding="utf-8") as file:
    units = {unit["id"]: unit for unit in map(json.loads, file) if unit["type"] == "table"}
positions = load_table_positions()

for table_id, position in positions.items():
    unit = units[table_id]
    assert len(position["rows"]) == len(unit["rows"]), table_id
    assert any(box["page"] == position["page"] for box in unit["boxes"]), table_id
    bands = [band for band in position["rows"] if band]
    assert all(top < bottom for top, bottom in bands), table_id
    assert all(above[0] < below[0] for above, below in zip(bands, bands[1:], strict=False)), table_id

# The row checked by eye on the scan: 72.0 X 72.0 X 4.8 on printed page 1233
top, bottom = positions["part1-t06533"]["rows"][33]
assert 0.56 < top < bottom < 0.60
print(f"PASS: rows of {len(positions)} tables are in order and on their page")
