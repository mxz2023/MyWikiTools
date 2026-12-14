import subprocess
from pathlib import Path

import pytest

from srt_to_video.command import (
    DEFAULT_BURN_FONT_SIZE,
    DEFAULT_BURN_MARGIN_LR,
    DEFAULT_BURN_MARGIN_V,
    MergePlan,
    build_ffmpeg_command,
    default_output_path,
    escape_filter_path_text,
    has_subtitles_filter,
    resolve_ffmpeg,
)
from srt_to_video.errors import ToolError


def test_default_output_goes_to_library_video_dir():
    library = Path("/Users/gemini/MyResource")
    video = Path("/Users/gemini/MyMedias/视频/demo.mp4")
    assert default_output_path(video, library) == library / "视频" / "demo.subtitled.mp4"


def test_windows_drive_space_and_backslash_are_escaped():
    assert escape_filter_path_text(r"C:\Users\My Videos\a.srt") == r"C\:/Users/My\ Videos/a.srt"


def test_posix_colon_comma_brackets_and_space_are_escaped():
    assert escape_filter_path_text("/tmp/字幕 a:b,c[d].srt") == r"/tmp/字幕\ a\:b\,c\[d\].srt"


def test_posix_backslash_and_quote_stay_in_the_filename():
    assert escape_filter_path_text("/tmp/it's\\a.srt") == r"/tmp/it\'s\\a.srt"


def _plan(tmp_path: Path, output: Path, **kwargs) -> MergePlan:
    video = tmp_path / "clip.mp4"
    srt = tmp_path / "字幕 a:b,c[d].srt"
    video.write_bytes(b"v")
    srt.write_bytes(b"s")
    values = dict(
        ffmpeg="ffmpeg",
        video=video,
        srt=srt,
        output=output,
        mode="burn",
    )
    values.update(kwargs)
    return MergePlan(**values)


def test_burn_command_reencodes_video_copies_audio_and_escapes_srt(tmp_path: Path):
    output = tmp_path / "out.mp4"
    command = build_ffmpeg_command(_plan(tmp_path, output, font="PingFang SC"))
    vf = command[command.index("-vf") + 1]
    assert vf.startswith("subtitles=")
    assert r"\ " in vf
    assert r"\:" in vf
    assert r"\," in vf
    assert r"\[" in vf and r"\]" in vf
    assert "charenc=UTF-8" in vf
    assert (
        f"force_style='FontName=PingFang SC,Alignment=2,WrapStyle=0,Fontsize={DEFAULT_BURN_FONT_SIZE},"
        f"MarginL={DEFAULT_BURN_MARGIN_LR},MarginR={DEFAULT_BURN_MARGIN_LR},MarginV={DEFAULT_BURN_MARGIN_V}'"
    ) in vf
    assert command[command.index("-c:v") + 1] == "libx264"
    assert command[command.index("-preset") + 1] == "medium"
    assert command[command.index("-crf") + 1] == "20"
    assert command[command.index("-c:a") + 1] == "copy"
    assert "-n" in command
    assert "-y" not in command
    assert "+faststart" in command


def test_burn_custom_margins_in_force_style(tmp_path: Path):
    output = tmp_path / "out.mp4"
    command = build_ffmpeg_command(
        _plan(tmp_path, output, margin_l=80, margin_r=90, margin_v=40, font="PingFang SC")
    )
    vf = command[command.index("-vf") + 1]
    assert "MarginL=80" in vf
    assert "MarginR=90" in vf
    assert "MarginV=40" in vf
    assert "Alignment=2" in vf


def test_burn_rejects_stream_copy(tmp_path: Path):
    with pytest.raises(ToolError, match="copy"):
        build_ffmpeg_command(_plan(tmp_path, tmp_path / "out.mp4", video_codec="copy"))


def test_soft_mp4_copies_streams_and_uses_mov_text(tmp_path: Path):
    output = tmp_path / "out.mp4"
    command = build_ffmpeg_command(_plan(tmp_path, output, mode="soft", overwrite=True))
    assert command[command.index("-c") + 1] == "copy"
    assert command[command.index("-c:s") + 1] == "mov_text"
    assert "language=chi" in command
    assert "-vf" not in command
    assert "-y" in command
    assert command[command.index("-i") + 1].endswith("clip.mp4")


def test_soft_mkv_uses_srt_stream(tmp_path: Path):
    command = build_ffmpeg_command(_plan(tmp_path, tmp_path / "out.mkv", mode="soft"))
    assert command[command.index("-c:s") + 1] == "srt"
    assert "+faststart" not in command


def test_soft_webm_uses_webvtt(tmp_path: Path):
    command = build_ffmpeg_command(_plan(tmp_path, tmp_path / "out.webm", mode="soft"))
    assert command[command.index("-c:s") + 1] == "webvtt"


def test_soft_unknown_suffix_needs_an_explicit_codec(tmp_path: Path):
    with pytest.raises(ToolError, match="扩展名"):
        build_ffmpeg_command(_plan(tmp_path, tmp_path / "out.avi", mode="soft"))


def test_resolve_ffmpeg_falls_back_when_primary_lacks_subtitles(monkeypatch, tmp_path):
    primary = tmp_path / "ffmpeg"
    fallback = tmp_path / "ffmpeg-burn"
    primary.write_text("")
    fallback.write_text("")
    primary.chmod(0o755)
    fallback.chmod(0o755)

    def fake_has_filter(path: str) -> bool:
        return path == str(fallback.resolve())

    monkeypatch.setattr("srt_to_video.command.shutil.which", lambda name: str(primary) if name == "ffmpeg" else None)
    monkeypatch.setattr(
        "srt_to_video.command.burn_ffmpeg_candidates",
        lambda: [fallback],
    )
    monkeypatch.setattr("srt_to_video.command.has_subtitles_filter", fake_has_filter)

    assert resolve_ffmpeg("ffmpeg", need_subtitles=True) == str(fallback.resolve())


def test_filter_probe_reads_the_second_column(monkeypatch):
    def fake_run(cmd, **kwargs):
        class Result:
            stdout = " .. overlay V->V Overlay\n T. subtitles V->V Render text subtitles\n"
            stderr = ""
        return Result()

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert has_subtitles_filter("ffmpeg") is True
