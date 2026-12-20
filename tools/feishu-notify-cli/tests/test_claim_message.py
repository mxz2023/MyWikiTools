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
