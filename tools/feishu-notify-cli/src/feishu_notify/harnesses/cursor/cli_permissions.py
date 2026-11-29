"""Ensure workspace ``.cursor/cli.json`` allows headless web Q&A but denies writes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _merge_permissions(data: dict[str, Any]) -> dict[str, Any]:
    perms = data.get("permissions")
    if not isinstance(perms, dict):
        perms = {}
    allow = perms.get("allow")
    if not isinstance(allow, list):
        allow = []
    deny = perms.get("deny")
    if not isinstance(deny, list):
        deny = []
    for token in ("WebFetch(*)", "Read(**)"):
        if token not in allow:
            allow.append(token)
    if "Write(**)" not in deny:
        deny.append("Write(**)")
    data["permissions"] = {"allow": allow, "deny": deny}
    return data


def ensure_workspace_cli_permissions(workspace: Path, *, enabled: bool = True) -> Path | None:
    """Write project CLI policy for Feishu bridge (network Q&A, no file writes)."""
    if not enabled:
        return None
    ws = workspace.expanduser().resolve()
    path = ws / ".cursor" / "cli.json"
    existing: dict[str, Any] = {}
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                existing = raw
        except (json.JSONDecodeError, OSError):
            existing = {}
    merged = _merge_permissions(existing)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(merged, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path