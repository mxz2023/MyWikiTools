import pytest

fastapi = pytest.importorskip("fastapi")

from feishu_notify.admin.app import create_app


def test_health():
    from fastapi.testclient import TestClient

    client = TestClient(create_app())
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["data"]["service"] == "fnotify-admin"


def test_patch_bridge_accepts_json_body(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "bridge:\n  default_harness: codex\n  read_only: true\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("feishu_notify.config.CONFIG_FILE", cfg_file)
    monkeypatch.setattr("feishu_notify.admin.config_store.CONFIG_FILE", cfg_file)
    monkeypatch.setattr("feishu_notify.constants.CONFIG_DIR", tmp_path)
    monkeypatch.setattr(
        "feishu_notify.monitor.launchd.restart_bridge",
        lambda **_: {"ok": True, "actions": []},
    )

    client = TestClient(create_app())
    r = client.patch(
        "/api/v1/config/bridge?reload=true",
        json={"default_harness": "cursor"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["data"]["default_harness"] == "cursor"


def test_monitor_status_json():
    from fastapi.testclient import TestClient

    client = TestClient(create_app())
    r = client.get("/api/v1/monitor/status")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert "services" in body["data"]


def test_admin_html_placeholder():
    from fastapi.testclient import TestClient

    client = TestClient(create_app())
    r = client.get("/admin")
    assert r.status_code == 200
    assert "fnotify" in r.text.lower()