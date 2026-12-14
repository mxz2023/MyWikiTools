from srt_to_audio.timeline import Silence, Speech, plan_timeline


def test_plan_inserts_silence_and_pads_the_last_cue():
    pieces, shifted = plan_timeline([0, 1000], [100, 100], end_frame=1500)
    assert shifted == 0
    assert pieces == [Speech(0), Silence(900), Speech(1), Silence(400)]


def test_plan_shifts_when_previous_speech_overruns():
    pieces, shifted = plan_timeline([0, 100], [300, 50], end_frame=120)
    assert shifted == 1
    assert pieces == [Speech(0), Speech(1)]
