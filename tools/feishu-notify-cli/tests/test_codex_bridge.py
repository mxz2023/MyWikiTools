import io
import threading
import time
from pathlib import Path

from feishu_notify.harnesses.codex import bridge as codex_bridge
from feishu_notify.harnesses.codex.bridge import (
    _parse_agent_text_from_jsonl,
    _parse_thread_id_from_jsonl,
    build_codex_argv,
    resolve_codex_executable,
)
from feishu_notify.harnesses.codex.sessions import (
    clear_thread,
    get_thread_id,
    put_thread_id,
    session_key,
    thread_id_for_policy,
)


def test_parse_thread_started():
    raw = '{"type":"thread.started","thread_id":"01a2132b-55bb-73c1-a04c-a364c838e58c"}\n'
    assert _parse_thread_id_from_jsonl(raw) == "01a2132b-55bb-73c1-a04c-a364c838e58c"


def test_parse_agent_message():
    raw = (
        '{"type":"item.completed","item":{"id":"1","type":"agent_message",'
        '"text":"hello from codex"}}\n'
    )
    assert _parse_agent_text_from_jsonl(raw) == "hello from codex"


def test_codex_session_store(tmp_path: Path):
    store = tmp_path / "codex_sessions.json"
    key = session_key("oc_test")
    put_thread_id(key, "01a-uuid", store_path=store)
    assert get_thread_id(key, store_path=store) == "01a-uuid"
    assert clear_thread(key, store_path=store)
    assert get_thread_id(key, store_path=store) is None


def test_resolve_codex_executable_override(tmp_path: Path):
    exe = tmp_path / "codex"
    exe.write_text("#!/bin/sh\n", encoding="utf-8")
    exe.chmod(0o755)
    cfg = {"bridge": {"codex": {"executable": str(exe)}}}
    assert resolve_codex_executable(cfg) == str(exe)


def test_build_codex_resume_argv(tmp_path: Path):
    cfg = {"bridge": {"codex": {"skip_git_repo_check": True, "approve_for_me": True}}}
    last = tmp_path / "out.txt"
    cmd = build_codex_argv(
        prompt="next",
        workspace=Path("/w"),
        thread_id="01a-old",
        cfg=cfg,
        last_msg=last,
    )
    assert "resume" in cmd
    assert "01a-old" in cmd
    assert "next" in cmd
    assert "-o" in cmd
    assert "-C" not in cmd
    assert cmd.index("resume") < cmd.index("01a-old") < cmd.index("next")


def test_build_codex_resume_read_only_no_sandbox_override(tmp_path: Path):
    cfg = {
        "bridge": {
            "read_only": True,
            "codex": {"skip_git_repo_check": True},
        }
    }
    last = tmp_path / "out.txt"
    cmd = build_codex_argv(
        prompt="午饭",
        workspace=Path("/w"),
        thread_id="01a-old",
        cfg=cfg,
        last_msg=last,
    )
    assert "resume" in cmd
    assert "-s" not in cmd
    assert "sandbox" not in " ".join(cmd)


def test_thread_id_for_policy_legacy_requires_new_session(tmp_path: Path):
    store = tmp_path / "codex_sessions.json"
    key = session_key("oc_test")
    put_thread_id(key, "01a-old", store_path=store)
    assert thread_id_for_policy(key, inbound_read_only=True, store_path=store) is None
    assert thread_id_for_policy(key, inbound_read_only=False, store_path=store) is None


class _EmptyOut:
    def readline(self):
        return ""


class _EmptyProc:
    def __init__(self):
        self.returncode = 0
        self.stdout = _EmptyOut()
        self.stderr = io.StringIO("")

    def poll(self):
        return 0

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.returncode = -9


def test_codex_turn_empty_reply_is_failure(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(codex_bridge, "thread_id_for_policy", lambda *args, **kwargs: None)
    monkeypatch.setattr(codex_bridge.subprocess, "Popen", lambda *args, **kwargs: _EmptyProc())
    result = codex_bridge.run_codex_turn(
        prompt="hi",
        workspace=tmp_path,
        chat_id="oc_test",
        cfg={"bridge": {"read_only": True}},
        timeout_sec=5,
    )
    assert result.exit_code == 0
    assert result.ok is False
    assert result.error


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


class _HoldProc:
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


def test_codex_turn_waits_until_heartbeat_finishes(monkeypatch, tmp_path: Path):
    started = threading.Event()
    finished = threading.Event()

    def heartbeat():
        started.set()
        time.sleep(1.0)
        finished.set()

    monkeypatch.setattr(codex_bridge, "thread_id_for_policy", lambda *args, **kwargs: None)
    monkeypatch.setattr(codex_bridge.subprocess, "Popen", lambda *args, **kwargs: _HoldProc(started))
    codex_bridge.run_codex_turn(
        prompt="hi",
        workspace=tmp_path,
        chat_id="oc_test",
        cfg={"bridge": {"read_only": True}},
        timeout_sec=5,
        progress_heartbeat=heartbeat,
        heartbeat_sec=0.05,
    )
    assert finished.is_set()


def test_thread_id_for_policy_matches_stored(tmp_path: Path):
    store = tmp_path / "codex_sessions.json"
    key = session_key("oc_test")
    put_thread_id(key, "01a-old", inbound_read_only=True, store_path=store)
    assert thread_id_for_policy(key, inbound_read_only=True, store_path=store) == "01a-old"
    assert thread_id_for_policy(key, inbound_read_only=False, store_path=store) is None