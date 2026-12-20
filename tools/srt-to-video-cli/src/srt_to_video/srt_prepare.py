"""Adjust SRT for burn-in: clause splits and line wrapping."""

from __future__ import annotations

import re
from dataclasses import dataclass

_CLAUSE_END = frozenset("，。！？；")
_MIN_CLAUSE_CHARS = 4
_MIN_SUBCUE_SECONDS = 0.6


@dataclass(frozen=True)
class SrtCue:
    start: float
    end: float
    text: str


def parse_srt(content: str) -> list[SrtCue]:
    content = content.replace("\r\n", "\n").strip()
    if not content:
        return []
    blocks = re.split(r"\n\s*\n", content)
    cues: list[SrtCue] = []
    time_re = re.compile(
        r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*"
        r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
    )
    for block in blocks:
        lines = [line.strip() for line in block.split("\n") if line.strip()]
        if len(lines) < 2:
            continue
        if lines[0].isdigit():
            if len(lines) < 3:
                continue
            match = time_re.match(lines[1])
            text_lines = lines[2:]
        else:
            match = time_re.match(lines[0])
            text_lines = lines[1:]
        if not match:
            continue
        start = _time_to_seconds(match.group(1, 2, 3, 4))
        end = _time_to_seconds(match.group(5, 6, 7, 8))
        text = "\n".join(text_lines).strip()
        if text:
            cues.append(SrtCue(start=start, end=end, text=text))
    return cues


def format_srt(cues: list[SrtCue]) -> str:
    lines: list[str] = []
    for index, cue in enumerate(cues, start=1):
        lines.append(str(index))
        lines.append(f"{_seconds_to_timestamp(cue.start)} --> {_seconds_to_timestamp(cue.end)}")
        lines.append(cue.text)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def prepare_srt_for_burn(
    content: str,
    *,
    split_clauses: bool = True,
    wrap_chars: int = 18,
) -> tuple[str, int, int]:
    """Return adjusted SRT, clause-split count, and wrap count."""
    if wrap_chars < 8:
        raise ValueError("wrap_chars must be at least 8")
    cues = parse_srt(content)
    split_count = 0
    wrap_count = 0
    prepared: list[SrtCue] = []
    for cue in cues:
        expanded: list[SrtCue]
        parts = split_cue_clauses(cue.text) if split_clauses else [cue.text]
        if len(parts) > 1:
            split_count += len(parts) - 1
            expanded = subdivide_timing(cue, parts)
        else:
            expanded = [cue]
        for piece in expanded:
            wrapped, did_wrap = wrap_cue_lines(piece.text, wrap_chars)
            if did_wrap:
                wrap_count += 1
            prepared.append(SrtCue(start=piece.start, end=piece.end, text=wrapped))
    return format_srt(prepared), split_count, wrap_count


def split_cue_clauses(text: str) -> list[str]:
    text = text.strip()
    if not text:
        return [text]
    parts: list[str] = []
    current = ""
    for char in text:
        current += char
        if char in _CLAUSE_END and len(current.strip()) >= _MIN_CLAUSE_CHARS:
            parts.append(current.strip())
            current = ""
    if current.strip():
        parts.append(current.strip())
    if len(parts) <= 1:
        return [text]
    return parts


def subdivide_timing(cue: SrtCue, parts: list[str]) -> list[SrtCue]:
    duration = max(cue.end - cue.start, 0.0)
    weights = [max(len(part), 1) for part in parts]
    total = sum(weights)
    non_final = len(parts) - 1
    floor_fits = non_final > 0 and non_final * _MIN_SUBCUE_SECONDS < duration
    cursor = cue.start
    out: list[SrtCue] = []
    for index, (part, weight) in enumerate(zip(parts, weights)):
        if index == non_final:
            end = cue.end
        else:
            share = duration * weight / total
            end = cursor + share
            if floor_fits and cursor + _MIN_SUBCUE_SECONDS < cue.end:
                end = max(end, cursor + _MIN_SUBCUE_SECONDS)
            if end >= cue.end:
                end = cursor + share
            end = min(end, cue.end)
        out.append(SrtCue(start=cursor, end=end, text=part))
        cursor = end
    if out:
        out[-1] = SrtCue(start=out[-1].start, end=cue.end, text=out[-1].text)
    return out


def wrap_cue_lines(text: str, max_chars: int) -> tuple[str, bool]:
    if "\n" in text:
        return text, False
    flat = text.replace("\n", "")
    if len(flat) <= max_chars:
        return text, False
    lines: list[str] = []
    rest = flat
    while len(rest) > max_chars:
        take = max_chars
        leftover = len(rest) - take
        if leftover == 1 and take > 1:
            take -= 1
        lines.append(rest[:take])
        rest = rest[take:]
    if rest:
        lines.append(rest)
    if len(lines) <= 1:
        return text, False
    return "\n".join(lines), True


def _time_to_seconds(groups: tuple[str, str, str, str]) -> float:
    hours, minutes, seconds, millis = (int(part) for part in groups)
    return hours * 3600 + minutes * 60 + seconds + millis / 1000.0


def _seconds_to_timestamp(seconds: float) -> str:
    millis = int(round(max(seconds, 0.0) * 1000))
    hours, rem = divmod(millis, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"