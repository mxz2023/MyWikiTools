import wave
from pathlib import Path

from srt_to_audio.stitch import load_wav, ms_to_frames, stitch_clips


def _wav(path: Path, ms: int, rate: int = 22050) -> None:
    frames = ms_to_frames(ms, rate)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x01\x00" * frames)


def test_stitch_pads_gaps_and_the_final_cue_end(tmp_path: Path):
    first = tmp_path / "a.wav"
    second = tmp_path / "b.wav"
    _wav(first, 500)
    _wav(second, 500)
    out = tmp_path / "out.wav"
    result = stitch_clips([0, 2000], 3000, [load_wav(first), load_wav(second)], out)
    assert result.shifted_cues == 0
    assert result.duration_ms == 3000
    with wave.open(str(out), "rb") as handle:
        assert handle.getframerate() == 22050
        assert handle.getnframes() == ms_to_frames(3000, 22050)


def test_stitch_shifts_when_speech_runs_past_the_next_cue(tmp_path: Path):
    first = tmp_path / "a.wav"
    second = tmp_path / "b.wav"
    _wav(first, 1000)
    _wav(second, 500)
    out = tmp_path / "out.wav"
    result = stitch_clips([0, 500], 900, [load_wav(first), load_wav(second)], out)
    assert result.shifted_cues == 1
    assert result.duration_ms == 1500
