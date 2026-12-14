"""Read SubRip cues and the text that should be spoken."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

_TIME = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
)
_TAG = re.compile(r"</?[^>]+>")
_BRACE = re.compile(r"\{[^}]*\}")


@dataclass(frozen=True)
class Cue:
    start_ms: int
    end_ms: int
    text: str


def parse_srt(content: str) -> list[Cue]:
    content = content.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not content:
        return []
    cues: list[Cue] = []
    for block in re.split(r"\n\s*\n", content):
        lines = [line.strip() for line in block.split("\n") if line.strip()]
        if len(lines) < 2:
            continue
        if lines[0].isdigit():
            if len(lines) < 3:
                continue
            match = _TIME.search(lines[1])
            text_lines = lines[2:]
        else:
            match = _TIME.search(lines[0])
            text_lines = lines[1:]
        if not match:
            continue
        text = spoken_text("\n".join(text_lines))
        if not text:
            continue
        cues.append(
            Cue(
                start_ms=_to_ms(*match.group(1, 2, 3, 4)),
                end_ms=_to_ms(*match.group(5, 6, 7, 8)),
                text=text,
            )
        )
    return cues


def spoken_text(text: str) -> str:
    cleaned = html.unescape(text)
    cleaned = _TAG.sub("", cleaned)
    cleaned = _BRACE.sub("", cleaned)
    cleaned = cleaned.replace("\n", " ")
    cleaned = re.sub(r"[ \t]+", " ", cleaned).strip()
    return cleaned


def _to_ms(hours: str, minutes: str, seconds: str, millis: str) -> int:
    return ((int(hours) * 60 + int(minutes)) * 60 + int(seconds)) * 1000 + int(millis)
