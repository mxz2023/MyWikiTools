from pathlib import Path

import pytest

from srt_to_audio.errors import ToolError
from srt_to_audio.say_audio import (
    NOT_MAC,
    SAY_MISSING,
    afconvert_command,
    audio_kind,
    build_say_command,
    default_output_path,
    parse_voice_list,
    pick_chinese_voice,
    require_macos_say,
)
from srt_to_audio.say_audio import Voice


SAMPLE = """
Alex                en_US    # Hello! My name is Alex.
Tingting            zh_CN    # 你好！我的名字是婷婷。
Meijia              zh_TW    # 你好，我是美佳。
"""


def test_pick_chinese_voice_prefers_tingting():
    assert pick_chinese_voice(parse_voice_list(SAMPLE)) == "Tingting"


def test_pick_chinese_voice_falls_back_to_any_zh():
    voices = [Voice("Alex", "en_US", "Hi"), Voice("Sinji", "zh_HK", "你好")]
    assert pick_chinese_voice(voices) == "Sinji"


def test_pick_chinese_voice_accepts_the_long_macos_name():
    listing = """
Eddy (中文（中国大陆）)     zh_CN    # 你好！我叫Eddy。
Tingting (中文（中国大陆）) zh_CN    # 你好！我叫婷婷。
Meijia (中文（台湾）)     zh_TW    # 你好，我叫美佳。
"""
    voices = parse_voice_list(listing)
    assert voices[1].name == "Tingting (中文（中国大陆）)"
    assert voices[1].lang == "zh_CN"
    assert pick_chinese_voice(voices) == "Tingting (中文（中国大陆）)"


def test_build_say_command_writes_wav_from_a_text_file():
    command = build_say_command(
        voice="Tingting",
        rate=180,
        output_wav=Path("cue.wav"),
        text_file=Path("cue.txt"),
    )
    assert command == [
        "say",
        "-v",
        "Tingting",
        "-r",
        "180",
        "-o",
        "cue.wav",
        "--file-format=WAVE",
        "--data-format=LEI16@22050",
        "-f",
        "cue.txt",
    ]


def test_afconvert_commands_match_suffix():
    assert afconvert_command("afconvert", Path("in.wav"), Path("out.aiff"), "aiff")[:4] == [
        "afconvert",
        "-f",
        "AIFF",
        "-d",
    ]
    assert "aac" in afconvert_command("afconvert", Path("in.wav"), Path("out.m4a"), "m4a")
    assert audio_kind(Path("字幕.m4a")) == "m4a"
    library = Path("/Users/gemini/MyResource")
    assert default_output_path(Path("/tmp/讲座.srt"), library) == library / "音频" / "讲座.aiff"


def test_require_say_explains_a_missing_command():
    with pytest.raises(ToolError) as caught:
        require_macos_say(which=lambda _name: None, platform="darwin")
    assert caught.value.code == 3
    assert caught.value.message == SAY_MISSING


def test_require_say_rejects_other_platforms():
    with pytest.raises(ToolError) as caught:
        require_macos_say(which=lambda _name: "/usr/bin/say", platform="linux")
    assert caught.value.code == 3
    assert caught.value.message == NOT_MAC
