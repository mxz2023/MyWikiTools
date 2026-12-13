"""Latest successful read. Not a rate-limit cache."""

from __future__ import annotations

import json
import os
import stat
from datetime import datetime
from typing import Any

from xunji.constants import EXIT_GENERAL, data_dir, result_path
from xunji.errors import XunjiError


def _secure_dir(path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    path.chmod(stat.S_IRWXU)


def save_result(kind: str, request: dict[str, Any], body: Any) -> str:
    path = result_path(kind)
    _secure_dir(path.parent)
    document = {
        "saved_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "request": request,
        "body": body,
    }
    payload = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(payload, encoding="utf-8")
    tmp.chmod(stat.S_IRUSR | stat.S_IWUSR)
    os.replace(tmp, path)
    path.chmod(stat.S_IRUSR | stat.S_IWUSR)
    return str(path)


def load_result(kind: str) -> tuple[str, dict[str, Any] | None]:
    path = result_path(kind)
    if not path.exists():
        return str(path), None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise XunjiError(EXIT_GENERAL, "bad_response", "本机保存的结果无法读取") from exc
    if not isinstance(data, dict) or "body" not in data or "request" not in data:
        raise XunjiError(EXIT_GENERAL, "bad_response", "本机保存的结果无法读取")
    return str(path), data


def ensure_data_dir() -> None:
    _secure_dir(data_dir())
