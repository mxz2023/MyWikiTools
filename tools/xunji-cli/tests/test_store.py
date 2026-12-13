"""Latest successful result is separate from rate limiting."""

from __future__ import annotations

import json

from xunji.constants import result_path
from xunji.store import load_result, save_result


def test_save_and_load_roundtrip():
    path = save_result("train", {"datestr": "2026-04-02"}, {"res": {"trains": []}})
    assert path.endswith("last-train.json")
    loaded_path, stored = load_result("train")
    assert loaded_path == path
    assert stored is not None
    assert stored["request"] == {"datestr": "2026-04-02"}
    assert stored["body"] == {"res": {"trains": []}}
    assert "saved_at" in stored
    on_disk = json.loads(result_path("train").read_text(encoding="utf-8"))
    assert on_disk["body"] == stored["body"]


def test_missing_file():
    path, stored = load_result("body")
    assert stored is None
    assert path.endswith("last-body.json")
