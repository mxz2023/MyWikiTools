"""Body query fields, success flag, and one shared rate-limit window."""

from __future__ import annotations

import json

import httpx

from keys import BODY_KEY

from xunji.constants import BODY_URL, result_path


def _set_key(invoke) -> None:
    result = invoke(["config", "set", "body", "--api-key", BODY_KEY])
    assert result.exit_code == 0, result.stdout


def _ok(records: list | None = None) -> dict:
    return {
        "success": True,
        "res": {
            "records": records
            if records is not None
            else [
                {
                    "datestr": "2026-06-28",
                    "type": "weight",
                    "value": 70.5,
                    "unit": "kg",
                    "label": "体重",
                }
            ]
        },
    }


def _sent(call) -> dict:
    return json.loads(call.request.content.decode())


def test_query_omits_unset_fields(invoke, http_mock):
    _set_key(invoke)
    route = http_mock.post(BODY_URL).mock(return_value=httpx.Response(200, json=_ok()))
    result = invoke(
        [
            "body",
            "query",
            "--start",
            "2026-01-01",
            "--end",
            "2026-06-28",
            "--json-output",
        ]
    )
    assert result.exit_code == 0, result.stderr
    sent = _sent(route.calls[0])
    assert sent == {"start_date": "2026-01-01", "end_date": "2026-06-28"}
    assert route.calls[0].request.headers["Authorization"] == f"Bearer {BODY_KEY}"
    saved = result_path("body").read_text(encoding="utf-8")
    assert BODY_KEY not in saved
    assert json.loads(saved)["body"]["success"] is True
    human = invoke(["body", "show"])
    assert human.exit_code == 0
    assert route.call_count == 1
    assert "未访问网络" in human.stdout
    assert "70.5" in human.stdout
    assert "kg" in human.stdout


def test_types_waist_and_weist(invoke, http_mock):
    _set_key(invoke)
    route = http_mock.post(BODY_URL).mock(return_value=httpx.Response(200, json=_ok()))
    waist = invoke(
        ["body", "query", "--start", "2026-01-01", "--end", "2026-01-02", "--type", "waist", "--json-errors"]
    )
    assert waist.exit_code == 2
    assert route.call_count == 0
    weist = invoke(
        [
            "body",
            "query",
            "--start",
            "2026-01-01",
            "--end",
            "2026-01-02",
            "--type",
            "weight",
            "--type",
            "bodyfat",
            "--type",
            "weist",
            "--json-output",
        ]
    )
    assert weist.exit_code == 0, weist.stderr
    assert _sent(route.calls[0])["types"] == ["weight", "bodyfat", "weist"]


def test_optional_flags_are_sent_only_when_present(invoke, http_mock):
    _set_key(invoke)
    route = http_mock.post(BODY_URL).mock(return_value=httpx.Response(200, json=_ok()))
    result = invoke(
        [
            "body",
            "query",
            "--start",
            "2026-01-01",
            "--end",
            "2026-01-31",
            "--latest",
            "--no-records",
            "--limit",
            "5",
            "--offset",
            "0",
            "--json-output",
        ]
    )
    assert result.exit_code == 0, result.stderr
    sent = _sent(route.calls[0])
    assert sent["include_latest"] is True
    assert sent["include_records"] is False
    assert sent["limit"] == 5
    assert sent["offset"] == 0
    assert "types" not in sent


def test_opposite_flags_are_usage_errors(invoke, http_mock):
    route = http_mock.post(BODY_URL).mock(return_value=httpx.Response(200, json=_ok()))
    result = invoke(
        [
            "body",
            "query",
            "--start",
            "2026-01-01",
            "--end",
            "2026-01-02",
            "--latest",
            "--no-latest",
            "--json-errors",
        ]
    )
    assert result.exit_code == 2
    assert route.call_count == 0


def test_success_false_does_not_save(invoke, http_mock):
    _set_key(invoke)
    http_mock.post(BODY_URL).mock(return_value=httpx.Response(200, json={"success": False, "message": "nope"}))
    result = invoke(["body", "query", "--start", "2026-01-01", "--end", "2026-01-02", "--json-errors"])
    assert result.exit_code == 4
    assert not result_path("body").exists()


def test_rate_limit_is_shared_across_ranges(invoke, http_mock, monkeypatch):
    monkeypatch.setattr("xunji.ratelimit.now", lambda: 1_700_000_000.0)
    _set_key(invoke)
    route = http_mock.post(BODY_URL).mock(return_value=httpx.Response(200, json=_ok()))
    first = invoke(["body", "query", "--start", "2026-01-01", "--end", "2026-01-02"])
    assert first.exit_code == 0
    original = result_path("body").read_bytes()
    second = invoke(
        ["body", "query", "--start", "2026-05-01", "--end", "2026-05-02", "--json-errors"]
    )
    assert second.exit_code == 4
    assert json.loads(second.stderr)["error"] == "too_frequent"
    assert route.call_count == 1
    assert result_path("body").read_bytes() == original


def test_show_without_file(invoke, http_mock):
    route = http_mock.post(BODY_URL).mock(return_value=httpx.Response(200, json=_ok()))
    result = invoke(["body", "show", "--json-errors"])
    assert result.exit_code == 1
    assert json.loads(result.stderr)["error"] == "no_local_sync"
    assert route.call_count == 0


def test_far_date_is_not_rejected_locally(invoke, http_mock):
    _set_key(invoke)
    route = http_mock.post(BODY_URL).mock(return_value=httpx.Response(200, json=_ok([])))
    result = invoke(["body", "query", "--start", "1990-01-01", "--end", "1990-01-02"])
    assert result.exit_code == 0
    assert _sent(route.calls[0])["start_date"] == "1990-01-01"
