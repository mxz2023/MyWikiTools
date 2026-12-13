from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Voice:
    name: str
    lang: str
    sample: str


class SpeechEngine(Protocol):
    def list_voices(self) -> list[Voice]:
        """Return voices this engine can speak with."""

    def speak(self, text: str, *, voice: str | None, rate: int | None) -> None:
        """Read text aloud. voice and rate None mean engine defaults."""
