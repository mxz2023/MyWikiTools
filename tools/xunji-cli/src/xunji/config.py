"""~/.config/xunji/config.toml with training and body keys only."""

from __future__ import annotations

import hashlib
import os
import stat
from typing import Any

import tomli_w
import tomllib

from xunji.constants import (
    ENV_BODY_KEY,
    ENV_TRAIN_KEY,
    EXIT_CONFIG,
    EXIT_GENERAL,
    EXIT_USAGE,
    config_dir,
    config_file,
)
from xunji.errors import XunjiError

_FIELDS = {"train": "train_api_key", "body": "body_api_key"}
_ENV = {"train": ENV_TRAIN_KEY, "body": ENV_BODY_KEY}


def _secure_dir(path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    path.chmod(stat.S_IRWXU)


def _chmod_owner_file(path) -> None:
    path.chmod(stat.S_IRUSR | stat.S_IWUSR)


def fingerprint(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]


def load_config() -> dict[str, Any]:
    path = config_file()
    if not path.exists():
        return {}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise XunjiError(EXIT_GENERAL, "bad_response", "配置文件无法读取") from exc
    if not isinstance(data, dict):
        return {}
    return data


def save_config(data: dict[str, str]) -> None:
    directory = config_dir()
    _secure_dir(directory)
    path = config_file()
    tmp = path.with_suffix(".toml.tmp")
    with tmp.open("wb") as handle:
        tomli_w.dump(data, handle)
    _chmod_owner_file(tmp)
    os.replace(tmp, path)
    _chmod_owner_file(path)


def set_key(domain: str, api_key: str) -> None:
    if domain not in _FIELDS:
        raise XunjiError(EXIT_USAGE, "usage", "只能保存 train 或 body")
    key = api_key.strip()
    if not key:
        raise XunjiError(EXIT_USAGE, "usage", "密钥为空")
    current = load_config() if config_file().exists() else {}
    stored: dict[str, str] = {}
    for name in _FIELDS.values():
        value = current.get(name)
        if isinstance(value, str) and value.strip():
            stored[name] = value.strip()
    stored[_FIELDS[domain]] = key
    save_config(stored)


def peek(domain: str) -> str | None:
    env = os.environ.get(_ENV[domain], "")
    if isinstance(env, str) and env.strip():
        return env.strip()
    if not config_file().exists():
        return None
    value = load_config().get(_FIELDS[domain])
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def resolve_key(domain: str, cli_override: str | None) -> str:
    if domain not in _FIELDS:
        raise XunjiError(EXIT_USAGE, "usage", "只能使用 train 或 body")
    if cli_override is not None:
        key = cli_override.strip()
        if not key:
            raise XunjiError(EXIT_USAGE, "usage", "密钥为空")
        return key
    found = peek(domain)
    if found:
        return found
    label = "训练" if domain == "train" else "身体"
    raise XunjiError(
        EXIT_CONFIG,
        "missing_api_key",
        f"还没有{label}密钥。请先执行 xunji config set {domain} --api-key <密钥>",
    )
