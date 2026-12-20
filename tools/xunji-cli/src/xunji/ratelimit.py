"""Local rate-limit windows. Does not read last-train.json or last-body.json."""

from __future__ import annotations

import fcntl
import json
import os
import stat
import time

from xunji.constants import ratelimit_path
from xunji.store import ensure_data_dir


def now() -> float:
    return time.time()


def _read() -> dict[str, float]:
    path = ratelimit_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    parsed: dict[str, float] = {}
    for key, value in data.items():
        if isinstance(key, str) and isinstance(value, (int, float)) and not isinstance(value, bool):
            parsed[key] = float(value)
    return parsed


def _write(state: dict[str, float]) -> None:
    ensure_data_dir()
    path = ratelimit_path()
    tmp = path.with_suffix(path.suffix + ".tmp")
    payload = json.dumps(state, ensure_ascii=False, indent=2) + "\n"
    tmp.write_text(payload, encoding="utf-8")
    tmp.chmod(stat.S_IRUSR | stat.S_IWUSR)
    os.replace(tmp, path)
    path.chmod(stat.S_IRUSR | stat.S_IWUSR)


def reserve(key: str, window_s: float) -> int | None:
    """Return retry_after_ms when the window is still open. Otherwise record this call."""
    ensure_data_dir()
    path = ratelimit_path()
    lock_path = path.with_name(path.name + ".lock")
    with lock_path.open("a+") as lockf:
        fcntl.flock(lockf.fileno(), fcntl.LOCK_EX)
        try:
            state = _read()
            current = now()
            last = state.get(key)
            if last is not None and current - last < window_s:
                remain_ms = int((window_s - (current - last)) * 1000)
                return max(remain_ms, 1)
            state[key] = current
            _write(state)
            return None
        finally:
            fcntl.flock(lockf.fileno(), fcntl.LOCK_UN)

