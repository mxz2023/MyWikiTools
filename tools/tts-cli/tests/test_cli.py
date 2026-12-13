import json

import pytest
from typer.testing import CliRunner

from tts_cli.cli import app, read_input
from tts_cli.engines import say as say_mod

runner = CliRunner()


def test_read_input_rejects_two_sources(tmp_path, monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    path = tmp_path / "a.txt"
    path.write_text("文件", encoding="utf-8")
    with pytest.raises(Exception, match="一处"):
        read_input("参数", path)


def test_speak_uses_default_chinese_voice(monkeypatch):
    spoken = {}

    class Fake:
        def resolve_voice(self, voice):
            return voice or "Tingting"

        def speak(self, text, *, voice, rate):
            spoken["text"] = text
            spoken["voice"] = voice
            spoken["rate"] = rate

    monkeypatch.setattr(say_mod, "SayEngine", Fake)
    monkeypatch.setattr("tts_cli.cli.SayEngine", Fake)
    result = runner.invoke(app, ["--json-output", "你好"])
    assert result.exit_code == 0, result.output
    assert spoken == {"text": "你好", "voice": "Tingting", "rate": None}
    payload = json.loads(result.stdout)
    assert payload["voice"] == "Tingting"
    assert payload["characters"] == 2


def test_empty_text_exits_2(monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    result = runner.invoke(app, ["   "])
    assert result.exit_code == 2
