import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from video_extract_audio.cli import typer_app
from video_extract_audio.command import locate_ffmpeg_executable

runner = CliRunner()


def _touch(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")
    return path


def test_help_is_bilingual_and_names_both_commands():
    result = runner.invoke(typer_app, ["--help"])
    assert result.exit_code == 0
    text = result.stdout
    assert "video-extract-audio" in text
    assert "vea" in text
    assert "wav" in text
    assert "mp3" in text
    assert "192k" in text
    assert "Arguments:" in text
    assert "Options:" in text


def test_chinese_help_follows_env():
    env = os.environ.copy()
    env["VEA_CLI_LANG"] = "zh"
    env["PYTHONPATH"] = str(Path(__file__).parents[1] / "src")
    completed = subprocess.run(
        [sys.executable, "-m", "video_extract_audio", "--help"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert completed.returncode == 0
    assert "流程" in completed.stdout
    assert "Workflow" not in completed.stdout
    assert "wav" in completed.stdout


def test_dry_run_wav_prints_pcm_command(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(
        "video_extract_audio.cli.locate_ffmpeg_executable",
        lambda name: "ffmpeg",
    )
    video = _touch(tmp_path / "clip.mp4")
    output = tmp_path / "out.wav"
    result = runner.invoke(typer_app, [str(video), "-o", str(output), "--dry-run"])
    assert result.exit_code == 0, result.stderr
    assert "pcm_s16le" in result.stdout
    assert "-vn" in result.stdout
    assert "0:a:0" in result.stdout
    assert not output.exists()


def test_dry_run_mp3_uses_suffix_and_bitrate(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(
        "video_extract_audio.cli.locate_ffmpeg_executable",
        lambda name: "ffmpeg",
    )
    video = _touch(tmp_path / "clip.mp4")
    output = tmp_path / "out.mp3"
    result = runner.invoke(
        typer_app,
        [str(video), str(output), "--bitrate", "128k", "--dry-run", "--json-output"],
    )
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "dry-run"
    assert payload["format"] == "mp3"
    assert payload["audio_codec"] == "libmp3lame"
    assert payload["bitrate"] == "128k"
    assert payload["ffmpeg"][payload["ffmpeg"].index("-b:a") + 1] == "128k"
    assert not output.exists()


def test_omitted_output_defaults_beside_the_video(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(
        "video_extract_audio.cli.locate_ffmpeg_executable",
        lambda name: "ffmpeg",
    )
    video = _touch(tmp_path / "demo.mov")
    result = runner.invoke(typer_app, [str(video), "--format", "mp3", "--dry-run", "--json-output"])
    assert result.exit_code == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["output"] == str((tmp_path / "demo.mp3").resolve())


def test_wav_rejects_bitrate(tmp_path: Path):
    video = _touch(tmp_path / "clip.mp4")
    result = runner.invoke(typer_app, [str(video), "--bitrate", "192k", "--dry-run"])
    assert result.exit_code == 2
    assert "码率" in result.stderr


def test_missing_video_is_usage_error(tmp_path: Path):
    result = runner.invoke(typer_app, [str(tmp_path / "missing.mp4"), "--json-errors"])
    assert result.exit_code == 2
    payload = json.loads(result.stderr)
    assert payload["status"] == "error"
    assert "视频不存在" in payload["error"]


def test_existing_output_requires_force(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(
        "video_extract_audio.cli.locate_ffmpeg_executable",
        lambda name: "ffmpeg",
    )
    video = _touch(tmp_path / "clip.mp4")
    output = _touch(tmp_path / "out.wav")
    result = runner.invoke(typer_app, [str(video), "-o", str(output), "--dry-run"])
    assert result.exit_code == 2
    assert "输出已存在" in result.stderr


def test_format_suffix_mismatch(tmp_path: Path):
    video = _touch(tmp_path / "clip.mp4")
    result = runner.invoke(
        typer_app,
        [str(video), "-o", str(tmp_path / "out.mp3"), "--format", "wav"],
    )
    assert result.exit_code == 2
    assert "不一致" in result.stderr


def _ffmpeg() -> str:
    try:
        return locate_ffmpeg_executable("ffmpeg")
    except Exception:
        pytest.skip("ffmpeg is not installed")
        return ""


def _audio_codec(path: Path) -> str:
    completed = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=codec_name",
            "-of",
            "default=nw=1:nk=1",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def _make_video(directory: Path, *, audio: bool) -> Path:
    folder = directory / "我的 视频"
    folder.mkdir()
    video = folder / "clip.mp4"
    command = [
        _ffmpeg(),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=160x120:d=0.4",
    ]
    if audio:
        command.extend(["-f", "lavfi", "-i", "sine=frequency=440:duration=0.4", "-shortest"])
    command.extend(["-c:v", "libx264", "-preset", "ultrafast"])
    if audio:
        command.extend(["-c:a", "aac"])
    command.append(str(video))
    subprocess.run(command, check=True)
    return video


def test_extracts_wav_and_mp3(tmp_path: Path):
    if shutil.which("ffprobe") is None:
        pytest.skip("ffprobe is not installed")
    video = _make_video(tmp_path, audio=True)
    wav = tmp_path / "out.wav"
    mp3 = video.with_name("clip.mp3")
    wav_result = runner.invoke(typer_app, [str(video), "-o", str(wav), "--json-output"])
    assert wav_result.exit_code == 0, wav_result.stderr
    assert json.loads(wav_result.stdout)["format"] == "wav"
    assert wav.is_file()
    assert _audio_codec(wav) == "pcm_s16le"

    mp3_result = runner.invoke(typer_app, [str(video), "--format", "mp3", "--bitrate", "128"])
    assert mp3_result.exit_code == 0, mp3_result.stderr
    assert mp3_result.stdout.strip() == str(mp3.resolve())
    assert _audio_codec(mp3) == "mp3"


def test_video_without_audio_is_rejected(tmp_path: Path):
    if shutil.which("ffprobe") is None:
        pytest.skip("ffprobe is not installed")
    video = _make_video(tmp_path, audio=False)
    result = runner.invoke(typer_app, [str(video), "-o", str(tmp_path / "out.wav"), "--json-errors"])
    assert result.exit_code == 2
    payload = json.loads(result.stderr)
    assert "没有音频" in payload["error"]
    assert not (tmp_path / "out.wav").exists()
