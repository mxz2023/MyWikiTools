from pathlib import Path

import pytest

from feishu_notify.bridge import state
from feishu_notify.bridge.dispatch import (
    build_harness_argv,
    event_to_prompt,
    make_run_id,
    run_dispatch,
)


def test_event_to_prompt_text():
    assert event_to_prompt("im.message.receive_v1", {"content": "  hello  "}) == "hello"


def test_build_harness_cursor():
    cfg = {"bridge": {"workspace": "/tmp", "read_only": False}}
    cmd = build_harness_argv(
        "cursor",
        prompt="do x",
        workspace=Path("/tmp/ws"),
        run_id="r1",
        message_id="om_1",
        cfg=cfg,
    )
    assert "agent" in cmd
    assert cmd[-1] == "do x"
    assert "--workspace" in cmd
    assert "--output-format" in cmd


def test_build_harness_codex(tmp_path):
    cfg = {"bridge": {"read_only": False, "codex": {"approve_for_me": True}}}
    cmd = build_harness_argv(
        "codex",
        prompt="fix tests",
        workspace=Path("/repo"),
        run_id="r1",
        message_id="om_1",
        cfg=cfg,
        chat_id="oc_chat",
    )
    assert cmd[0].endswith("codex")
    assert "-C" in cmd
    assert "fix tests" in cmd


def test_custom_harness_from_config():
    cfg = {
        "bridge": {
            "read_only": False,
            "harnesses": {
                "deepseek": {"argv": ["fake-deepseek", "run", "{prompt}"]},
            },
        },
    }
    cmd = build_harness_argv(
        "deepseek",
        prompt="ping",
        workspace=Path("/w"),
        run_id="r1",
        message_id="om_1",
        cfg=cfg,
    )
    assert cmd == ["fake-deepseek", "run", "ping"]


def test_dispatch_dry_run(tmp_path):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text("bridge:\n  read_only: false\n", encoding="utf-8")
    result = run_dispatch(
        "im.message.receive_v1",
        {"content": "hi", "message_id": "om_x"},
        harness="shell",
        workspace=Path("."),
        timeout_sec=30,
        notify=False,
        dry_run=True,
        config_path=cfg_path,
    )
    assert result.ok
    assert result.cmd[0] == "sh"
    assert result.run_id == make_run_id({"message_id": "om_x"})


def test_failed_final_card_does_not_mark_dispatched(monkeypatch, tmp_path):
    monkeypatch.setattr(state, "state_path", lambda: tmp_path / "dispatched_messages.json")
    from feishu_notify.deliver import DeliveryError
    from feishu_notify.harnesses.codex.bridge import CodexTurnResult

    monkeypatch.setattr(
        "feishu_notify.bridge.dispatch.run_codex_turn",
        lambda **kwargs: CodexTurnResult(
            ok=True, output="done", thread_id=None, exit_code=0, cmd=["codex"]
        ),
    )

    def fake_send(envelope, dry_run=False):
        if envelope["payload"].get("status") == "success":
            raise DeliveryError("lark rejected the final card")
        return {"ok": True, "delivery_op": "send", "message_id": "om_card"}

    monkeypatch.setattr("feishu_notify.bridge.progress.process_send", fake_send)
    cfg = tmp_path / "config.yaml"
    cfg.write_text("bridge:\n  read_only: true\n", encoding="utf-8")
    with pytest.raises(DeliveryError):
        run_dispatch(
            "im.message.receive_v1",
            {"content": "hi", "message_id": "om_user", "chat_id": "oc_1"},
            harness="codex",
            workspace=tmp_path,
            timeout_sec=30,
            notify=True,
            dry_run=False,
            config_path=cfg,
        )
    assert "om_user" not in state.load_dispatched_ids()