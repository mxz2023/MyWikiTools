import wave
from pathlib import Path

import pytest

from srt_to_audio.errors import ToolError
from srt_to_audio.render import render_srt
from srt_to_audio.stitch import ms_to_frames


SRT = """1
00:00:00,000 --> 00:00:01,000
你好

2
00:00:02,000 --> 00:00:03,000
世界
"""


class _Result:
    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _write_wav(path: Path, ms: int) -> None:
    frames = ms_to_frames(ms, 22050)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(22050)
        handle.writeframes(b"\x01\x00" * frames)


def _which(name: str) -> str:
    return f"/usr/bin/{name}"


def test_dry_run_plans_default_aiff_without_speaking(tmp_path: Path):
    srt = tmp_path / "讲座.srt"
    srt.write_text(SRT, encoding="utf-8")
    calls = []

    def runner(*_args, **_kwargs):
        calls.append(_args)
        raise AssertionError("dry-run must not speak")

    payload = render_srt(
        srt,
        None,
        force=False,
        dry_run=True,
        voice="Tingting",
        rate=180,
        engine="say",
        show_progress=False,
        which=_which,
        runner=runner,
        platform="darwin",
    )
    assert calls == []
    assert payload["status"] == "dry-run"
    assert payload["output"].endswith("讲座.aiff")
    assert payload["cues"] == 2
    assert payload["voice"] == "Tingting"
    assert payload["say"][0:4] == ["say", "-v", "Tingting", "-r"]
    assert "--data-format=LEI16@22050" in payload["say"]
    assert not Path(payload["output"]).exists()


def test_render_joins_fake_speech_on_the_srt_clock(tmp_path: Path):
    srt = tmp_path / "讲座.srt"
    srt.write_text(SRT, encoding="utf-8")
    out = tmp_path / "讲座.wav"

    def runner(command, check=False, capture_output=False, text=False):
        del check, capture_output, text
        wav = Path(command[command.index("-o") + 1])
        cue = Path(command[command.index("-f") + 1]).read_text(encoding="utf-8")
        _write_wav(wav, 500)
        assert "你好" in cue or "世界" in cue
        assert "--file-format=WAVE" in command
        return _Result()

    payload = render_srt(
        srt,
        out,
        force=False,
        dry_run=False,
        voice="Tingting",
        rate=None,
        engine="say",
        show_progress=False,
        which=_which,
        runner=runner,
        platform="darwin",
    )
    assert payload["shifted_cues"] == 0
    assert payload["duration_ms"] == 3000
    assert out.is_file()
    with wave.open(str(out), "rb") as handle:
        assert handle.getnframes() == ms_to_frames(3000, 22050)


def test_missing_say_is_a_chinese_error(tmp_path: Path):
    srt = tmp_path / "a.srt"
    srt.write_text(SRT, encoding="utf-8")
    with pytest.raises(ToolError) as caught:
        render_srt(
            srt,
            tmp_path / "a.aiff",
            force=False,
            dry_run=True,
            voice="Tingting",
            rate=None,
            engine="say",
            which=lambda _name: None,
            platform="darwin",
        )
    assert caught.value.code == 3
    assert "找不到 say" in caught.value.message


def test_existing_output_needs_force(tmp_path: Path):
    srt = tmp_path / "a.srt"
    srt.write_text(SRT, encoding="utf-8")
    out = tmp_path / "a.aiff"
    out.write_bytes(b"keep")
    with pytest.raises(ToolError) as caught:
        render_srt(
            srt,
            out,
            force=False,
            dry_run=True,
            voice="Tingting",
            rate=None,
            engine="say",
            which=_which,
            platform="darwin",
        )
    assert caught.value.code == 2
    assert "加上 --force" in caught.value.message
    assert out.read_bytes() == b"keep"


def test_edge_dry_run_does_not_speak(tmp_path: Path):
    srt = tmp_path / "讲座.srt"
    srt.write_text(SRT, encoding="utf-8")

    def speaker(**_kwargs):
        raise AssertionError("dry-run must not speak")

    payload = render_srt(
        srt,
        tmp_path / "讲座.wav",
        force=False,
        dry_run=True,
        voice=None,
        rate=None,
        engine="edge",
        show_progress=False,
        which=_which,
        platform="darwin",
        speaker=speaker,
    )
    assert payload["engine"] == "edge"
    assert payload["voice"] == "zh-CN-XiaoxiaoNeural"
    assert payload["tones"] == {"chat": 2}
    assert payload["delivery"] == {"tone": "chat", "rate": "-5%", "pitch": "+0Hz"}
    assert "say" not in payload


def test_edge_rejects_say_rate_and_say_voice(tmp_path: Path):
    srt = tmp_path / "a.srt"
    srt.write_text(SRT, encoding="utf-8")
    with pytest.raises(ToolError) as caught:
        render_srt(
            srt,
            tmp_path / "a.wav",
            force=False,
            dry_run=True,
            voice=None,
            rate=180,
            engine="edge",
            which=_which,
            platform="darwin",
        )
    assert "只对 --engine say" in caught.value.message
    with pytest.raises(ToolError) as caught:
        render_srt(
            srt,
            tmp_path / "a.wav",
            force=False,
            dry_run=True,
            voice="Tingting",
            rate=None,
            engine="edge",
            which=_which,
            platform="darwin",
        )
    assert "XiaoxiaoNeural" in caught.value.message


def test_edge_joins_clips_from_a_fake_speaker(tmp_path: Path):
    srt = tmp_path / "讲座.srt"
    srt.write_text(
        "1\n00:00:00,000 --> 00:00:01,000\n你好吗？\n\n2\n00:00:02,000 --> 00:00:03,000\n太好了！\n",
        encoding="utf-8",
    )
    out = tmp_path / "讲座.wav"
    seen = []

    def speaker(*, index, text, wav_path, voice, tone):
        del index, voice
        seen.append((text, tone.value))
        _write_wav(wav_path, 500)

    payload = render_srt(
        srt,
        out,
        force=False,
        dry_run=False,
        voice=None,
        rate=None,
        engine="edge",
        show_progress=False,
        which=_which,
        platform="darwin",
        speaker=speaker,
    )
    assert seen == [("你好吗？", "question"), ("太好了！", "bright")]
    assert payload["shifted_cues"] == 0
    assert payload["duration_ms"] == 3000
    assert out.is_file()
