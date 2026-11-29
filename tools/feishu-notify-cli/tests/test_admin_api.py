import pytest

fastapi = pytest.importorskip("fastapi")
httpx = pytest.importorskip("httpx")

from feishu_notify.admin.app import create_app


def test_health():
    from fastapi.testclient import TestClient

    client = TestClient(create_app())
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["data"]["service"] == "fnotify-admin"


def test_admin_html_placeholder():
    from fastapi.testclient import TestClient

    client = TestClient(create_app())
    r = client.get("/admin")
    assert r.status_code == 200
    assert "fnotify" in r.text.lower()