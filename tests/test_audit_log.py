"""Feedback goes to its own file, and the file with the answers is left alone.

python -m tests.test_audit_log"""

import json
import tempfile
from pathlib import Path

from audit_log import AuditLog

with tempfile.TemporaryDirectory() as name:
    folder = Path(name)
    log = AuditLog(folder, "any model")
    log.record_event({"kind": "not_useful", "about": "abc", "comment": "missed 2 pages\nof 3"})
    log.record_event({"kind": "useful", "about": "abc"})

    lines = (folder / "events.jsonl").read_text(encoding="utf-8").splitlines()
    events = [json.loads(line) for line in lines]
    assert [event["kind"] for event in events] == ["not_useful", "useful"]
    assert events[0]["comment"] == "missed 2 pages\nof 3"
    assert events[0]["time_utc"]
    assert not (folder / "audit.jsonl").exists()
print("PASS: audit log")
