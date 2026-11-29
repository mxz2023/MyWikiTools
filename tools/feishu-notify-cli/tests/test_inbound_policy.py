from pathlib import Path

from feishu_notify.bridge.dispatch import build_harness_argv
from feishu_notify.bridge.inbound_policy import inbound_read_only


def test_read_only_default_true():
    assert inbound_read_only({}) is True
    assert inbound_read_only({"bridge": {}}) is True


def test_read_only_opt_out():
    cfg = {"bridge": {"read_only": False}}
    assert inbound_read_only(cfg) is False


def test_cursor_argv_read_only_mode():
    cfg = {"bridge": {"read_only": True}}
    cmd = build_harness_argv(
        "cursor",
        prompt="hi",
        workspace=Path("/tmp/ws"),
        run_id="r1",
        message_id="m1",
        cfg=cfg,
    )
    assert "--force" not in cmd
    assert "--trust" in cmd
    assert "--mode" in cmd
    assert cmd[cmd.index("--mode") + 1] in ("ask", "plan")


def test_codex_argv_read_only_sandbox():
    cfg = {"bridge": {"read_only": True, "codex": {"skip_git_repo_check": True}}}
    cmd = build_harness_argv(
        "codex",
        prompt="hi",
        workspace=Path("/repo"),
        run_id="r1",
        message_id="m1",
        cfg=cfg,
    )
    assert "read-only" in cmd
    assert "--approve-for-me" not in cmd