"""Missing SOCKS support becomes a command error instead of a traceback."""

from __future__ import annotations

import json

from keys import TRAIN_KEY


def test_socks_proxy_without_support_exits_cleanly(invoke, monkeypatch, http_mock):
    monkeypatch.setenv("ALL_PROXY", "socks5://127.0.0.1:1080")
    monkeypatch.setenv("HTTPS_PROXY", "socks5://127.0.0.1:1080")

    def missing_socks(timeout: float):
        raise ImportError(
            "Using SOCKS proxy, but the 'socksio' package is not installed. "
            "Make sure to install httpx using `pip install httpx[socks]`."
        )

    monkeypatch.setattr("xunji.client.open_client", missing_socks)
    saved = invoke(["config", "set", "train", "--api-key", TRAIN_KEY])
    assert saved.exit_code == 0
    result = invoke(["train", "read", "--date", "2026-12-11", "--json-errors"])
    assert result.exit_code == 1
    assert "Traceback" not in (result.stderr or "")
    assert "Traceback" not in (result.stdout or "")
    error = json.loads(result.stderr)
    assert error["error"] == "network"
    assert "SOCKS" in error["text"]
    assert "socks" in error["text"]
    assert http_mock.calls.call_count == 0
