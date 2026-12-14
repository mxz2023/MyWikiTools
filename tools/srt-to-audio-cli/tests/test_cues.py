from srt_to_audio.cues import parse_srt, spoken_text


SAMPLE = """1
00:00:01,500 --> 00:00:02,000
<i>你好</i>
世界

2
00:00:03.250 --> 00:00:04.000
{\\an8}Hello
"""


def test_parse_srt_reads_times_and_strips_markup():
    cues = parse_srt(SAMPLE)
    assert [(cue.start_ms, cue.end_ms, cue.text) for cue in cues] == [
        (1500, 2000, "你好 世界"),
        (3250, 4000, "Hello"),
    ]


def test_parse_srt_skips_cues_with_no_speakable_text():
    content = "1\n00:00:00,000 --> 00:00:01,000\n<i></i>\n\n2\n00:00:01,000 --> 00:00:02,000\n在\n"
    cues = parse_srt(content)
    assert len(cues) == 1
    assert cues[0].text == "在"


def test_spoken_text_unescapes_and_collapses_space():
    assert spoken_text("你&amp;好\n\n朋友") == "你&好 朋友"
