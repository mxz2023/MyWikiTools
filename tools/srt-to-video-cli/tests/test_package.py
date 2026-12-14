import tomllib
from pathlib import Path


def test_console_scripts_match_the_vts_pair():
    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())
    scripts = project["project"]["scripts"]
    assert scripts["srt-to-video"] == "srt_to_video.cli:app"
    assert scripts["stv"] == "srt_to_video.cli:app"
