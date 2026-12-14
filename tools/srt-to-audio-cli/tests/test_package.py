import tomllib
from pathlib import Path


def test_console_scripts_are_srt_to_audio_and_sta():
    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())
    scripts = project["project"]["scripts"]
    assert scripts["srt-to-audio"] == "srt_to_audio.cli:app"
    assert scripts["sta"] == "srt_to_audio.cli:app"
