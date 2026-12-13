"""Training read, local show, and rate limit."""

from __future__ import annotations

import json

import httpx

from keys import TRAIN_KEY

from xunji.constants import TRAIN_URL, result_path
from xunji.store import save_result


def _set_key(invoke) -> None:
    result = invoke(["config", "set", "train", "--api-key", TRAIN_KEY])
    assert result.exit_code == 0, result.stdout


def _train_body() -> dict:
    return {
        "res": {
            "trains": [
                {
                    "datestr": "2026-04-02",
                    "title": "推",
                    "localid": 7,
                    "movements": [{"name": "杠铃卧推"}],
                }
            ]
        }
    }


def _mock_ok(http_mock, body: dict | None = None, headers: dict | None = None):
    return http_mock.post(TRAIN_URL).mock(
        return_value=httpx.Response(200, json=body if body is not None else _train_body(), headers=headers)
    )


def _sent(call) -> dict:
    return json.loads(call.request.content.decode())


def test_missing_key_does_not_call_http(invoke, http_mock):
    route = _mock_ok(http_mock)
    result = invoke(["train", "read", "--date", "2026-04-02", "--json-errors"])
    assert result.exit_code == 3
    assert route.call_count == 0
    error = json.loads(result.stderr)
    assert error["error"] == "missing_api_key"
    assert TRAIN_KEY not in result.stdout + result.stderr


def test_bad_date_does_not_call_http(invoke, http_mock):
    route = _mock_ok(http_mock)
    result = invoke(["train", "read", "--date", "2026-13-01", "--json-errors"])
    assert result.exit_code == 2
    assert route.call_count == 0
    assert json.loads(result.stderr)["error"] == "usage"


def test_light_read_request_and_save(invoke, http_mock):
    _set_key(invoke)
    route = _mock_ok(http_mock, headers={"X-Echo": TRAIN_KEY})
    result = invoke(["train", "read", "--date", "2026-04-02", "--json-output", "--json-errors"])
    assert result.exit_code == 0, result.stderr
    sent = _sent(route.calls[0])
    assert sent == {
        "schema_version": "train_open_api_v2",
        "datestr": "2026-04-02",
        "include_full_data": False,
    }
    assert route.calls[0].request.headers["Authorization"] == f"Bearer {TRAIN_KEY}"
    assert "gzip" in route.calls[0].request.headers["Accept-Encoding"].lower()
    assert TRAIN_KEY not in route.calls[0].request.url.query.decode()
    payload = json.loads(result.stdout)
    assert payload["status"] == 200
    assert payload["body"]["res"]["trains"][0]["localid"] == 7
    assert payload["saved_to"].endswith("last-train.json")
    assert TRAIN_KEY not in result.stdout + result.stderr
    assert "Bearer" not in result.stdout
    saved = result_path("train").read_text(encoding="utf-8")
    rate = result_path("train").parent.joinpath("ratelimit.json").read_text(encoding="utf-8")
    assert TRAIN_KEY not in saved
    assert TRAIN_KEY not in rate
    document = json.loads(saved)
    assert document["request"] == sent
    assert document["body"] == _train_body()


def test_old_date_is_sent(invoke, http_mock):
    _set_key(invoke)
    route = _mock_ok(http_mock)
    result = invoke(["train", "read", "--date", "1999-01-01"])
    assert result.exit_code == 0
    assert _sent(route.calls[0])["datestr"] == "1999-01-01"


def test_full_flag_and_separate_windows(invoke, http_mock, monkeypatch):
    clock = {"t": 1_700_000_000.0}
    monkeypatch.setattr("xunji.ratelimit.now", lambda: clock["t"])
    _set_key(invoke)
    route = _mock_ok(http_mock)
    first = invoke(["train", "read", "--date", "2026-04-02", "--json-output"])
    assert first.exit_code == 0
    assert _sent(route.calls[0])["include_full_data"] is False
    original = result_path("train").read_bytes()
    second = invoke(["train", "read", "--date", "2026-04-02", "--json-errors"])
    assert second.exit_code == 4
    error = json.loads(second.stderr)
    assert error["error"] == "too_frequent"
    assert error["retry_after_ms"] == 15000
    assert "本地" in error["text"]
    assert route.call_count == 1
    assert result_path("train").read_bytes() == original
    full = invoke(["train", "read", "--date", "2026-04-02", "--full", "--json-output"])
    assert full.exit_code == 0
    assert route.call_count == 2
    assert _sent(route.calls[1])["include_full_data"] is True
    blocked_full = invoke(["train", "read", "--date", "2026-04-02", "--full", "--json-errors"])
    assert blocked_full.exit_code == 4
    assert route.call_count == 2
    clock["t"] += 16
    again = invoke(["train", "read", "--date", "2026-04-02"])
    assert again.exit_code == 0
    assert route.call_count == 3
    still_full = invoke(["train", "read", "--date", "2026-04-02", "--full", "--json-errors"])
    assert still_full.exit_code == 4
    assert route.call_count == 3
    clock["t"] += 15
    released = invoke(["train", "read", "--date", "2026-04-02", "--full"])
    assert released.exit_code == 0
    assert route.call_count == 4


