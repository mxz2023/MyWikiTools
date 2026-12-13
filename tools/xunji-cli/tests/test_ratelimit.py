"""Rate-limit windows use an injected clock and ignore saved results."""

from __future__ import annotations

from xunji.ratelimit import reserve


def _clock(monkeypatch, start: float = 1_700_000_000.0) -> dict[str, float]:
    state = {"t": start}
    monkeypatch.setattr("xunji.ratelimit.now", lambda: state["t"])
    return state


def test_train_windows_are_separate(monkeypatch):
    clock = _clock(monkeypatch)
    assert reserve("train-read:2026-04-02", 15) is None
    blocked = reserve("train-read:2026-04-02", 15)
    assert blocked == 15000
    assert reserve("train-read-full:2026-04-02", 30) is None
    clock["t"] += 15
    assert reserve("train-read:2026-04-02", 15) is None
    still = reserve("train-read-full:2026-04-02", 30)
    assert still is not None
    clock["t"] += 15
    assert reserve("train-read-full:2026-04-02", 30) is None


def test_body_window_ignores_date_range(monkeypatch):
    _clock(monkeypatch)
    assert reserve("body-query", 15) is None
    assert reserve("body-query", 15) is not None
