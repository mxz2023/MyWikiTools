import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from srt_to_video.cli import typer_app
from srt_to_video.command import has_subtitles_filter, resolve_ffmpeg

runner = CliRunner()


def _touch(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")
    return path


def test_help_is_bilingual_and_names_both_commands():
    result = runner.invoke(typer_app, ["--help"])
    assert result.exit_code == 0
    text = result.stdout
    assert "srt-to-video" in text
    assert "stv" in text
    assert "烧录" in text
    assert "mov_text" in text
    assert "libass" in text
    assert "Arguments:" in text
    assert "Options:" in text


def test_chinese_help_follows_env():
    env = os.environ.copy()
    env["STV_CLI_LANG"] = "zh"
    env["PYTHONPATH"] = str(Path(__file__).parents[1] / "src")
    completed = subprocess.run(
        [sys.executable, "-m", "srt_to_video", "--help"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert completed.returncode == 0
    assert "流程" in completed.stdout
    assert "Workflow" not in completed.stdout
    assert "mov_text" in completed.stdout


def test_dry_run_burn_prints_escaped_ffmpeg_command(tmp_path: Path):
    video = _touch(tmp_path / "clip.mp4")
    srt = _touch(tmp_path / "字幕 a:b.srt")
    output = tmp_path / "out.mp4"
    result = runner.invoke(
        typer_app,
        [str(video), str(srt), "-o", str(output), "--dry-run", "--font", "PingFang SC"],
    )
    assert result.exit_code == 0, result.stderr
    assert "subtitles=" in result.stdout
    assert r"\:" in result.stdout
    assert "libx264" in result.stdout
    assert "-c:a copy" in result.stdout or "-c:a" in result.stdout and "copy" in result.stdout
    assert not output.exists()


def test_dry_run_keeps_the_prepared_subtitle_file(tmp_path: Path):
    video = _touch(tmp_path / "clip.mp4")
    srt = tmp_path / "subs.srt"
    srt.write_text(
        "1\n00:00:00,000 --> 00:00:01,200\n没关系，太轻松了，救救我们。\n",
        encoding="utf-8",
    )
    output = tmp_path / "out.mp4"
    result = runner.invoke(
        typer_app,
        [str(video), str(srt), "-o", str(output), "--dry-run", "--json-output", "--font", "PingFang SC"],
    )
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    prepared = Path(payload["prepared_srt"])
    assert prepared.is_file()
    assert "没关系" in prepared.read_text(encoding="utf-8")
    assert any(str(prepared) in part or prepared.name in part for part in payload["ffmpeg"])


def test_burn_reads_bom_and_keeps_the_first_cue(tmp_path: Path):
    video = _touch(tmp_path / "clip.mp4")
    srt = tmp_path / "subs.srt"
    srt.write_text(
        "1\n00:00:00,000 --> 00:00:02,000\n没关系，太轻松了，救救我们。\n",
        encoding="utf-8-sig",
    )
    output = tmp_path / "out.mp4"
    result = runner.invoke(
        typer_app,
        [str(video), str(srt), "-o", str(output), "--dry-run", "--json-output", "--font", "PingFang SC"],
    )
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    prepared = Path(payload["prepared_srt"])
    text = prepared.read_text(encoding="utf-8")
    assert "没关系" in text
    assert "救救我们" in text


def test_dry_run_json_soft_uses_mov_text(tmp_path: Path):
    video = _touch(tmp_path / "clip.mp4")
    srt = _touch(tmp_path / "subs.srt")
    output = tmp_path / "out.mp4"
    result = runner.invoke(
        typer_app,
        [str(video), str(srt), str(output), "--mode", "soft", "--dry-run", "--json-output"],
    )
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "dry-run"
    assert payload["mode"] == "soft"
    assert payload["subtitle_codec"] == "mov_text"
    assert payload["video_codec"] == "copy"
    assert payload["ffmpeg"][payload["ffmpeg"].index("-c:s") + 1] == "mov_text"
    assert not output.exists()


def test_missing_video_is_usage_error(tmp_path: Path):
    result = runner.invoke(
        typer_app,
        [str(tmp_path / "missing.mp4"), str(_touch(tmp_path / "a.srt")), "--json-errors"],
    )
    assert result.exit_code == 2
    payload = json.loads(result.stderr)
    assert payload["status"] == "error"
    assert "视频不存在" in payload["error"]


def test_existing_output_requires_force(tmp_path: Path):
    video = _touch(tmp_path / "clip.mp4")
    srt = _touch(tmp_path / "a.srt")
    output = _touch(tmp_path / "out.mp4")
    result = runner.invoke(typer_app, [str(video), str(srt), "-o", str(output), "--dry-run"])
    assert result.exit_code == 2
    assert "输出已存在" in result.stderr


def test_burn_without_subtitles_filter_explains_soft_mode(tmp_path: Path, monkeypatch):
    video = _touch(tmp_path / "clip.mp4")
    srt = _touch(tmp_path / "a.srt")
    monkeypatch.setattr("srt_to_video.command.has_subtitles_filter", lambda ffmpeg: False)
    monkeypatch.setattr("srt_to_video.command.burn_ffmpeg_candidates", lambda: [])
    result = runner.invoke(typer_app, [str(video), str(srt), "-o", str(tmp_path / "out.mp4")])
    assert result.exit_code == 2
    text = result.stderr or result.stdout
    assert "subtitles" in text
    assert "soft" in text


def _ffmpeg() -> str:
    try:
        return resolve_ffmpeg("ffmpeg")
    except Exception:
        pytest.skip("ffmpeg is not installed")
        return ""


def _make_source(directory: Path) -> Path:
    folder = directory / "我的 视频"
    folder.mkdir()
    video = folder / "clip.mp4"
    subprocess.run(
        [
            _ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "color=c=black:s=160x120:d=1",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
            "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
            str(video),
        ],
        check=True,
    )
    srt = folder / "字幕.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:00,800\n你好 Hello\n", encoding="utf-8")
    return video


def _subtitle_codec(path: Path) -> str:
    completed = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "s:0",
            "-show_entries", "stream=codec_name", "-of", "default=nw=1:nk=1",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def test_soft_embed_writes_mov_text_for_a_spaced_unicode_path(tmp_path: Path):
    if shutil.which("ffprobe") is None:
        pytest.skip("ffprobe is not installed")
    video = _make_source(tmp_path)
    srt = video.with_name("字幕.srt")
    output = video.with_name("clip.soft.mp4")
    result = runner.invoke(
        typer_app,
        [str(video), str(srt), "-o", str(output), "--mode", "soft", "--json-output"],
    )
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "success"
    assert output.is_file()
    assert _subtitle_codec(output) == "mov_text"


def test_soft_mkv_writes_subrip_stream(tmp_path: Path):
    if shutil.which("ffprobe") is None:
        pytest.skip("ffprobe is not installed")
    video = _make_source(tmp_path)
    output = tmp_path / "out.mkv"
    result = runner.invoke(
        typer_app,
        [str(video), str(video.with_name("字幕.srt")), str(output), "--mode", "soft"],
    )
    assert result.exit_code == 0, result.stderr
    assert result.stdout.strip() == str(output.resolve())
    assert _subtitle_codec(output) == "subrip"


def test_burn_runs_when_the_subtitles_filter_exists(tmp_path: Path):
    ffmpeg = _ffmpeg()
    if not has_subtitles_filter(ffmpeg):
        pytest.skip("this ffmpeg has no subtitles filter (libass)")
    video = _make_source(tmp_path)
    srt = video.with_name("字幕.srt")
    output = tmp_path / "burned.mp4"
    result = runner.invoke(
        typer_app,
        [
            str(video), str(srt), "-o", str(output),
            "--preset", "ultrafast", "--crf", "30", "--font", "",
        ],
    )
    assert result.exit_code == 0, result.stderr
    assert output.is_file()
    assert _subtitle_codec(output) == ""
