from srt_to_audio.tone import Tone, infer_tone


def test_question_exclamation_and_ellipsis_pick_a_tone():
    assert infer_tone("真的吗？") is Tone.question
    assert infer_tone("Really?") is Tone.question
    assert infer_tone("太好了！") is Tone.bright
    assert infer_tone("Wait!") is Tone.bright
    assert infer_tone("然后呢…") is Tone.soft
    assert infer_tone("then...") is Tone.soft
    assert infer_tone("今天出发。") is Tone.chat


def test_plain_line_stays_chat():
    assert infer_tone("  你好  ") is Tone.chat
    assert infer_tone("") is Tone.chat
