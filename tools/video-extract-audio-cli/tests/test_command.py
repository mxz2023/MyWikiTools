from pathlib import Path

import pytest

from video_extract_audio.command import (
    ExtractPlan,
    apply_format_suffix,
    build_ffmpeg_command,
    default_output_path,
    normalize_bitrate,
    resolve_format,
)
from video_extract_audio.errors import ToolError


def test_default_output_sits_beside_the_video():
    video = Path("/tmp/clips/demo.mp4")
    assert default_output_path(video, "wav") == Path("/tmp/clips/demo.wav")
    assert default_output_path(video, "mp3") == Path("/tmp/clips/demo.mp3")


def test_format_follows_the_output_suffix():
    assert resolve_format(None, Path("talk.mp3")) == "mp3"
    assert resolve_format(None, Path("talk.wav")) == "wav"
    assert resolve_format(None, None) == "wav"


def test_format_and_suffix_must_agree():
    with pytest.raises(ToolError, match="不一致"):
        resolve_format("wav", Path("talk.mp3"))


def test_unknown_suffix_is_rejected():
    with pytest.raises(ToolError, match="扩展名"):
        resolve_format(None, Path("talk.aac"))


def test_missing_suffix_is_added():
    assert apply_format_suffix(Path("/tmp/out"), "mp3") == Path("/tmp/out.mp3")
    assert apply_format_suffix(Path("/tmp/out.wav"), "wav") == Path("/tmp/out.wav")


def test_bitrate_accepts_a_bare_number():
    assert normalize_bitrate("192") == "192k"
    assert normalize_bitrate("320K") == "320k"


def test_bitrate_out_of_range():
    with pytest.raises(ToolError, match="32k"):
        normalize_bitrate("16k")


def _plan(tmp_path: Path, **kwargs) -> ExtractPlan:
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"v")
    values = dict(
        ffmpeg="ffmpeg",
        video=video,
        output=tmp_path / "clip.wav",
        audio_format="wav",
    )
    values.update(kwargs)
    return ExtractPlan(**values)


def test_wav_command_drops_video_and_uses_pcm(tmp_path: Path):
    command = build_ffmpeg_command(_plan(tmp_path))
    assert command[command.index("-vn") + 1] == "-map"
    assert command[command.index("-map") + 1] == "0:a:0"
    assert command[command.index("-c:a") + 1] == "pcm_s16le"
    assert "-b:a" not in command
    assert "-n" in command
    assert "-y" not in command
    assert command[-1].endswith("clip.wav")


def test_mp3_command_sets_bitrate_and_overwrite(tmp_path: Path):
    command = build_ffmpeg_command(
        _plan(
            tmp_path,
            output=tmp_path / "clip.mp3",
            audio_format="mp3",
            bitrate="128k",
            overwrite=True,
            track=1,
        )
    )
    assert command[command.index("-map") + 1] == "0:a:1"
    assert command[command.index("-c:a") + 1] == "libmp3lame"
    assert command[command.index("-b:a") + 1] == "128k"
    assert "-y" in command
