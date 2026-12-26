"""Feedback goes to its own file, and the answers file is left alone.

python tests/test_events.py"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from audit_log import AuditLog  # noqa: E402

with tempfile.TemporaryDirectory() as folder:
    log = AuditLog(Path(folder) / "audit.jsonl", "any model")
    log.record_event({"kind": "not_useful", "about": "abc", "comment": "missed 2 pages\nof 3"})
    log.record_event({"kind": "useful", "about": "abc"})
    events = [json.loads(line) for line in (Path(folder) / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [event["kind"] for event in events] == ["not_useful", "useful"]
    assert events[0]["comment"] == "missed 2 pages\nof 3" and events[0]["time_utc"]
    assert not (Path(folder) / "audit.jsonl").exists()
print("PASS: events")
