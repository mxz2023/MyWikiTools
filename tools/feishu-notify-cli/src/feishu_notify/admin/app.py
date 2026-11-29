from __future__ import annotations

from pathlib import Path
from typing import Any

from feishu_notify.config import load_config

_DIST = Path(__file__).resolve().parent / "static" / "dist"
_INDEX = _DIST / "index.html"


def create_app() -> Any:
    from fastapi import FastAPI
    from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
    from fastapi.staticfiles import StaticFiles

    app = FastAPI(title="fnotify admin", docs_url=None, redoc_url=None)
    cfg = load_config()
    bridge = cfg.get("bridge") if isinstance(cfg.get("bridge"), dict) else {}
    admin = bridge.get("admin") if isinstance(bridge.get("admin"), dict) else {}

    @app.get("/api/v1/health")
    def health() -> JSONResponse:
        return JSONResponse({"ok": True, "data": {"service": "fnotify-admin"}, "error": None})

    @app.get("/api/v1/bridge/status")
    def bridge_status() -> JSONResponse:
        return JSONResponse(
            {
                "ok": True,
                "data": {
                    "default_harness": bridge.get("default_harness"),
                    "read_only": bridge.get("read_only"),
                    "workspace": bridge.get("workspace"),
                    "admin_port": admin.get("port", 8787),
                },
                "error": None,
            }
        )

    if _DIST.is_dir():
        app.mount("/admin/assets", StaticFiles(directory=_DIST / "assets"), name="admin-assets")

    @app.get("/admin")
    @app.get("/admin/{path:path}")
    def admin_spa(path: str = "") -> FileResponse | HTMLResponse:
        if _INDEX.is_file():
            return FileResponse(_INDEX)
        return HTMLResponse(
            """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"/>
<title>fnotify 后管</title></head><body>
<h1>fnotify Web 后管</h1>
<p>API 已运行。前端尚未构建：在 <code>admin-ui</code> 执行 <code>npm run build</code> 后重启 admin。</p>
<p><a href="/api/v1/health">/api/v1/health</a></p>
</body></html>""",
            status_code=200,
        )

    return app