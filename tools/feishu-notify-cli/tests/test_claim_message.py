"""A message can be claimed once, under the state file lock."""

import threading

from feishu_notify.bridge import state


def _use_tmp_state(tmp_path, monkeypatch):
    monkeypatch.setattr(state, "state_path", lambda: tmp_path / "dispatched_messages.json")


def test_second_claim_is_in_flight(tmp_path, monkeypatch):
    _use_tmp_state(tmp_path, monkeypatch)

    assert state.claim_message("m1") == "claimed"
    assert state.claim_message("m1") == "in_flight"
    state.mark_dispatched("m1")
    assert state.claim_message("m1") == "dispatched"


def test_two_threads_only_one_claim_wins(tmp_path, monkeypatch):
    _use_tmp_state(tmp_path, monkeypatch)
    results = []
    lock = threading.Lock()

    def claim():
        status = state.claim_message("m1")
        with lock:
            results.append(status)

    threads = [threading.Thread(target=claim) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(results) == ["claimed", "in_flight"]


def test_dispatched_cap_keeps_newest_ids(tmp_path, monkeypatch):
    _use_tmp_state(tmp_path, monkeypatch)
    state.mark_dispatched("zzz")
    for index in range(500):
        state.mark_dispatched(f"a{index:03d}")
    ids = state.load_dispatched_ids()
    assert "zzz" not in ids
    assert "a000" in ids
    assert "a499" in ids
    assert len(ids) == 500


def test_in_flight_cap_keeps_newest_ids(tmp_path, monkeypatch):
    _use_tmp_state(tmp_path, monkeypatch)
    assert state.claim_message("zzz") == "claimed"
    for index in range(100):
        assert state.claim_message(f"a{index:03d}") == "claimed"
    flight = state.load_in_flight_ids()
    assert "zzz" not in flight
    assert "a000" in flight
    assert "a099" in flight
    assert len(flight) == 100
