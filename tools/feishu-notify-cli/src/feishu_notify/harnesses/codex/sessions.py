from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from feishu_notify.constants import CONFIG_DIR

STORE_FILE = CONFIG_DIR / "codex_sessions.json"


def _load(path: Path | None = None) -> dict[str, Any]:
    p = path or STORE_FILE
    if not p.is_file():
        return {"sessions": {}}
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {"sessions": {}}
    if not isinstance(data.get("sessions"), dict):
        data["sessions"] = {}
    return data


def _save(data: dict[str, Any], path: Path | None = None) -> None:
    p = path or STORE_FILE
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def session_key(chat_id: str | None, *, fallback: str = "feishu-dm-self") -> str:
    if isinstance(chat_id, str) and chat_id.strip():
        return chat_id.strip()
    return fallback


def _session_row(key: str, *, store_path: Path | None = None) -> dict[str, Any] | None:
    row = (_load(store_path).get("sessions") or {}).get(key)
    return row if isinstance(row, dict) else None


def get_thread_id(key: str, *, store_path: Path | None = None) -> str | None:
    row = _session_row(key, store_path=store_path)
    if row is None:
        return None
    tid = row.get("thread_id")
    return str(tid).strip() if isinstance(tid, str) and tid.strip() else None


def session_inbound_read_only(key: str, *, store_path: Path | None = None) -> bool | None:
    """Whether the stored Codex thread was opened with bridge inbound read_only.

    ``None`` means legacy rows (before we tracked policy) — caller must not resume
    when current policy is read-only.
    """
    row = _session_row(key, store_path=store_path)
    if row is None:
        return None
    if "inbound_read_only" not in row:
        return None
    return bool(row.get("inbound_read_only"))


def put_thread_id(
    key: str,
    thread_id: str,
    *,
    thread_name: str | None = None,
    inbound_read_only: bool | None = None,
    store_path: Path | None = None,
) -> None:
    data = _load(store_path)
    sessions = data.setdefault("sessions", {})
    prev = sessions.get(key) if isinstance(sessions.get(key), dict) else {}
    row: dict[str, Any] = {
        "thread_id": thread_id,
        "thread_name": thread_name or prev.get("thread_name") or "Feishu Bot",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if inbound_read_only is not None:
        row["inbound_read_only"] = inbound_read_only
    elif isinstance(prev.get("inbound_read_only"), bool):
        row["inbound_read_only"] = prev["inbound_read_only"]
    sessions[key] = row
    _save(data, store_path)


def thread_id_for_policy(
    key: str,
    *,
    inbound_read_only: bool,
    store_path: Path | None = None,
) -> str | None:
    """Return thread_id only if it matches the current inbound read_only policy."""
    tid = get_thread_id(key, store_path=store_path)
    if not tid:
        return None
    stored = session_inbound_read_only(key, store_path=store_path)
    if stored is None or stored != inbound_read_only:
        return None
    return tid


def clear_thread(key: str, *, store_path: Path | None = None) -> bool:
    data = _load(store_path)
    sessions = data.get("sessions") or {}
    if key not in sessions:
        return False
    del sessions[key]
    data["sessions"] = sessions
    _save(data, store_path)
    return True


def list_sessions(*, store_path: Path | None = None) -> list[dict[str, Any]]:
    raw = (_load(store_path).get("sessions") or {}).items()
    out: list[dict[str, Any]] = []
    for key, row in raw:
        if isinstance(row, dict):
            out.append({"chat_id": key, **row})
    return sorted(out, key=lambda r: str(r.get("updated_at") or ""), reverse=True)