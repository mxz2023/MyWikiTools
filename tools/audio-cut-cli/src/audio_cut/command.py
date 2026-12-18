"""ffmpeg command for cutting one audio span."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from audio_cut.errors import ToolError
from audio_cut.span import format_seconds

LIBRARY_ENV = "VIDEO_TO_SRT_LIBRARY"
AUDIO_DIR = "音频"
_END_SLACK_SECONDS = 0.05

# suffix -> (codec, extra args). Re-encode so the cut lands on the requested sample.
ENCODERS: dict[str, tuple[str, list[str]]] = {
    ".wav": ("pcm_s16le", []),
    ".aif": ("pcm_s16be", []),
    ".aiff": ("pcm_s16be", []),
    ".caf": ("pcm_s16le", []),
    ".flac": ("flac", []),
    ".m4a": ("aac", ["-b:a", "192k", "-movflags", "+faststart"]),
    ".mp4": ("aac", ["-b:a", "192k", "-movflags", "+faststart"]),
    ".aac": ("aac", ["-b:a", "192k"]),
    ".mp3": ("libmp3lame", ["-q:a", "2"]),
    ".ogg": ("libvorbis", ["-q:a", "5"]),
    ".opus": ("libopus", ["-b:a", "96k"]),
}


def library_root() -> Path:
    override = os.getenv(LIBRARY_ENV)
    if override:
        return Path(override).expanduser()
    return Path.home() / "MyResource"


def default_output_path(source: Path, library: Path | None = None) -> Path:
    suffix = source.suffix.lower() if source.suffix.lower() in ENCODERS else ".m4a"
    root = library if library is not None else library_root()
    return (root / AUDIO_DIR / f"{source.stem}.cut{suffix}").expanduser()


def locate_ffmpeg(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    candidate = Path(name).expanduser()
    if candidate.is_file():
        return str(candidate.resolve())
    raise ToolError(2, "找不到 ffmpeg。请先安装并加入 PATH。")


def locate_ffprobe(ffmpeg: str) -> str:
    sibling = Path(ffmpeg).with_name("ffprobe")
    if sibling.is_file():
        return str(sibling)
    found = shutil.which("ffprobe")
    if found:
        return found
    raise ToolError(2, "找不到 ffprobe。它一般和 ffmpeg 一起安装。")


def encoder_args(suffix: str) -> list[str]:
    chosen = ENCODERS.get(suffix.lower())
    if chosen is None:
        supported = " ".join(sorted(ENCODERS))
        raise ToolError(2, f"不支持的输出格式 {suffix or '（无扩展名）'}。可用：{supported}")
    codec, extra = chosen
    return ["-c:a", codec, *extra]


def build_ffmpeg_command(
    *,
    ffmpeg: str,
    source: Path,
    destination: Path,
    start: float,
    duration: float,
    copy: bool,
    overwrite: bool,
) -> list[str]:
    command = [ffmpeg, "-hide_banner", "-nostdin"]
    if overwrite:
        command.append("-y")
    command += [
        "-i",
        str(source),
        "-ss",
        format_seconds(start),
        "-t",
        format_seconds(duration),
        "-vn",
        "-map",
        "0:a:0",
        "-avoid_negative_ts",
        "make_zero",
    ]
    if copy:
        command += ["-c:a", "copy"]
    else:
        command += encoder_args(destination.suffix)
    command.append(str(destination))
    return command


def probe_duration(ffprobe: str, source: Path) -> float:
    completed = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(source),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    text = (completed.stdout or "").strip()
    try:
        duration = float(text)
    except ValueError:
        duration = 0.0
    if completed.returncode != 0 or duration <= 0:
        raise ToolError(2, "读不到这段音频的时长。请确认文件能被 ffprobe 读取。")
    streams = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=index",
            "-of",
            "csv=p=0",
            str(source),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if not (streams.stdout or "").strip():
        raise ToolError(2, "文件里没有音轨。")
    return duration


def ensure_span_fits(start: float, duration: float, length: float) -> None:
    end = start + duration
    if start >= length:
        raise ToolError(
            2,
            f"起点 {format_seconds(start)} 秒不早于音频时长 {format_seconds(length)} 秒。",
        )
    if end > length + _END_SLACK_SECONDS:
        raise ToolError(
            2,
            f"截到 {format_seconds(end)} 秒，超过音频时长 {format_seconds(length)} 秒。",
        )
