from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from feishu_notify.config import load_config

BRIDGE_LABEL = "com.fnotify.bridge"
ADMIN_LABEL = "com.fnotify.admin"
LOG_DIR = Path.home() / ".config" / "fnotify" / "logs"


def _tool_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _gui_target(label: str) -> str:
    return f"gui/{os.getuid()}/{label}"


@dataclass
class ServiceStatus:
    id: str
    label: str
    running: bool
    state: str
    log_path: str
    url: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _parse_launchctl_print(stdout: str) -> str:
    m = re.search(r"state = (\w+)", stdout)
    if m:
        return m.group(1).lower()
    if "could not find" in stdout.lower():
        return "not_loaded"
    return "unknown"


def _is_running(state: str) -> bool:
    return state == "running"


def service_status(*, cfg: dict | None = None) -> list[ServiceStatus]:
    cfg = cfg or load_config()
    bridge = cfg.get("bridge") if isinstance(cfg.get("bridge"), dict) else {}
    admin = bridge.get("admin") if isinstance(bridge.get("admin"), dict) else {}
    port = int(admin.get("port") or 8787)
    url = admin_url(port=port, host=str(admin.get("host") or "127.0.0.1"))

    out: list[ServiceStatus] = []
    for sid, label, log_name, service_url in (
        ("bridge", BRIDGE_LABEL, "bridge-daemon.log", None),
        ("admin", ADMIN_LABEL, "admin-daemon.log", url),
    ):
        proc = subprocess.run(
            ["launchctl", "print", _gui_target(label)],
            capture_output=True,
            text=True,
        )
        text = (proc.stdout or "") + (proc.stderr or "")
        state = _parse_launchctl_print(text)
        out.append(
            ServiceStatus(
                id=sid,
                label=label,
                running=_is_running(state),
                state=state,
                log_path=str(LOG_DIR / log_name),
                url=service_url,
            )
        )
    return out


def admin_url(*, port: int = 8787, host: str = "127.0.0.1") -> str:
    h = "127.0.0.1" if host in ("127.0.0.1", "localhost", "::1") else host
    return f"http://{h}:{port}/admin/"


def _run(cmd: list[str], *, dry_run: bool = False) -> subprocess.CompletedProcess[str]:
    if dry_run:
        print("[dry-run]", " ".join(cmd), file=sys.stderr)
        return subprocess.CompletedProcess(cmd, 0, "", "")
    return subprocess.run(cmd, capture_output=True, text=True)


def install_stack(
    *,
    workspace: Path | None = None,
    admin_port: int | None = None,
    dry_run: bool = False,
) -> dict:
    script = _tool_root() / "scripts" / "install-bridge-daemon.sh"
    if not script.is_file():
        raise FileNotFoundError(f"install script missing: {script}")
    env = os.environ.copy()
    ws = workspace or Path(
        (load_config().get("bridge") or {}).get("workspace") or Path.home() / "Code/MyWikiTools"
    )
    env["WORKSPACE"] = str(ws.expanduser())
    if admin_port is not None:
        env["ADMIN_PORT"] = str(admin_port)
    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "script": str(script),
            "workspace": env["WORKSPACE"],
            "hint": f"would run: bash {script}",
        }
    proc = subprocess.run(
        ["bash", str(script)],
        env=env,
        capture_output=True,
        text=True,
        cwd=str(_tool_root()),
    )
    return {
        "ok": proc.returncode == 0,
        "exit_code": proc.returncode,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
        "script": str(script),
        "workspace": env["WORKSPACE"],
    }


def _kickstart_label(label: str, *, dry_run: bool = False) -> dict:
    target = _gui_target(label)
    p = _run(["launchctl", "kickstart", "-k", target], dry_run=dry_run)
    ok = p.returncode == 0
    if not ok and not dry_run:
        _run(
            ["launchctl", "bootstrap", f"gui/{os.getuid()}", _plist_path(label)],
            dry_run=False,
        )
        p = _run(["launchctl", "kickstart", target], dry_run=False)
        ok = p.returncode == 0
    return {"label": label, "ok": ok, "stderr": (p.stderr or "").strip()}


