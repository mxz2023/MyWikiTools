"""Build the ffmpeg argv for burn-in or soft subtitle embedding.

The subtitles filter parses the filename inside the filter graph. Paths are
not passed through a shell. Backslashes that are Windows separators are
normalized to forward slashes first. Characters that the filter graph or the
filter option parser treat as special are then escaped with a single
backslash: backslash, colon, quote, comma, semicolon, brackets, equals, and
space. That keeps drive letters (``C:``), macOS colons, and spaces inside the
filename.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from srt_to_video.errors import ToolError

X264_FAMILY = {"libx264", "libx265"}
PRESETS = (
    "ultrafast",
    "superfast",
    "veryfast",
    "faster",
    "fast",
    "medium",
    "slow",
    "slower",
    "veryslow",
)
SOFT_CODECS = {
    ".mp4": "mov_text",
    ".m4v": "mov_text",
    ".mov": "mov_text",
    ".mkv": "srt",
    ".webm": "webvtt",
}
_TOKEN = re.compile(r"^[A-Za-z0-9_\-]+$")
_LANGUAGE = re.compile(r"^[A-Za-z]{2,3}$")
_FILTER_SPECIALS = set("\\:' ,;[]=")
# libass margins in script pixels; SRT play resolution follows the video size.
DEFAULT_BURN_MARGIN_LR = 40
DEFAULT_BURN_MARGIN_V = 12
DEFAULT_BURN_FONT_SIZE = 16
_MAX_BURN_MARGIN = 2000


@dataclass(frozen=True)
class MergePlan:
    ffmpeg: str
    video: Path
    srt: Path
    output: Path
    mode: str
    overwrite: bool = False
    video_codec: str = "libx264"
    audio_codec: str = "copy"
    crf: int = 20
    preset: str = "medium"
    font: str | None = None
    fonts_dir: Path | None = None
    margin_l: int = DEFAULT_BURN_MARGIN_LR
    margin_r: int = DEFAULT_BURN_MARGIN_LR
    margin_v: int = DEFAULT_BURN_MARGIN_V
    font_size: int = DEFAULT_BURN_FONT_SIZE
    play_size: tuple[int, int] | None = None
    subtitle_codec: str | None = None
    subtitle_language: str = "chi"


def escape_filter_path_text(text: str) -> str:
    """Escape a path string for ffmpeg's subtitles filter (no shell)."""
    if _is_windows_path(text):
        text = text.replace("\\", "/")
    escaped: list[str] = []
    for char in text:
        if char in _FILTER_SPECIALS:
            escaped.append("\\")
        escaped.append(char)
    return "".join(escaped)


def escape_subtitles_filter_path(path: Path) -> str:
    """Escape an absolute path for the subtitles filter."""
    return escape_filter_path_text(str(path.expanduser().resolve()))


