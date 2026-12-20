from pathlib import Path

from garmin_personal import config


def test_set_profile_keeps_a_custom_host(tmp_path: Path, monkeypatch) -> None:
    cfg_dir = tmp_path / "garmin"
    monkeypatch.setattr(config, "CONFIG_DIR", cfg_dir)
    monkeypatch.setattr(config, "CONFIG_FILE", cfg_dir / "config.toml")
    config.set_profile(
        "home",
        "key-1",
        api_base="https://custom.example",
        token_url="https://custom.example/token",
    )
    config.set_profile("home", "key-2")
    saved = config.get_profile_config("home")
    assert saved["api_key"] == "key-2"
    assert saved["api_base"] == "https://custom.example"
    assert saved["token_url"] == "https://custom.example/token"
