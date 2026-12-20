"""Rate-limit windows use an injected clock and ignore saved results."""

from __future__ import annotations

import threading
import time

from xunji import ratelimit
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


def test_reserve_lets_one_caller_take_the_window(monkeypatch):
    _clock(monkeypatch)
    real_read = ratelimit._read

    def slow_read():
        data = real_read()
        time.sleep(0.2)
        return data

    monkeypatch.setattr(ratelimit, "_read", slow_read)
    barrier = threading.Barrier(2)
    results: list[int | None] = []

    def call() -> None:
        barrier.wait()
        results.append(reserve("train-read:2026-04-02", 15))

    threads = [threading.Thread(target=call) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(results) == 2
    assert results.count(None) == 1
    assert any(isinstance(item, int) and item > 0 for item in results)
