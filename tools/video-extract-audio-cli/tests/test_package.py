import tomllib
from pathlib import Path


def test_console_scripts_point_at_the_same_app():
    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())
    scripts = project["project"]["scripts"]
    assert scripts["video-extract-audio"] == "video_extract_audio.cli:app"
    assert scripts["vea"] == "video_extract_audio.cli:app"
