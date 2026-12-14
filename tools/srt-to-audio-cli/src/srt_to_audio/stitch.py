"""Join per-cue WAV clips with silence so starts follow the SRT clock."""

from __future__ import annotations

import wave
from dataclasses import dataclass
from pathlib import Path

from srt_to_audio.errors import ToolError
from srt_to_audio.timeline import Silence, Speech, plan_timeline


@dataclass(frozen=True)
class WavClip:
    channels: int
    width: int
    rate: int
    frames: bytes

    @property
    def nframes(self) -> int:
        width = self.width * self.channels
        if width == 0:
            return 0
        return len(self.frames) // width


@dataclass(frozen=True)
class StitchResult:
    duration_ms: int
    shifted_cues: int
    sample_rate: int


def ms_to_frames(ms: int, rate: int) -> int:
    return int(round(ms * rate / 1000))


def load_wav(path: Path) -> WavClip:
    try:
        handle = wave.open(str(path), "rb")
    except (wave.Error, EOFError) as err:
        raise ToolError(1, f"无法读取朗读音频：{path.name}") from err
    with handle:
        return WavClip(
            channels=handle.getnchannels(),
            width=handle.getsampwidth(),
            rate=handle.getframerate(),
            frames=handle.readframes(handle.getnframes()),
        )


def stitch_clips(
    start_ms: list[int],
    end_ms: int,
    clips: list[WavClip],
    dest: Path,
) -> StitchResult:
    if not clips:
        raise ToolError(2, "字幕里没有可朗读的文字")
    if len(start_ms) != len(clips):
        raise ToolError(1, "朗读条数和时间轴不一致")
    first = clips[0]
    if first.rate <= 0 or first.width <= 0 or first.channels <= 0:
        raise ToolError(1, "朗读音频格式无效")
    for clip in clips[1:]:
        if (clip.channels, clip.width, clip.rate) != (first.channels, first.width, first.rate):
            raise ToolError(1, "各条朗读的音频格式不一致")
    pieces, shifted = plan_timeline(
        [ms_to_frames(start, first.rate) for start in start_ms],
        [clip.nframes for clip in clips],
        end_frame=ms_to_frames(end_ms, first.rate),
    )
    frame_bytes = first.width * first.channels
    total_frames = 0
    with wave.open(str(dest), "wb") as out:
        out.setnchannels(first.channels)
        out.setsampwidth(first.width)
        out.setframerate(first.rate)
        for piece in pieces:
            if isinstance(piece, Silence):
                out.writeframes(b"\x00" * (piece.frames * frame_bytes))
                total_frames += piece.frames
                continue
            clip = clips[piece.index]
            out.writeframes(clip.frames)
            total_frames += clip.nframes
    duration_ms = int(round(total_frames * 1000 / first.rate))
    return StitchResult(duration_ms=duration_ms, shifted_cues=shifted, sample_rate=first.rate)
