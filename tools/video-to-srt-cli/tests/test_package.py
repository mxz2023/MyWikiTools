import tomllib
from pathlib import Path


def test_package_supports_socks_proxy_for_model_download():
    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())
    assert any(requirement.startswith("socksio") for requirement in project["project"]["dependencies"])
