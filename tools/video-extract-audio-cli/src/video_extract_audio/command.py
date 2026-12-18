"""Build the ffmpeg argv that copies a video's audio into wav or mp3."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from video_extract_audio.errors import ToolError

FORMATS = ("wav", "mp3")
CODECS = {"wav": "pcm_s16le", "mp3": "libmp3lame"}
DEFAULT_MP3_BITRATE = "192k"
_BITRATE_NUMBER = re.compile(r"^([1-9]\d*)k?$")


@dataclass(frozen=True)
class ExtractPlan:
    ffmpeg: str
    video: Path
    output: Path
    audio_format: str
    overwrite: bool = False
    bitrate: str = DEFAULT_MP3_BITRATE
    track: int = 0


def locate_ffmpeg_executable(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    candidate = Path(name).expanduser()
    if candidate.is_file():
        return str(candidate.resolve())
    raise ToolError(2, "找不到 ffmpeg。请先安装并加入 PATH。")


def default_output_path(video: Path, audio_format: str) -> Path:
    if audio_format not in FORMATS:
        raise ToolError(2, "格式只能是 wav 或 mp3")
    return video.with_name(f"{video.stem}.{audio_format}")


def resolve_format(audio_format: str | None, output: Path | None) -> str:
    chosen = audio_format.lower() if audio_format else None
    if chosen is not None and chosen not in FORMATS:
        raise ToolError(2, "格式只能是 wav 或 mp3")
    suffix = ""
    if output is not None and output.suffix:
        suffix = output.suffix.lower().lstrip(".")
        if suffix not in FORMATS:
            raise ToolError(2, "输出扩展名只能是 .wav 或 .mp3")
        if chosen is not None and suffix != chosen:
            raise ToolError(2, f"输出扩展名是 .{suffix}，和 --format {chosen} 不一致")
    if chosen is not None:
        return chosen
    if suffix in FORMATS:
        return suffix
    return "wav"


def apply_format_suffix(output: Path, audio_format: str) -> Path:
    if output.suffix:
        return output
    return output.with_name(f"{output.name}.{audio_format}")


def normalize_bitrate(value: str) -> str:
    match = _BITRATE_NUMBER.fullmatch(value.strip().lower())
    if match is None:
        raise ToolError(2, "码率写成 192k 这种形式")
    kbps = int(match.group(1))
    if kbps < 32 or kbps > 320:
        raise ToolError(2, "mp3 码率须在 32k 到 320k 之间")
    return f"{kbps}k"


def codec_for(audio_format: str) -> str:
    try:
        return CODECS[audio_format]
    except KeyError as err:
        raise ToolError(2, "格式只能是 wav 或 mp3") from err


def build_ffmpeg_command(plan: ExtractPlan) -> list[str]:
    if plan.track < 0:
        raise ToolError(2, "音频轨序号不能为负")
    command = [
        plan.ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-y" if plan.overwrite else "-n",
        "-i",
        str(plan.video),
        "-vn",
        "-map",
        f"0:a:{plan.track}",
        "-c:a",
        codec_for(plan.audio_format),
    ]
    if plan.audio_format == "mp3":
        command.extend(["-b:a", plan.bitrate])
    command.append(str(plan.output))
    return command


def ffprobe_executable(ffmpeg: str) -> str | None:
    sibling = Path(ffmpeg).with_name("ffprobe")
    if sibling.is_file():
        return str(sibling)
    return shutil.which("ffprobe")


def audio_stream_count(ffmpeg: str, video: Path) -> int | None:
    """How many audio streams the file has. None when ffprobe is missing."""
    probe = ffprobe_executable(ffmpeg)
    if probe is None:
        return None
    completed = subprocess.run(
        [
            probe,
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=index",
            "-of",
            "csv=p=0",
            str(video),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or "").strip()
        message = "无法读取视频"
        if detail:
            message = f"{message}：{detail}"
        raise ToolError(1, message)
    return len([line for line in completed.stdout.splitlines() if line.strip()])


def ensure_audio_track(ffmpeg: str, video: Path, track: int) -> None:
    count = audio_stream_count(ffmpeg, video)
    if count is None:
        return
    if count == 0:
        raise ToolError(2, "视频里没有音频")
    if track >= count:
        raise ToolError(2, f"音频轨 {track} 不存在，这个视频有 {count} 条音频")
