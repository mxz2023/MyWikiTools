"""Tone is the ending punctuation of one cue. Delivery is the rate and pitch for that tone."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Tone(Enum):
    chat = "chat"
    question = "question"
    bright = "bright"
    soft = "soft"


@dataclass(frozen=True)
class Delivery:
    rate: str
    pitch: str


# edge-tts 7.4.2 has no style argument. Pitch and rate are the delivery it accepts.
DELIVERY: dict[Tone, Delivery] = {
    Tone.chat: Delivery("-5%", "+0Hz"),
    Tone.question: Delivery("+0%", "+8Hz"),
    Tone.bright: Delivery("+8%", "+4Hz"),
    Tone.soft: Delivery("-12%", "-4Hz"),
}


def infer_tone(text: str) -> Tone:
    stripped = text.strip()
    if stripped.endswith("...") or stripped.endswith("…"):
        return Tone.soft
    if not stripped:
        return Tone.chat
    last = stripped[-1]
    if last in "？?":
        return Tone.question
    if last in "！!":
        return Tone.bright
    return Tone.chat
