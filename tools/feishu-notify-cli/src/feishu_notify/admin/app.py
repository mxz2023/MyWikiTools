from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks
from pydantic import BaseModel
from starlette.requests import Request

from feishu_notify.admin.config_store import (
    bridge_config_public,
    list_harnesses,
    patch_bridge_config,
)
from feishu_notify.config import load_config
from feishu_notify.monitor.launchd import stack_report, tail_log

_DIST = Path(__file__).resolve().parent / "static" / "dist"
_INDEX = _DIST / "index.html"


class BridgePatch(BaseModel):
    default_harness: str | None = None
    read_only: bool | None = None


def create_app() -> Any:
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
    from fastapi.staticfiles import StaticFiles
    app = FastAPI(title="fnotify admin", docs_url=None, redoc_url=None)

    @app.get("/api/v1/health")
    def health() -> JSONResponse:
        return JSONResponse({"ok": True, "data": {"service": "fnotify-admin"}, "error": None})

    @app.get("/api/v1/monitor/status")
    def monitor_status() -> JSONResponse:
        return JSONResponse({"ok": True, "data": stack_report(cfg=load_config()), "error": None})

    @app.get("/api/v1/config/bridge")
    def get_bridge_config() -> JSONResponse:
        return JSONResponse({"ok": True, "data": bridge_config_public(), "error": None})

    @app.patch("/api/v1/config/bridge")
    async def patch_bridge(
        request: Request,
        background_tasks: BackgroundTasks,
        reload: bool = True,
    ) -> JSONResponse:
        try:
            raw = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail="invalid JSON body") from exc
        if not isinstance(raw, dict):
            raise HTTPException(status_code=400, detail="body must be a JSON object")
        patch = BridgePatch.model_validate(raw).model_dump(exclude_none=True)
        if not patch:
            raise HTTPException(status_code=400, detail="empty patch")
        try:
            data = patch_bridge_config(patch)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        reloaded = False
        if reload:
            from feishu_notify.monitor.launchd import restart_bridge

            background_tasks.add_task(restart_bridge)
            reloaded = True
        return JSONResponse(
            {"ok": True, "data": {**data, "reloaded": reloaded}, "error": None}
        )

    @app.get("/api/v1/harnesses")
    def harnesses() -> JSONResponse:
        return JSONResponse({"ok": True, "data": list_harnesses(), "error": None})

    @app.get("/api/v1/logs")
    def logs(service: str = "bridge", lines: int = 80, q: str = "") -> JSONResponse:
        body = tail_log(service=service, lines=min(500, max(1, lines)))
        if q.strip() and body.get("lines"):
            qq = q.strip().lower()
            body["lines"] = [ln for ln in body["lines"] if qq in ln.lower()]
        return JSONResponse({"ok": body.get("ok", False), "data": body, "error": None})

    assets = _DIST / "assets"
    if assets.is_dir():
        app.mount("/admin/assets", StaticFiles(directory=assets), name="admin-assets")

    @app.get("/admin")
    @app.get("/admin/{path:path}")
    def admin_spa(path: str = "") -> FileResponse | HTMLResponse:
        if _INDEX.is_file():
            return FileResponse(_INDEX)
        return HTMLResponse(
            """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"/>
<title>fnotify 后管</title></head><body>
<h1>fnotify Web 后管</h1>
<p>API 已运行。请在仓库中执行：</p>
<pre>cd tools/feishu-notify-cli/admin-ui && npm install && npm run build</pre>
<p>然后 <code>fnotify monitor restart</code></p>
</body></html>""",
            status_code=200,
        )

    return app