from subprocess import CompletedProcess

import pytest

from feishu_notify.deliver import DeliveryError, _run_lark


def _completed(stdout: str, code: int = 0) -> CompletedProcess[str]:
    return CompletedProcess(args=["lark-cli"], returncode=code, stdout=stdout, stderr="")


def test_run_lark_rejects_ok_false(monkeypatch):
    monkeypatch.setattr(
        "feishu_notify.deliver.subprocess.run",
        lambda *args, **kwargs: _completed('{"ok": false, "error": "rejected"}'),
    )
    with pytest.raises(DeliveryError):
        _run_lark(["lark-cli", "im", "+messages-send"])


def test_run_lark_rejects_stdout_that_is_not_a_json_object(monkeypatch):
    monkeypatch.setattr(
        "feishu_notify.deliver.subprocess.run",
        lambda *args, **kwargs: _completed("sent"),
    )
    with pytest.raises(DeliveryError):
        _run_lark(["lark-cli", "im", "+messages-send"])


def test_run_lark_accepts_json_object_whose_ok_is_not_false(monkeypatch):
    monkeypatch.setattr(
        "feishu_notify.deliver.subprocess.run",
        lambda *args, **kwargs: _completed('{"ok": true, "data": {"message_id": "om_1"}}'),
    )
    body = _run_lark(["lark-cli", "im", "+messages-send"])
    assert body["ok"] is True
    assert body["data"]["message_id"] == "om_1"
