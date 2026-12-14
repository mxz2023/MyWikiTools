"""Place each spoken cue on a sample timeline."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Silence:
    frames: int


@dataclass(frozen=True)
class Speech:
    index: int


def plan_timeline(
    start_frames: list[int],
    lengths: list[int],
    *,
    end_frame: int | None = None,
) -> tuple[list[Silence | Speech], int]:
    """Return pieces and how many cues started later than their SRT time.

    A cue starts at its timestamp when the previous speech has already finished.
    Otherwise it starts as soon as the previous speech ends. Silence is inserted
    for the gap. When the last cue finishes early, silence is added up to its
    end timestamp. Speech is never trimmed or sped up.
    """
    if len(start_frames) != len(lengths):
        raise ValueError("start_frames and lengths must have the same length")
    cursor = 0
    shifted = 0
    pieces: list[Silence | Speech] = []
    for index, (start, length) in enumerate(zip(start_frames, lengths)):
        if length < 0:
            raise ValueError("length must be >= 0")
        if start > cursor:
            pieces.append(Silence(start - cursor))
            cursor = start
        elif start < cursor:
            shifted += 1
        pieces.append(Speech(index))
        cursor += length
    if end_frame is not None and end_frame > cursor:
        pieces.append(Silence(end_frame - cursor))
    return pieces, shifted
