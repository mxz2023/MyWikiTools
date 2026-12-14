from srt_to_video.srt_prepare import parse_srt, prepare_srt_for_burn, split_cue_clauses


def test_split_cue_clauses_at_commas():
    parts = split_cue_clauses("哎，留下这么一点就行，第二步啊，非常关键")
    assert parts == ["哎，留下这么一点就行，", "第二步啊，", "非常关键"]


def test_line_capacity_follows_video_width():
    from srt_to_video.command import chars_for_video_width
    from srt_to_video.srt_prepare import wrap_cue_lines

    narrow = chars_for_video_width(360, 16, 40, 40)
    wide = chars_for_video_width(1280, 16, 40, 40)
    demo = chars_for_video_width(720, 16, 40, 40)
    assert narrow < demo < wide
    assert demo == (720 - 80) // 16
    text = "大葱去根洗净后,把葱叶和葱白切分开"
    wrapped, did_wrap = wrap_cue_lines(text, demo)
    assert len(text) <= demo
    assert did_wrap is False
    assert wrapped == text


def test_long_line_without_punctuation_wraps():
    from srt_to_video.srt_prepare import wrap_cue_lines

    text = "今天给大家分享一个每次买葱后的大葱处理方法"
    wrapped, did_wrap = wrap_cue_lines(text, 14)
    assert did_wrap
    assert all(len(line) <= 14 for line in wrapped.split("\n"))


def test_prepare_splits_and_wraps_cue_four():
    srt = """4
00:00:13,800 --> 00:00:19,700
哎，留下这么一点就行，第二步啊，非常关键加入350克的桃米水
"""
    prepared, split_count, wrap_count = prepare_srt_for_burn(srt, split_clauses=True, wrap_chars=18)
    cues = parse_srt(prepared)
    assert split_count >= 2
    assert cues[0].text.startswith("哎，留下这么一点就行")
    assert "第二步" in cues[1].text
    assert cues[0].end <= cues[1].start + 0.01 or cues[0].end < cues[1].end