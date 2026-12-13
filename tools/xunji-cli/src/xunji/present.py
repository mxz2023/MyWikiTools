"""Stdout and stderr. Never print a full API key."""

from __future__ import annotations

import json
from typing import Any

import typer

from xunji.client import HttpResult
from xunji.errors import XunjiError


def flags(ctx: typer.Context, json_output: bool, json_errors: bool) -> tuple[bool, bool, float]:
    root = ctx.find_root()
    obj = root.obj or {}
    return (
        bool(json_output or obj.get("json_output")),
        bool(json_errors or obj.get("json_errors")),
        float(obj.get("timeout") or 30),
    )


def emit_json(payload: dict[str, Any]) -> None:
    typer.echo(json.dumps(payload, ensure_ascii=False, indent=2))


def emit_lines(lines: list[str]) -> None:
    for line in lines:
        typer.echo(line)


def emit_error(err: XunjiError, *, json_errors: bool) -> None:
    if json_errors:
        payload: dict[str, Any] = {"error": err.error, "text": err.text}
        if err.retry_after_ms is not None:
            payload["retry_after_ms"] = err.retry_after_ms
        typer.echo(json.dumps(payload, ensure_ascii=False), err=True)
        return
    typer.echo(err.text, err=True)


def handle(err: XunjiError, *, json_errors: bool) -> None:
    emit_error(err, json_errors=json_errors)
    raise typer.Exit(code=err.code)


def network_envelope(result: HttpResult, saved_to: str) -> dict[str, Any]:
    return {
        "status": result.status,
        "headers": result.headers,
        "body": result.body,
        "saved_to": saved_to,
    }


def show_envelope(saved_to: str, stored: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": None,
        "headers": {},
        "body": stored.get("body"),
        "saved_at": stored.get("saved_at"),
        "request": stored.get("request"),
        "saved_to": saved_to,
    }


def _trains(body: Any) -> list[Any] | None:
    if not isinstance(body, dict):
        return None
    res = body.get("res")
    if isinstance(res, dict) and isinstance(res.get("trains"), list):
        return res["trains"]
    if isinstance(res, list):
        return res
    if isinstance(body.get("trains"), list):
        return body["trains"]
    return None


def train_lines(body: Any) -> list[str]:
    trains = _trains(body)
    if trains is None:
        return ["已保存原始结果。"]
    if not trains:
        return ["这一天没有训练记录。"]
    lines: list[str] = []
    for train in trains:
        if not isinstance(train, dict):
            continue
        date = train.get("datestr")
        title = train.get("title")
        names: list[str] = []
        movements = train.get("movements")
        if isinstance(movements, list):
            for movement in movements:
                if isinstance(movement, dict) and isinstance(movement.get("name"), str):
                    names.append(movement["name"])
        parts: list[str] = []
        if isinstance(date, str) and date:
            parts.append(date)
        if isinstance(title, str) and title.strip():
            parts.append(title.strip())
        elif "title" in train:
            parts.append("（无标题）")
        line = " ".join(parts)
        if names:
            line = f"{line}：{'、'.join(names)}".strip("：")
        if line:
            lines.append(line)
    if not lines:
        return ["已保存原始结果。"]
    return lines


def _plain(value: Any) -> str | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        return text or None
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (int, float)):
        return str(value)
    return None


def _done_label(sett: dict[str, Any]) -> str | None:
    if "done" not in sett:
        return None
    if sett.get("done") is True:
        return "已完成"
    if sett.get("done") is False:
        return "未完成"
    return None


def _heart_text(value: Any) -> str | None:
    if isinstance(value, dict):
        avg = _plain(value.get("avgHeartRate", value.get("avg")))
        high = _plain(value.get("maxHeartRate", value.get("max")))
        low = _plain(value.get("minHeartRate", value.get("min")))
        parts = []
        if avg:
            parts.append(f"平均 {avg}")
        if high:
            parts.append(f"最高 {high}")
        if low:
            parts.append(f"最低 {low}")
        if parts:
            return "心率 " + " ".join(parts)
        return None
    text = _plain(value)
    if text:
        return f"心率 {text}"
    return None