def chars_for_video_width(width: int, font_size: int, margin_l: int, margin_r: int) -> int:
    """How many CJK characters fit on one line inside the side margins."""
    usable = width - margin_l - margin_r
    if font_size <= 0 or usable < font_size:
        return 8
    return max(8, usable // font_size)


def default_font() -> str | None:
    if sys.platform == "darwin":
        return "PingFang SC"
    if sys.platform == "win32":
        return "Microsoft YaHei"
    return None


VIDEO_DIR = "视频"
LIBRARY_ENV = "VIDEO_TO_SRT_LIBRARY"


def library_root() -> Path:
    """Same finished-file root as vts: VIDEO_TO_SRT_LIBRARY, else ~/MyResource."""
    override = os.getenv(LIBRARY_ENV)
    if override:
        return Path(override).expanduser()
    return Path.home() / "MyResource"


def default_output_path(video: Path, library: Path | None = None) -> Path:
    suffix = video.suffix if video.suffix else ".mp4"
    root = library if library is not None else library_root()
    return (root / VIDEO_DIR / f"{video.stem}.subtitled{suffix}").expanduser()


def burn_ffmpeg_candidates() -> list[Path]:
    home = Path.home()
    return [
        home / "Library/Application Support/bilibili/ffmpeg/ffmpeg",
        Path("/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg"),
        Path("/usr/local/opt/ffmpeg-full/bin/ffmpeg"),
    ]


def locate_ffmpeg_executable(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    candidate = Path(name).expanduser()
    if candidate.is_file():
        return str(candidate.resolve())
    raise ToolError(2, "找不到 ffmpeg。请先安装并加入 PATH。")


def resolve_ffmpeg(name: str, *, need_subtitles: bool = False) -> str:
    primary = locate_ffmpeg_executable(name)
    if not need_subtitles or has_subtitles_filter(primary):
        return primary
    explicit_path = Path(name).expanduser().is_file()
    if not explicit_path:
        for candidate in burn_ffmpeg_candidates():
            if not candidate.is_file():
                continue
            path = str(candidate.resolve())
            if path != primary and has_subtitles_filter(path):
                return path
    ensure_subtitles_filter(primary)
    return primary


def has_subtitles_filter(ffmpeg: str) -> bool:
    completed = subprocess.run(
        [ffmpeg, "-hide_banner", "-filters"],
        check=False,
        capture_output=True,
        text=True,
    )
    for line in completed.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "subtitles":
            return True
    return False


def ensure_subtitles_filter(ffmpeg: str) -> None:
    if has_subtitles_filter(ffmpeg):
        return
    raise ToolError(
        2,
        "当前 ffmpeg 没有 subtitles 滤镜，无法烧录。"
        "请安装带 libass 的 ffmpeg（Homebrew 可用 ffmpeg-full），或改用 --mode soft。",
    )


def build_ffmpeg_command(plan: MergePlan) -> list[str]:
    if plan.mode == "burn":
        return _burn_command(plan)
    if plan.mode == "soft":
        return _soft_command(plan)
    raise ToolError(2, "mode 只能是 burn 或 soft")


def probe_video_size(ffmpeg: str, video: Path) -> tuple[int, int] | None:
    ffprobe = Path(ffmpeg).with_name("ffprobe")
    binary = str(ffprobe) if ffprobe.is_file() else shutil.which("ffprobe")
    if not binary:
        return None
    completed = subprocess.run(
        [
            binary,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=p=0:s=x",
            str(video),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    text = completed.stdout.strip()
    if "x" not in text:
        return None
    width_text, height_text = text.split("x", 1)
    try:
        width, height = int(width_text), int(height_text)
    except ValueError:
        return None
    if width <= 0 or height <= 0:
        return None
    return width, height


def burn_force_style(
    font: str | None,
    margin_l: int,
    margin_r: int,
    margin_v: int,
    font_size: int,
) -> str:
    _validate_burn_margin(margin_l, "左边距")
    _validate_burn_margin(margin_r, "右边距")
    _validate_burn_margin(margin_v, "底边距")
    if not 8 <= font_size <= 96:
        raise ToolError(2, "字号须在 8 到 96 之间")
    style: list[str] = [
        "Alignment=2",
        "WrapStyle=0",
        f"Fontsize={font_size}",
        f"MarginL={margin_l}",
        f"MarginR={margin_r}",
        f"MarginV={margin_v}",
    ]
    if font:
        if any(char in font for char in "\n\r"):
            raise ToolError(2, "字体名不能换行")
        safe = font.replace("\\", r"\\").replace("'", r"\'")
        style.insert(0, f"FontName={safe}")
    return ",".join(style)


def burn_video_filter(
    srt: Path,
    font: str | None,
    fonts_dir: Path | None,
    *,
    margin_l: int,
    margin_r: int,
    margin_v: int,
    font_size: int = DEFAULT_BURN_FONT_SIZE,
    play_size: tuple[int, int] | None = None,
) -> str:
    parts = [f"subtitles={escape_subtitles_filter_path(srt)}", "charenc=UTF-8"]
    if fonts_dir is not None:
        parts.append("fontsdir=" + escape_subtitles_filter_path(fonts_dir))
    if play_size is not None:
        parts.append(f"original_size={play_size[0]}x{play_size[1]}")
    force = burn_force_style(font, margin_l, margin_r, margin_v, font_size)
    parts.append(f"force_style='{force}'")
    return ":".join(parts)


def _burn_command(plan: MergePlan) -> list[str]:
    _require_token(plan.video_codec, "视频编码器")
    _require_token(plan.audio_codec, "音频编码器")
    if plan.video_codec == "copy":
        raise ToolError(2, "烧录必须重编码视频，不能使用 --video-codec copy")
    if not 0 <= plan.crf <= 51:
        raise ToolError(2, "crf 必须在 0 到 51 之间")
    command = _base(plan) + [
        "-i",
        str(plan.video),
        "-map",
        "0:v:0",
        "-map",
        "0:a?",
        "-vf",
        burn_video_filter(
            plan.srt,
            plan.font,
            plan.fonts_dir,
            margin_l=plan.margin_l,
            margin_r=plan.margin_r,
            margin_v=plan.margin_v,
            font_size=plan.font_size,
            play_size=plan.play_size,
        ),
        "-c:v",
        plan.video_codec,
    ]
    if plan.video_codec in X264_FAMILY:
        if plan.preset not in PRESETS:
            raise ToolError(2, "preset 必须是 " + "、".join(PRESETS))
        command += ["-preset", plan.preset, "-crf", str(plan.crf)]
    command += ["-pix_fmt", "yuv420p", "-c:a", plan.audio_codec]
    _maybe_faststart(command, plan.output)
    command.append(str(plan.output))
    return command


def _soft_command(plan: MergePlan) -> list[str]:
    codec = plan.subtitle_codec or SOFT_CODECS.get(plan.output.suffix.lower())
    if not codec:
        raise ToolError(
            2,
            "软字幕不支持这个扩展名。请使用 mp4、mov、m4v、mkv 或 webm，或用 --subtitle-codec 指定。",
        )
    _require_token(codec, "字幕编码")
    if not _LANGUAGE.fullmatch(plan.subtitle_language):
        raise ToolError(2, "字幕语言需为 2 到 3 个英文字母，例如 chi 或 eng")
    command = _base(plan) + [
        "-i",
        str(plan.video),
        "-i",
        str(plan.srt),
        "-map",
        "0:v:0",
        "-map",
        "0:a?",
        "-map",
        "1:0",
        "-c",
        "copy",
        "-c:s",
        codec,
        "-metadata:s:s:0",
        f"language={plan.subtitle_language}",
        "-disposition:s:0",
        "default",
    ]
    _maybe_faststart(command, plan.output)
    command.append(str(plan.output))
    return command


def subtitle_codec_for(plan: MergePlan) -> str | None:
    if plan.mode != "soft":
        return None
    return plan.subtitle_codec or SOFT_CODECS.get(plan.output.suffix.lower())


def _base(plan: MergePlan) -> list[str]:
    return [
        plan.ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-y" if plan.overwrite else "-n",
    ]


def _maybe_faststart(command: list[str], output: Path) -> None:
    if output.suffix.lower() in {".mp4", ".m4v", ".mov"}:
        command += ["-movflags", "+faststart"]


def _require_token(value: str, label: str) -> None:
    if not _TOKEN.fullmatch(value):
        raise ToolError(2, f"{label}含有不能传给 ffmpeg 的字符")


def _validate_burn_margin(value: int, label: str) -> None:
    if not 0 <= value <= _MAX_BURN_MARGIN:
        raise ToolError(2, f"{label}须在 0 到 {_MAX_BURN_MARGIN} 之间")


def _is_windows_path(text: str) -> bool:
    if text.startswith("\\\\"):
        return True
    return len(text) >= 3 and text[1] == ":" and text[2] in "\\/"
