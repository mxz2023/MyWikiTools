"""Inbound (Feishu → bridge) safety policy.

First principle: chat messages are semi-trusted input; the Agent subprocess must not
get workspace write / unsandboxed shell unless explicitly opted out.
"""

from __future__ import annotations

from typing import Any


def bridge_block(cfg: dict[str, Any]) -> dict[str, Any]:
    block = cfg.get("bridge")
    return block if isinstance(block, dict) else {}


def inbound_read_only(cfg: dict[str, Any]) -> bool:
    """When True, Cursor/Codex run in vendor read-only modes (no --force / no auto-approve)."""
    b = bridge_block(cfg)
    if "read_only" in b:
        return bool(b.get("read_only"))
    return True


def cursor_mode_when_read_only(cfg: dict[str, Any]) -> str:
    b = bridge_block(cfg)
    raw = b.get("cursor")
    opts = raw if isinstance(raw, dict) else {}
    mode = str(opts.get("mode") or "ask").strip().lower()
    if mode not in ("ask", "plan"):
        return "ask"
    return mode