def restart_bridge(*, dry_run: bool = False) -> dict:
    """Reload bridge only (safe to call from admin API while admin keeps serving)."""
    action = _kickstart_label(BRIDGE_LABEL, dry_run=dry_run)
    return {"ok": action["ok"], "actions": [action]}


def start_stack(*, dry_run: bool = False) -> dict:
    results = [
        _kickstart_label(BRIDGE_LABEL, dry_run=dry_run),
        _kickstart_label(ADMIN_LABEL, dry_run=dry_run),
    ]
    return {"ok": all(r["ok"] for r in results), "actions": results}


def stop_stack(*, dry_run: bool = False) -> dict:
    results = []
    for label in (BRIDGE_LABEL, ADMIN_LABEL):
        p = _run(["launchctl", "bootout", _gui_target(label)], dry_run=dry_run)
        results.append(
            {
                "label": label,
                "ok": p.returncode == 0 or "No such process" in (p.stderr or ""),
                "stderr": (p.stderr or "").strip(),
            }
        )
    return {"ok": all(r["ok"] for r in results), "actions": results}


def restart_stack(*, dry_run: bool = False) -> dict:
    return start_stack(dry_run=dry_run)


def _plist_path(label: str) -> str:
    return str(Path.home() / "Library/LaunchAgents" / f"{label}.plist")


def tail_log(*, service: str = "bridge", lines: int = 40) -> dict:
    name = "admin-daemon.log" if service == "admin" else "bridge-daemon.log"
    path = LOG_DIR / name
    if not path.is_file():
        return {"ok": False, "path": str(path), "lines": [], "hint": "日志文件尚未生成，先 fnotify monitor install"}
    text = path.read_text(encoding="utf-8", errors="replace")
    chunk = text.splitlines()[-max(1, lines) :]
    return {"ok": True, "path": str(path), "lines": chunk}


def stack_report(*, cfg: dict | None = None) -> dict:
    cfg = cfg or load_config()
    bridge = cfg.get("bridge") if isinstance(cfg.get("bridge"), dict) else {}
    services = [s.to_dict() for s in service_status(cfg=cfg)]
    admin_extra = _admin_deps_ok()
    hints: list[str] = []

    if not any(s["id"] == "bridge" and s["running"] for s in services):
        hints.append("Bridge 未运行 → fnotify monitor install 或 fnotify monitor start")
    if not any(s["id"] == "admin" and s["running"] for s in services):
        hints.append("Admin 未运行 → pip install -e '.[admin]' 后 fnotify monitor restart")
    if not admin_extra:
        hints.append("缺少 admin 依赖 → pip install -e 'tools/feishu-notify-cli[admin]'")
    if services and services[1].get("url"):
        hints.append(f"后管地址：{services[1]['url']}")
    hints.append("飞书私聊发一条消息可验证 Bridge；加 --json-output 便于 Agent 解析")

    return {
        "ok": all(s["running"] for s in services) and admin_extra,
        "stack": "fnotify-monitor",
        "harness": bridge.get("default_harness"),
        "read_only": bridge.get("read_only"),
        "workspace": bridge.get("workspace"),
        "services": services,
        "admin_deps_installed": admin_extra,
        "hints": hints,
    }


def _admin_deps_ok() -> bool:
    try:
        import fastapi  # noqa: F401
        import uvicorn  # noqa: F401
    except ImportError:
        return False
    return True


def format_status_human(report: dict) -> str:
    lines = ["飞书监控栈（Bridge + Web 后管）", ""]
    for svc in report.get("services") or []:
        mark = "运行中" if svc.get("running") else f"未运行 ({svc.get('state')})"
        extra = f" → {svc['url']}" if svc.get("url") else ""
        lines.append(f"  {svc['id']:7} {svc['label']}: {mark}{extra}")
        lines.append(f"          日志 {svc.get('log_path')}")
    lines.append("")
    lines.append(
        f"  配置 harness={report.get('harness')}  read_only={report.get('read_only')}"
    )
    ws = report.get("workspace")
    if ws:
        lines.append(f"  workspace={ws}")
    lines.append("")
    lines.append("提示：")
    for h in report.get("hints") or []:
        lines.append(f"  · {h}")
    return "\n".join(lines)