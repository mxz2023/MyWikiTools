from __future__ import annotations

import fcntl
import json
from pathlib import Path
from typing import Any, Callable


def state_path() -> Path:
    p = Path.home() / ".config" / "fnotify" / "dispatched_messages.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _cap_recent(items: object, limit: int) -> list[str]:
    """Keep the newest ids. Callers append on claim or dispatch, so the tail is recent."""
    if not isinstance(items, list):
        return []
    ordered: list[str] = []
    for raw in items:
        if not raw:
            continue
        text = str(raw)
        if text in ordered:
            ordered.remove(text)
        ordered.append(text)
    return ordered[-limit:]


def _normalize(data: dict[str, Any]) -> dict[str, list[str]]:
    return {
        "message_ids": _cap_recent(data.get("message_ids"), 500),
        "in_flight": _cap_recent(data.get("in_flight"), 100),
    }


def _read_unlocked() -> dict[str, list[str]]:
    p = state_path()
    if not p.is_file():
        return {"message_ids": [], "in_flight": []}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"message_ids": [], "in_flight": []}
    return _normalize(data) if isinstance(data, dict) else {"message_ids": [], "in_flight": []}


def _write_unlocked(data: dict[str, list[str]]) -> None:
    p = state_path()
    p.write_text(
        json.dumps(_normalize(data), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _with_lock(mutator: Callable[[dict[str, list[str]]], dict[str, list[str]]]) -> None:
    p = state_path()
    lock_path = p.with_suffix(".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as lockf:
        fcntl.flock(lockf.fileno(), fcntl.LOCK_EX)
        try:
            data = _read_unlocked()
            _write_unlocked(mutator(data))
        finally:
            fcntl.flock(lockf.fileno(), fcntl.LOCK_UN)


def load_dispatched_ids() -> set[str]:
    return set(_read_unlocked().get("message_ids") or [])


def load_in_flight_ids() -> set[str]:
    return set(_read_unlocked().get("in_flight") or [])


def is_dispatched(message_id: str) -> bool:
    return (message_id or "").strip() in load_dispatched_ids()


def is_in_flight(message_id: str) -> bool:
    return (message_id or "").strip() in load_in_flight_ids()


def claim_message(message_id: str) -> str:
    """Claim one message under the file lock. Return claimed, in_flight, or dispatched."""
    mid = (message_id or "").strip()
    if not mid:
        return "claimed"
    status = "claimed"

    def _mut(data: dict[str, list[str]]) -> dict[str, list[str]]:
        nonlocal status
        ids = list(data.get("message_ids") or [])
        flight = list(data.get("in_flight") or [])
        if mid in ids:
            status = "dispatched"
            return data
        if mid in flight:
            status = "in_flight"
            return data
        flight.append(mid)
        status = "claimed"
        return {"message_ids": ids, "in_flight": flight}

    _with_lock(_mut)
    return status


def mark_dispatched(message_id: str) -> None:
    mid = (message_id or "").strip()
    if not mid:
        return

    def _mut(data: dict[str, list[str]]) -> dict[str, list[str]]:
        ids = [item for item in list(data.get("message_ids") or []) if item != mid]
        ids.append(mid)
        flight = [item for item in list(data.get("in_flight") or []) if item != mid]
        return {"message_ids": ids, "in_flight": flight}

    _with_lock(_mut)


def mark_in_flight(message_id: str) -> None:
    mid = (message_id or "").strip()
    if not mid:
        return

    def _mut(data: dict[str, list[str]]) -> dict[str, list[str]]:
        flight = [item for item in list(data.get("in_flight") or []) if item != mid]
        flight.append(mid)
        return {**data, "in_flight": flight}

    _with_lock(_mut)


def clear_all_in_flight() -> None:
    """Drop stale in_flight after bridge restart (prior worker did not finish bookkeeping)."""

    def _mut(data: dict[str, list[str]]) -> dict[str, list[str]]:
        if not data.get("in_flight"):
            return data
        return {**data, "in_flight": []}

    _with_lock(_mut)


def clear_in_flight(message_id: str) -> None:
    mid = (message_id or "").strip()
    if not mid:
        return

    def _mut(data: dict[str, list[str]]) -> dict[str, list[str]]:
        flight = list(data.get("in_flight") or [])
        if mid not in flight:
            return data
        return {**data, "in_flight": [item for item in flight if item != mid]}

    _with_lock(_mut)