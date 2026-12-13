"""Read endpoints, exit codes, and local paths."""

from __future__ import annotations

from pathlib import Path

TRAIN_ORIGIN = "https://trains.xunjiapp.cn"
TRAIN_PATH = "/api_trains_for_llm_v2"
TRAIN_URL = TRAIN_ORIGIN + TRAIN_PATH
TRAIN_SCHEMA = "train_open_api_v2"

BODY_ORIGIN = "https://api.xunjiapp.cn"
BODY_PATH = "/open/body/query_gzip"
BODY_URL = BODY_ORIGIN + BODY_PATH

TRAIN_READ_INTERVAL = 15
TRAIN_FULL_INTERVAL = 30
BODY_QUERY_INTERVAL = 15

BODY_TYPES = frozenset(
    {
        "weight",
        "bodyfat",
        "neck",
        "chest",
        "weist",
        "shoulder",
        "bot",
        "arm_left",
        "arm_right",
        "forearm_left",
        "forearm_right",
        "leg_left",
        "leg_right",
        "cav_left",
        "cav_right",
    }
)

EXIT_OK = 0
EXIT_GENERAL = 1
EXIT_USAGE = 2
EXIT_CONFIG = 3
EXIT_HTTP_4XX = 4
EXIT_HTTP_5XX = 5

ENV_TRAIN_KEY = "XUNJI_TRAIN_API_KEY"
ENV_BODY_KEY = "XUNJI_BODY_API_KEY"
ENV_LANG = "XUNJI_CLI_LANG"


def config_dir() -> Path:
    return Path.home() / ".config" / "xunji"


def config_file() -> Path:
    return config_dir() / "config.toml"


def data_dir() -> Path:
    return Path.home() / ".local" / "share" / "xunji"


def result_path(kind: str) -> Path:
    name = {"train": "last-train.json", "body": "last-body.json"}[kind]
    return data_dir() / name


def ratelimit_path() -> Path:
    return data_dir() / "ratelimit.json"
