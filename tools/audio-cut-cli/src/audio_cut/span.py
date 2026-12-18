"""Turn a start plus an end, or a start plus a length, into one span."""

from __future__ import annotations

import re

from audio_cut.errors import ToolError

_CLOCK = re.compile(r"^(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)$")
_WORDS = re.compile(r"^(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m)?(?:(\d+(?:\.\d+)?)s)?$")
_SECONDS = re.compile(r"^(\d+(?:\.\d+)?)s?$")


def parse_time(text: str) -> float:
    raw = text.strip().replace(",", ".")
    if not raw:
        raise ToolError(2, "时间不能为空")
    if raw.startswith("-"):
        raise ToolError(2, f"时间不能是负数：{text}")
    clock = _CLOCK.fullmatch(raw)
    if clock:
        hours = int(clock.group(1) or 0)
        minutes = int(clock.group(2))
        seconds = float(clock.group(3))
        if clock.group(1) is not None and minutes >= 60:
            raise ToolError(2, f"分钟须小于 60：{text}")
        if seconds >= 60:
            raise ToolError(2, f"秒须小于 60：{text}")
        return hours * 3600 + minutes * 60 + seconds
    words = _WORDS.fullmatch(raw)
    if words and any(words.groups()):
        hours = float(words.group(1) or 0)
        minutes = float(words.group(2) or 0)
        seconds = float(words.group(3) or 0)
        return hours * 3600 + minutes * 60 + seconds
    plain = _SECONDS.fullmatch(raw)
    if plain:
        return float(plain.group(1))
    raise ToolError(2, f"无法识别时间：{text}。可用 90、90.5、1:30、1:02:03.5 或 1m30s。")


def resolve_span(start_text: str, end_text: str | None, duration_text: str | None) -> tuple[float, float]:
    if end_text is not None and duration_text is not None:
        raise ToolError(2, "终点和时长只能指定一个。")
    if end_text is None and duration_text is None:
        raise ToolError(2, "请指定终点（--end）或时长（--duration）。")
    start = parse_time(start_text)
    if end_text is not None:
        end = parse_time(end_text)
        if end <= start:
            raise ToolError(2, "终点必须晚于起点。")
        return start, end - start
    length = parse_time(duration_text or "")
    if length <= 0:
        raise ToolError(2, "时长必须大于 0。")
    return start, length


def format_seconds(value: float) -> str:
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return text or "0"
