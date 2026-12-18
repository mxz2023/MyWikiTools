import tomllib
from pathlib import Path


def test_console_scripts():
    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())
    scripts = project["project"]["scripts"]
    assert scripts["audio-cut"] == "audio_cut.cli:app"
    assert scripts["acut"] == "audio_cut.cli:app"
