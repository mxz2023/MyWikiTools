from __future__ import annotations

import sys

from feishu_notify.config import load_config


def run_admin_server(*, host: str | None = None, port: int | None = None) -> None:
    try:
        import uvicorn
    except ImportError as exc:
        print(
            "fnotify admin serve 需要可选依赖：pip install -e '.[admin]'",
            file=sys.stderr,
        )
        raise SystemExit(3) from exc

    cfg = load_config()
    bridge = cfg.get("bridge") if isinstance(cfg.get("bridge"), dict) else {}
    admin = bridge.get("admin") if isinstance(bridge.get("admin"), dict) else {}
    bind_host = (host or admin.get("host") or "127.0.0.1").strip()
    bind_port = int(port if port is not None else admin.get("port") or 8787)

    if bind_host not in ("127.0.0.1", "localhost", "::1"):
        print(f"警告：admin 绑定 {bind_host}，建议仅本机 127.0.0.1", file=sys.stderr)

    from feishu_notify.admin.app import create_app

    uvicorn.run(create_app(), host=bind_host, port=bind_port, log_level="info")