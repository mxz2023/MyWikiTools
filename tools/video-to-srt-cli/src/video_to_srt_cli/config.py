"""Locations, file types, and environment overrides.

Finished subtitles use VIDEO_TO_SRT_LIBRARY, or ~/MyResource.
In-progress files use VIDEO_TO_SRT_CACHE, else $XDG_CACHE_HOME/video-to-srt,
else ~/.cache/video-to-srt.

The current registrations hear English and write zh, en, or both. Another
spoken language or SRT shape is a registration, not a change to this file.
"""
import os
import re
from pathlib import Path

SOURCE_LANGUAGE = "en"

VIDEO_EXTENSIONS = {
    ".mp4", ".mkv", ".mov", ".m4v", ".avi", ".webm",
    ".ts", ".m2ts", ".wmv", ".flv", ".mpg", ".mpeg",
}
SUBTITLE_DIR = "字幕"
LIBRARY_ENV = "VIDEO_TO_SRT_LIBRARY"
CACHE_ENV = "VIDEO_TO_SRT_CACHE"

def library_root(root: Path | None = None) -> Path:
    """Return the folder that stores finished SRT files.

    Pass ``root`` from tests or callers. Otherwise ``VIDEO_TO_SRT_LIBRARY``
    overrides ``~/MyResource``.
    """
    if root is not None:
        return Path(root)
    override = os.getenv(LIBRARY_ENV)
    if override:
        return Path(override).expanduser()
    return Path.home() / "MyResource"

def cache_root() -> Path:
    """Return the folder for in-progress transcripts. Finished SRT files do not go here."""
    override = os.getenv(CACHE_ENV)
    if override:
        return Path(override).expanduser()
    xdg = os.getenv("XDG_CACHE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".cache"
    return base / "video-to-srt"


def _path_component(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("._")
    return cleaned or "default"

def iter_videos(directory: Path):
    """Yield video files under ``directory`` recursively, in sorted path order."""
    for path in sorted(directory.rglob("*")):
        if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS:
            yield path
