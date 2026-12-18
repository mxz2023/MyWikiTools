import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from audio_cut.cli import typer_app

runner = CliRunner()


def _touch(path: Path) -> Path:
    path.write_bytes(b"x")
    return path


def test_help_is_bilingual():
    result = runner.invoke(typer_app, ["--help"])
    assert result.exit_code == 0
    text = result.stdout
    assert "audio-cut" in text
    assert "acut" in text
    assert "截取" in text
    assert "--start" in text
    assert "--duration" in text
    assert "ffmpeg" in text


def test_chinese_help_follows_env():
    env = os.environ.copy()
    env["ACUT_CLI_LANG"] = "zh"
    env["PYTHONPATH"] = str(Path(__file__).parents[1] / "src")
    completed = subprocess.run(
        [sys.executable, "-m", "audio_cut", "--help"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert completed.returncode == 0, completed.stderr
    assert "流程" in completed.stdout
    assert "Workflow" not in completed.stdout
    assert "--duration" in completed.stdout


def test_dry_run_end_prints_seek(tmp_path: Path):
    source = _touch(tmp_path / "talk.m4a")
    output = tmp_path / "clip.m4a"
    result = runner.invoke(
        typer_app,
        [str(source), "--start", "1:00", "--end", "2:30", "-o", str(output), "--dry-run"],
    )
    assert result.exit_code == 0, result.stderr
    assert "-ss 60" in result.stdout
    assert "-t 90" in result.stdout
    assert "aac" in result.stdout
    assert not output.exists()


def test_dry_run_json_duration(tmp_path: Path):
    source = _touch(tmp_path / "talk.wav")
    output = tmp_path / "clip.wav"
    result = runner.invoke(
        typer_app,
        [
            str(source),
            "--start",
            "12.5",
            "--duration",
            "8",
            str(output),
            "--dry-run",
            "--json-output",
        ],
    )
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "dry-run"
    assert payload["start"] == 12.5
    assert payload["duration"] == 8
    assert payload["end"] == 20.5
    assert payload["copy"] is False
    assert not output.exists()


def test_rejects_end_and_duration_together(tmp_path: Path):
    source = _touch(tmp_path / "talk.wav")
    result = runner.invoke(
        typer_app,
        [str(source), "-s", "0", "-e", "1", "-d", "1", "-o", str(tmp_path / "out.wav"), "--json-errors"],
    )
    assert result.exit_code == 2
    payload = json.loads(result.stderr)
    assert payload["status"] == "error"
    assert "只能指定一个" in payload["error"]


def test_copy_rejects_format_change(tmp_path: Path):
    source = _touch(tmp_path / "talk.m4a")
    result = runner.invoke(
        typer_app,
        [str(source), "-s", "0", "-d", "1", "-o", str(tmp_path / "out.wav"), "--copy", "--dry-run"],
    )
    assert result.exit_code == 2
    assert "不能用 --copy" in result.stderr


def test_refuses_to_overwrite(tmp_path: Path):
    source = _touch(tmp_path / "talk.wav")
    output = _touch(tmp_path / "out.wav")
    result = runner.invoke(
        typer_app,
        [str(source), "-s", "0", "-d", "1", "-o", str(output), "--dry-run"],
    )
    assert result.exit_code == 2
    assert "已存在" in result.stderr


def test_missing_file():
    result = runner.invoke(typer_app, ["no-such-audio.wav", "-s", "0", "-d", "1"])
    assert result.exit_code == 2
    assert "不存在" in result.stderr


@pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, reason="需要 ffmpeg")
def test_cuts_a_real_wav(tmp_path: Path):
    source = tmp_path / "tone.wav"
    made = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2",
            str(source),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if made.returncode != 0:
        pytest.skip("当前 ffmpeg 不能生成测试音")
    output = tmp_path / "clip.wav"
    result = runner.invoke(
        typer_app,
        [str(source), "-s", "0.5", "-e", "1.0", "-o", str(output), "--json-output"],
    )
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert output.is_file()
    assert output.stat().st_size > 100
    probed = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(output),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert abs(float(probed.stdout.strip()) - 0.5) < 0.08
