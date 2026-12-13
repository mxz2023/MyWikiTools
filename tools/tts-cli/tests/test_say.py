from tts_cli.engines.say import SayEngine, parse_voice_list, pick_chinese_voice
from tts_cli.engines.base import Voice


SAMPLE = """
Alex                en_US    # Hello! My name is Alex.
Tingting            zh_CN    # 你好！我的名字是婷婷。
Meijia              zh_TW    # 你好，我是美佳。
"""


def test_parse_voice_list_keeps_name_lang_and_sample():
    voices = parse_voice_list(SAMPLE)
    assert voices[1] == Voice("Tingting", "zh_CN", "你好！我的名字是婷婷。")


def test_pick_chinese_voice_prefers_tingting():
    assert pick_chinese_voice(parse_voice_list(SAMPLE)) == "Tingting"


def test_pick_chinese_voice_falls_back_to_any_zh():
    voices = [Voice("Alex", "en_US", "Hi"), Voice("Sinji", "zh_HK", "你好")]
    assert pick_chinese_voice(voices) == "Sinji"


def test_speak_passes_voice_and_rate(monkeypatch):
    monkeypatch.setattr("tts_cli.engines.say.sys.platform", "darwin")
    calls = []

    def runner(command, check=False, capture_output=False, text=False):
        calls.append(command)
        class Result:
            returncode = 0
            stdout = SAMPLE
            stderr = ""
        return Result()

    engine = SayEngine(runner=runner, which=lambda _name: "/usr/bin/say")
    engine.speak("你好", voice="Tingting", rate=180)
    assert calls[-1] == ["say", "-v", "Tingting", "-r", "180", "你好"]
