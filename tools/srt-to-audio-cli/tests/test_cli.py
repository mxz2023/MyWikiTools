import json
import os
import subprocess
import sys
from pathlib import Path

from typer.testing import CliRunner

from srt_to_audio.cli import typer_app

runner = CliRunner()

SRT = "1\n00:00:00,000 --> 00:00:01,000\n你好\n"


def test_help_is_bilingual_and_names_both_commands():
    result = runner.invoke(typer_app, ["--help"])
    assert result.exit_code == 0
    text = result.stdout
    assert "srt-to-audio" in text
    assert "sta" in text
    assert "静音" in text
    assert "say" in text
    assert "afconvert" in text
    assert "--force" in text
    assert "--dry-run" in text


def test_chinese_help_follows_env():
    env = os.environ.copy()
    env["STA_CLI_LANG"] = "zh"
    env["PYTHONPATH"] = str(Path(__file__).parents[1] / "src")
    completed = subprocess.run(
        [sys.executable, "-m", "srt_to_audio", "--help"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert completed.returncode == 0
    assert "流程" in completed.stdout
    assert "Workflow" not in completed.stdout
    assert "sta" in completed.stdout


def test_dry_run_json_and_missing_file(tmp_path: Path):
    srt = tmp_path / "字幕.srt"
    srt.write_text(SRT, encoding="utf-8")
    out = tmp_path / "字幕.wav"
    result = runner.invoke(
        typer_app,
        [str(srt), "-o", str(out), "--dry-run", "--json-output"],
    )
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "dry-run"
    assert payload["format"] == "wav"
    assert payload["engine"] == "edge"
    assert payload["voice"] == "zh-CN-XiaoxiaoNeural"
    assert payload["cues"] == 1
    assert not out.exists()

    missing = runner.invoke(typer_app, [str(tmp_path / "没有.srt"), "--json-errors"])
    assert missing.exit_code == 2
    error = json.loads(missing.stderr)
    assert error["status"] == "error"
    assert "不存在" in error["error"]
