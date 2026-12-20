import io
import threading
import time

from feishu_notify.harnesses.cursor import turn as cursor_turn
from feishu_notify.harnesses.cursor.turn import _parse_final_result, _parse_session_id_from_ndjson


def test_parse_session_from_init():
    text = (
        '{"type":"system","subtype":"init","session_id":"sess-1"}\n'
        '{"type":"result","subtype":"success","result":"ok","session_id":"sess-1"}\n'
    )
    assert _parse_session_id_from_ndjson(text) == "sess-1"
    out, ok = _parse_final_result(text)
    assert ok
    assert out == "ok"


class _HoldStdout:
    def __init__(self, started: threading.Event):
        self._started = started
        self._done = False

    def readline(self):
        if self._done:
            return ""
        assert self._started.wait(2)
        self._done = True
        return ""


class _ExitProc:
    def __init__(self, started: threading.Event):
        self.returncode = 0
        self.stdout = _HoldStdout(started)
        self.stderr = io.StringIO("")

    def poll(self):
        return 0

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.returncode = -9


def test_cursor_turn_waits_until_heartbeat_finishes(monkeypatch, tmp_path):
    started = threading.Event()
    finished = threading.Event()

    def heartbeat():
        started.set()
        time.sleep(1.0)
        finished.set()

    monkeypatch.setattr(cursor_turn, "get_session_id", lambda key: None)
    monkeypatch.setattr(cursor_turn.subprocess, "Popen", lambda *args, **kwargs: _ExitProc(started))
    cursor_turn.run_cursor_turn(
        prompt="hi",
        workspace=tmp_path,
        chat_id="oc_test",
        cfg={"bridge": {"read_only": True}},
        timeout_sec=5,
        progress_heartbeat=heartbeat,
        heartbeat_sec=0.05,
    )
    assert finished.is_set()