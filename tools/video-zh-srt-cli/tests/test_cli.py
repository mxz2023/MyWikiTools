from pathlib import Path

import pytest

from video_zh_srt.cli import Cue, format_srt, output_path, parse_translation


def test_output_path_keeps_video_stem(tmp_path):
    assert output_path(tmp_path / "偷情1.mp4") == tmp_path / "偷情1.zh.srt"


def test_srt_uses_original_times_and_chinese_text():
    cues = [Cue(1.235, 3.5, "Hello", "你好"), Cue(4, 5, "Bye", "再见")]
    assert format_srt(cues) == (
        "1\n00:00:01,235 --> 00:00:03,500\n你好\n\n"
        "2\n00:00:04,000 --> 00:00:05,000\n再见\n"
    )


def test_translation_rejects_missing_items():
    with pytest.raises(ValueError, match="数量"):
        parse_translation('{"translations":["你好"]}', 2)


def test_translation_accepts_fenced_json():
    assert parse_translation('```json\n{"translations":["你好"]}\n```', 1) == ["你好"]
