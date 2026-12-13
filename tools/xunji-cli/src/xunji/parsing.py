"""Argument checks. Dates are not limited to a local window."""

from __future__ import annotations

import re
from datetime import datetime

from xunji.constants import BODY_TYPES, EXIT_USAGE
from xunji.errors import XunjiError

_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_day(value: str) -> str:
    text = value.strip()
    if not _DAY.fullmatch(text):
        raise XunjiError(EXIT_USAGE, "usage", f"日期格式应为 YYYY-MM-DD：{text}")
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError as exc:
        raise XunjiError(EXIT_USAGE, "usage", f"日期无效：{text}") from exc
    return text


def parse_types(values: list[str] | None) -> list[str] | None:
    if not values:
        return None
    chosen: list[str] = []
    for raw in values:
        name = raw.strip()
        if name not in BODY_TYPES:
            hint = "腰围请用 weist。" if name == "waist" else ""
            raise XunjiError(EXIT_USAGE, "usage", f"不支持的身体类型：{name}。{hint}".strip())
        chosen.append(name)
    return chosen


def parse_non_negative(name: str, value: int | None) -> int | None:
    if value is None:
        return None
    if value < 0:
        raise XunjiError(EXIT_USAGE, "usage", f"{name} 不能为负数")
    return value


def one_flag(yes: bool, no: bool, yes_name: str, no_name: str) -> bool | None:
    if yes and no:
        raise XunjiError(EXIT_USAGE, "usage", f"不能同时使用 {yes_name} 和 {no_name}")
    if yes:
        return True
    if no:
        return False
    return None