def test_success_without_success_field(invoke, http_mock):
    _set_key(invoke)
    body = {"res": {"trains": [{"title": "腿", "movements": [{"name": "深蹲"}]}]}}
    _mock_ok(http_mock, body)
    result = invoke(["train", "read", "--date", "2026-04-02"])
    assert result.exit_code == 0
    assert "深蹲" in result.stdout
    document = json.loads(result_path("train").read_text(encoding="utf-8"))
    assert "success" not in document["body"]
    assert document["body"] == body
    assert TRAIN_KEY not in result_path("train").read_text(encoding="utf-8")


def test_missing_heart_rate_is_success(invoke, http_mock):
    _set_key(invoke)
    body = {"res": {"trains": [{"datestr": "2026-04-02", "movements": [{"name": "Running", "sets": [{}]}]}]}}
    _mock_ok(http_mock, body)
    result = invoke(["train", "read", "--date", "2026-04-02", "--json-output"])
    assert result.exit_code == 0
    assert "heartRate" not in result.stdout
    assert json.loads(result.stdout)["body"] == body


def test_http_failure_does_not_replace_saved_file(invoke, http_mock):
    save_result("train", {"datestr": "keep"}, {"res": {"trains": [{"title": "旧"}]}})
    original = result_path("train").read_bytes()
    _set_key(invoke)
    http_mock.post(TRAIN_URL).mock(return_value=httpx.Response(503, json={"error": "down"}))
    result = invoke(["train", "read", "--date", "2026-04-03", "--json-errors"])
    assert result.exit_code == 5
    assert json.loads(result.stderr)["error"] == "http_5xx"
    assert result_path("train").read_bytes() == original


def test_remote_errors_do_not_save(invoke, http_mock):
    _set_key(invoke)
    http_mock.post(TRAIN_URL).mock(
        return_value=httpx.Response(200, json={"error": "too frequent", "retry_after_ms": 15000})
    )
    limited = invoke(["train", "read", "--date", "2026-04-02", "--json-errors"])
    assert limited.exit_code == 4
    error = json.loads(limited.stderr)
    assert error["error"] == "too frequent"
    assert error["retry_after_ms"] == 15000
    assert not result_path("train").exists()


def test_invalid_key_message_is_preserved(invoke, http_mock):
    _set_key(invoke)
    http_mock.post(TRAIN_URL).mock(return_value=httpx.Response(401, json={"error": "apikey invalid"}))
    result = invoke(["train", "read", "--date", "2026-04-02", "--json-errors"])
    assert result.exit_code == 4
    assert json.loads(result.stderr)["error"] == "apikey invalid"
    assert TRAIN_KEY not in result.stdout + result.stderr
    assert not result_path("train").exists()


def test_show_reads_local_file_only(invoke, http_mock):
    _set_key(invoke)
    route = _mock_ok(http_mock)
    saved = invoke(["train", "read", "--date", "2026-04-02"])
    assert saved.exit_code == 0
    shown = invoke(["train", "show", "--json-output", "--json-errors"])
    assert shown.exit_code == 0
    assert route.call_count == 1
    payload = json.loads(shown.stdout)
    assert payload["status"] is None
    assert payload["body"] == _train_body()
    assert payload["request"]["datestr"] == "2026-04-02"
    assert "saved_at" in payload
    before = result_path("train").read_bytes()
    again = invoke(["train", "show"])
    assert again.exit_code == 0
    assert "未访问网络" in again.stdout
    assert result_path("train").read_bytes() == before


