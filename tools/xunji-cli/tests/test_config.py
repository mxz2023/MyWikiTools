"""Config file, permissions, and help entry points."""

from __future__ import annotations

import stat
import subprocess
import sys
from pathlib import Path

from keys import BODY_KEY, TRAIN_KEY

from xunji.constants import config_file


def test_setup_is_local(invoke, http_mock):
    result = invoke(["setup"])
    assert result.exit_code == 0
    assert "训练" in result.stdout
    assert "身体" in result.stdout
    assert "config set" in result.stdout
    assert http_mock.calls.call_count == 0


def test_config_set_show_and_permissions(invoke, isolated_home):
    train = invoke(["config", "set", "train", "--api-key", TRAIN_KEY])
    body = invoke(["config", "set", "body", "--api-key", BODY_KEY])
    assert train.exit_code == 0
    assert body.exit_code == 0
    assert TRAIN_KEY not in train.stdout
    assert BODY_KEY not in body.stdout
    path = config_file()
    assert path == isolated_home / ".config" / "xunji" / "config.toml"
    text = path.read_text(encoding="utf-8")
    assert "train_api_key" in text
    assert "body_api_key" in text
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    shown = invoke(["config", "show"])
    assert shown.exit_code == 0
    assert "已配置" in shown.stdout
    assert TRAIN_KEY not in shown.stdout
    assert BODY_KEY not in shown.stdout
    assert TRAIN_KEY not in shown.stderr
    assert BODY_KEY not in shown.stderr
    listed = invoke(["config", "path"])
    assert listed.exit_code == 0
    assert str(path) in listed.stdout


def test_config_set_rejects_other_domains_and_empty_key(invoke):
    food = invoke(["config", "set", "food", "--api-key", "not-a-domain-key-0003", "--json-errors"])
    assert food.exit_code == 2
    assert "not-a-domain-key-0003" not in food.stdout
    assert not config_file().exists()
    empty = invoke(["config", "set", "train", "--api-key", "  ", "--json-errors"])
    assert empty.exit_code == 2
    missing = invoke(["config", "set", "body", "--json-errors"])
    assert missing.exit_code == 2


def test_help_lists_read_commands_and_hides_writes(invoke):
    chunks = []
    for args in (
        ["--help"],
        ["train", "--help"],
        ["train", "read", "--help"],
        ["train", "show", "--help"],
        ["body", "--help"],
        ["body", "query", "--help"],
        ["body", "show", "--help"],
        ["config", "--help"],
        ["setup", "--help"],
    ):
        result = invoke(args)
        assert result.exit_code == 0, args
        chunks.append(result.stdout)
    help_text = "\n".join(chunks)
    assert "Exit codes" in help_text
    assert "退出码" in help_text
    assert "--json-output" in help_text
    assert "xj" in help_text
    for banned in (
        "upsert",
        "dry_run",
        "--confirm",
        "写回",
        "饮食",
        "模版",
        "计划",
        "/open/food",
        "/open/plan",
    ):
        assert banned not in help_text


def test_console_scripts_registered():
    text = Path("pyproject.toml").read_text(encoding="utf-8")
    assert 'xunji = "xunji.cli:app"' in text
    assert 'xj = "xunji.cli:app"' in text


def test_module_help():
    env = {**dict(**__import__("os").environ), "PYTHONPATH": "src"}
    env.pop("XUNJI_CLI_LANG", None)
    completed = subprocess.run(
        [sys.executable, "-m", "xunji", "--help"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
        cwd=Path(__file__).resolve().parents[1],
    )
    assert completed.returncode == 0
    assert "--json-output" in completed.stdout
    assert "退出码" in completed.stdout
