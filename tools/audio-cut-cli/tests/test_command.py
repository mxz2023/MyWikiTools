from pathlib import Path

import pytest

from audio_cut.command import (
    build_ffmpeg_command,
    default_output_path,
    encoder_args,
    ensure_span_fits,
)
from audio_cut.errors import ToolError


def test_default_output_uses_library(tmp_path: Path):
    source = tmp_path / "讲座.m4a"
    assert default_output_path(source, library=tmp_path) == tmp_path / "音频" / "讲座.cut.m4a"


def test_unknown_suffix_uses_m4a(tmp_path: Path):
    source = tmp_path / "讲座.xyz"
    assert default_output_path(source, library=tmp_path) == tmp_path / "音频" / "讲座.cut.m4a"


def test_build_reencode_places_seek_after_input(tmp_path: Path):
    source = tmp_path / "in.wav"
    dest = tmp_path / "out.m4a"
    command = build_ffmpeg_command(
        ffmpeg="ffmpeg",
        source=source,
        destination=dest,
        start=60,
        duration=90,
        copy=False,
        overwrite=False,
    )
    assert command.index("-i") < command.index("-ss")
    assert command[command.index("-ss") + 1] == "60"
    assert command[command.index("-t") + 1] == "90"
    assert "aac" in command
    assert "-c:a" in command
    assert "copy" not in command


def test_build_copy_and_overwrite(tmp_path: Path):
    command = build_ffmpeg_command(
        ffmpeg="ffmpeg",
        source=tmp_path / "in.mp3",
        destination=tmp_path / "out.mp3",
        start=1.5,
        duration=2,
        copy=True,
        overwrite=True,
    )
    assert command[1:4] == ["-hide_banner", "-nostdin", "-y"]
    assert "-c:a" in command
    assert command[command.index("-c:a") + 1] == "copy"


def test_encoder_rejects_unknown_suffix():
    with pytest.raises(ToolError, match="不支持"):
        encoder_args(".wma")


def test_span_must_fit_inside_the_file():
    ensure_span_fits(0, 2, 2)
    with pytest.raises(ToolError, match="不早于"):
        ensure_span_fits(3, 1, 2)
    with pytest.raises(ToolError, match="超过"):
        ensure_span_fits(0, 5, 2)