def test_show_without_file(invoke, http_mock):
    route = _mock_ok(http_mock)
    result = invoke(["train", "show", "--json-errors"])
    assert result.exit_code == 1
    assert json.loads(result.stderr)["error"] == "no_local_sync"
    assert route.call_count == 0


def test_vip_message_is_preserved(invoke, http_mock):
    _set_key(invoke)
    http_mock.post(TRAIN_URL).mock(return_value=httpx.Response(403, json={"message": "仅VIP可用"}))
    result = invoke(["train", "read", "--date", "2026-04-02", "--json-errors"])
    assert result.exit_code == 4
    assert json.loads(result.stderr)["error"] == "仅VIP可用"
    assert TRAIN_KEY not in result.stdout + result.stderr
    assert not result_path("train").exists()


def _detail_body() -> dict:
    return {
        "res": {
            "include_full_data": True,
            "trains": [
                {
                    "datestr": "2026-04-02",
                    "title": "推",
                    "note": "状态不错",
                    "movements": [
                        {
                            "name": "杠铃卧推",
                            "restTime": 90,
                            "sets": [
                                {
                                    "weight": "60",
                                    "unit": "kg",
                                    "reps": "8",
                                    "done": True,
                                    "restSeconds": 85,
                                    "heartRate": {"avg": 140, "max": 160},
                                },
                                {"weight": "40", "unit": "kg", "reps": "12", "done": False},
                            ],
                        }
                    ],
                }
            ],
        }
    }


def test_full_human_output_lists_sets(invoke, http_mock):
    _set_key(invoke)
    body = _detail_body()
    http_mock.post(TRAIN_URL).mock(return_value=httpx.Response(200, json=body))
    result = invoke(["train", "read", "--date", "2026-04-02", "--full"])
    assert result.exit_code == 0, result.stderr
    assert "杠铃卧推" in result.stdout
    assert "60 kg × 8 次" in result.stdout
    assert "已完成" in result.stdout
    assert "40 kg × 12 次" in result.stdout
    assert "未完成" in result.stdout
    assert "备注 状态不错" in result.stdout
    assert "组间休息 90 秒" in result.stdout
    assert "已休息 85 秒" in result.stdout
    assert "心率 平均 140" in result.stdout
    assert "2026-04-02" in result.stdout
    shown = invoke(["train", "show"])
    assert shown.exit_code == 0
    assert "60 kg × 8 次" in shown.stdout
    assert "未访问网络" in shown.stdout
    assert http_mock.calls.call_count == 1


def test_full_json_output_stays_raw(invoke, http_mock):
    _set_key(invoke)
    body = _detail_body()
    http_mock.post(TRAIN_URL).mock(return_value=httpx.Response(200, json=body))
    result = invoke(["train", "read", "--date", "2026-04-02", "--full", "--json-output"])
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["body"] == body
    assert "第1组" not in result.stdout


def test_light_human_output_stays_a_summary(invoke, http_mock):
    _set_key(invoke)
    body = {
        "res": {
            "include_full_data": False,
            "trains": [
                {
                    "datestr": "2026-04-02",
                    "title": "推",
                    "movements": [
                        {
                            "name": "杠铃卧推",
                            "sets": [{"weight": "60", "unit": "kg", "reps": "8", "done": True}],
                        }
                    ],
                }
            ],
        }
    }
    http_mock.post(TRAIN_URL).mock(return_value=httpx.Response(200, json=body))
    result = invoke(["train", "read", "--date", "2026-04-02"])
    assert result.exit_code == 0, result.stderr
    assert "杠铃卧推" in result.stdout
    assert "60 kg" not in result.stdout
    assert "--full" in result.stdout
    shown = invoke(["train", "show"])
    assert "60 kg" not in shown.stdout
    assert "xunji train read --date 2026-04-02 --full" in shown.stdout
    assert http_mock.calls.call_count == 1


def test_connect_error(invoke, http_mock):
    _set_key(invoke)
    http_mock.post(TRAIN_URL).mock(side_effect=httpx.ConnectError("down"))
    result = invoke(["train", "read", "--date", "2026-04-02", "--json-errors"])
    assert result.exit_code == 1
    assert json.loads(result.stderr)["error"] == "network"
    assert not result_path("train").exists()
