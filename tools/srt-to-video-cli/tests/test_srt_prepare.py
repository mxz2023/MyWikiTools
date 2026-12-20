from srt_to_video.srt_prepare import (
    SrtCue,
    parse_srt,
    prepare_srt_for_burn,
    split_cue_clauses,
    subdivide_timing,
)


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


def test_short_cue_splits_by_length_and_keeps_a_real_last_piece():
    cue = SrtCue(0.0, 1.2, "没关系，太轻松了，救救我们。")
    parts = split_cue_clauses(cue.text)
    assert parts == ["没关系，", "太轻松了，", "救救我们。"]
    timed = subdivide_timing(cue, parts)
    weights = [len(part) for part in parts]
    total = sum(weights)
    cursor = cue.start
    for index, piece in enumerate(timed[:-1]):
        share = (cue.end - cue.start) * weights[index] / total
        assert piece.text == parts[index]
        assert abs(piece.start - cursor) < 1e-9
        assert abs(piece.end - (cursor + share)) < 1e-9
        assert piece.end < cue.end
        cursor = piece.end
    assert timed[-1].text == parts[-1]
    assert abs(timed[-1].start - cursor) < 1e-9
    assert timed[-1].end == cue.end
    assert timed[-1].start < timed[-1].end


def test_parse_srt_accepts_comma_and_dot_timestamps():
    content = """1
00:00:01.200 --> 00:00:02.500
没关系

2
00:00:03,000 --> 00:00:04,250
太轻松
"""
    cues = parse_srt(content)
    assert [(cue.start, cue.end, cue.text) for cue in cues] == [
        (1.2, 2.5, "没关系"),
        (3.0, 4.25, "太轻松"),
    ]