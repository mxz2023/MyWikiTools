from __future__ import annotations

import fcntl
from pathlib import Path
from typing import Any

import yaml

from feishu_notify.bridge.dispatch import configured_harness_names, default_harness
from feishu_notify.bridge.inbound_policy import inbound_read_only
from feishu_notify.config import CONFIG_FILE, load_config
from feishu_notify.constants import CONFIG_DIR

ALLOWED = frozenset({"default_harness", "read_only"})


def bridge_config_public(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = cfg or load_config()
    b = cfg.get("bridge") if isinstance(cfg.get("bridge"), dict) else {}
    return {
        "default_harness": default_harness(cfg),
        "read_only": inbound_read_only(cfg),
        "workspace": b.get("workspace") or "",
    }


def list_harnesses(cfg: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    cfg = cfg or load_config()
    ro = inbound_read_only(cfg)
    names = {"cursor", "codex", "shell"} | configured_harness_names(cfg)
    out: list[dict[str, Any]] = []
    custom = configured_harness_names(cfg)
    for name in sorted(names):
        allowed = True
        if ro and (name == "shell" or name in custom):
            allowed = False
        out.append({"id": name, "label": name, "allowed": allowed})
    return out


def patch_bridge_config(patch: dict[str, Any]) -> dict[str, Any]:
    unknown = set(patch) - ALLOWED
    if unknown:
        raise ValueError(f"不允许修改的字段: {sorted(unknown)}")
    cfg = load_config()
    ro = patch.get("read_only", inbound_read_only(cfg))
    harness = str(patch.get("default_harness") or default_harness(cfg)).lower()
    if ro and (harness == "shell" or harness in configured_harness_names(cfg)):
        raise ValueError("只读模式下不能选用 shell 或自定义 harness")
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    lock = CONFIG_FILE.with_suffix(".lock")
    with lock.open("a+", encoding="utf-8") as lockf:
        fcntl.flock(lockf.fileno(), fcntl.LOCK_EX)
        try:
            on_disk = {}
            if CONFIG_FILE.is_file():
                on_disk = yaml.safe_load(CONFIG_FILE.read_text(encoding="utf-8")) or {}
            if not isinstance(on_disk, dict):
                on_disk = {}
            bridge = on_disk.setdefault("bridge", {})
            if not isinstance(bridge, dict):
                bridge = {}
                on_disk["bridge"] = bridge
            if "default_harness" in patch:
                bridge["default_harness"] = harness
            if "read_only" in patch:
                bridge["read_only"] = bool(patch["read_only"])
            CONFIG_FILE.write_text(
                yaml.safe_dump(on_disk, allow_unicode=True, sort_keys=False),
                encoding="utf-8",
            )
        finally:
            fcntl.flock(lockf.fileno(), fcntl.LOCK_UN)
    return bridge_config_public(load_config())