def _set_bits(sett: dict[str, Any]) -> list[str]:
    bits: list[str] = []
    weight = _plain(sett.get("weight")) or _plain(sett.get("weight_kg"))
    unit = _plain(sett.get("unit"))
    reps = _plain(sett.get("reps"))
    if sett.get("selfWeight") is True and weight is None:
        load = "自重"
    elif weight and unit:
        load = f"{weight} {unit}"
    else:
        load = weight
    if load and reps:
        bits.append(f"{load} × {reps} 次")
    elif load:
        bits.append(load)
    elif reps:
        bits.append(f"{reps} 次")
    duration = _plain(sett.get("timeLabel")) or _plain(sett.get("time"))
    if duration:
        bits.append(f"时长 {duration}")
    done = _done_label(sett)
    if done:
        bits.append(done)
    rested = _plain(sett.get("restSeconds"))
    if rested:
        bits.append(f"已休息 {rested} 秒")
    heart = _heart_text(sett.get("heartRate")) or _heart_text(sett.get("metrics"))
    if heart:
        bits.append(heart)
    return bits


def _append_set(lines: list[str], number: int, sett: dict[str, Any], *, indent: str) -> None:
    bits = _set_bits(sett)
    label = f"第{number}组"
    lines.append(indent + "  ".join([label, *bits]))
    items = sett.get("items")
    if isinstance(items, list):
        for item in items:
            if not isinstance(item, dict):
                continue
            name = _plain(item.get("name"))
            inner = item.get("set") if isinstance(item.get("set"), dict) else {}
            child = _set_bits(inner)
            if name:
                lines.append(indent + "  " + "  ".join([name, *child]))
            elif child:
                lines.append(indent + "  " + "  ".join(child))
    drops = sett.get("dropSets")
    if isinstance(drops, list):
        for drop in drops:
            if not isinstance(drop, dict):
                continue
            child = _set_bits(drop)
            if child:
                lines.append(indent + "  递减  " + "  ".join(child))


def train_detail_lines(body: Any) -> list[str]:
    trains = _trains(body)
    if not trains:
        return []
    lines: list[str] = []
    for train in trains:
        if not isinstance(train, dict):
            continue
        note = _plain(train.get("note"))
        if note:
            lines.append(f"备注 {note}")
        heart = _heart_text(train.get("heartRate"))
        if heart:
            lines.append(heart)
        movements = train.get("movements")
        if not isinstance(movements, list):
            continue
        for movement in movements:
            if not isinstance(movement, dict):
                continue
            name = _plain(movement.get("name"))
            lines.append(name or "（无动作名）")
            move_note = _plain(movement.get("note"))
            if move_note:
                lines.append(f"  备注 {move_note}")
            rest = _plain(movement.get("restTime"))
            if rest:
                lines.append(f"  组间休息 {rest} 秒")
            warm = _plain(movement.get("warn_restTime"))
            if warm:
                lines.append(f"  热身组休息 {warm} 秒")
            sets = movement.get("sets")
            if not isinstance(sets, list):
                continue
            for number, sett in enumerate(sets, start=1):
                if isinstance(sett, dict):
                    _append_set(lines, number, sett, indent="  ")
    return lines


def light_read_hint(date: str) -> str:
    if date:
        return (
            f"当前只显示动作名称。要在终端看每组重量、次数和完成情况，"
            f"请执行 xunji train read --date {date} --full"
        )
    return "当前只显示动作名称。要看每组明细，请加上 --full 再读一次。"


def light_show_hint(date: str) -> str:
    if date:
        return (
            f"本机这份是简要数据。要看每组明细，请重新执行 "
            f"xunji train read --date {date} --full"
        )
    return "本机这份是简要数据。要看每组明细，请重新执行 xunji train read --date <日期> --full"


def saved_is_full(stored: dict[str, Any]) -> bool:
    request = stored.get("request")
    if isinstance(request, dict) and request.get("include_full_data") is True:
        return True
    body = stored.get("body")
    if not isinstance(body, dict):
        return False
    res = body.get("res")
    if not isinstance(res, dict):
        return False
    return res.get("include_full_data") is True or res.get("includeFullData") is True


def body_lines(body: Any) -> list[str]:
    if not isinstance(body, dict):
        return ["已保存原始结果。"]
    res = body.get("res")
    if not isinstance(res, dict) or not isinstance(res.get("records"), list):
        return ["已保存原始结果。"]
    records = res["records"]
    if not records:
        return ["没有身体记录。"]
    lines: list[str] = []
    for record in records:
        if not isinstance(record, dict):
            continue
        parts: list[str] = []
        for key in ("datestr", "type", "value", "unit"):
            if key not in record or record[key] is None or record[key] == "":
                continue
            parts.append(str(record[key]))
        if parts:
            lines.append(" ".join(parts))
    if not lines:
        return ["已保存原始结果。"]
    return lines
