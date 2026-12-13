"""Training read and local show."""

from __future__ import annotations

from typing import Optional

import typer

from xunji import help_text as ht
from xunji.client import post_json
from xunji.config import resolve_key
from xunji.constants import (
    EXIT_GENERAL,
    EXIT_HTTP_4XX,
    TRAIN_FULL_INTERVAL,
    TRAIN_READ_INTERVAL,
    TRAIN_SCHEMA,
    TRAIN_URL,
)
from xunji.errors import XunjiError
from xunji.parsing import parse_day
from xunji.present import (
    emit_json,
    emit_lines,
    flags,
    handle,
    light_read_hint,
    light_show_hint,
    network_envelope,
    saved_is_full,
    show_envelope,
    train_detail_lines,
    train_lines,
)
from xunji.ratelimit import reserve
from xunji.store import load_result, save_result

train_app = typer.Typer(
    help=ht.CMD_TRAIN,
    no_args_is_help=True,
    rich_markup_mode=None,
    context_settings={"help_option_names": ["-h", "--help"]},
)


def _run_show(json_output: bool, json_errors: bool) -> None:
    try:
        path, stored = load_result("train")
        if stored is None:
            raise XunjiError(EXIT_GENERAL, "no_local_sync", "本机还没有训练同步结果")
        if json_output:
            emit_json(show_envelope(path, stored))
        else:
            body = stored.get("body")
            lines = train_lines(body)
            if saved_is_full(stored):
                detail = train_detail_lines(body)
                if detail:
                    lines.append("")
                    lines.extend(detail)
            else:
                request = stored.get("request")
                day = request.get("datestr") if isinstance(request, dict) else ""
                lines.append(light_show_hint(day if isinstance(day, str) else ""))
            lines.extend(
                [
                    f"保存时间 {stored.get('saved_at', '')}",
                    "未访问网络",
                    f"本机文件 {path}",
                ]
            )
            emit_lines(lines)
    except XunjiError as err:
        handle(err, json_errors=json_errors)


@train_app.command("read", help=ht.CMD_TRAIN_READ)
def train_read(
    ctx: typer.Context,
    date: str = typer.Option(..., "--date", help=ht.OPT_DATE),
    full: bool = typer.Option(False, "--full", help=ht.OPT_FULL),
    api_key: Optional[str] = typer.Option(None, "--api-key", help=ht.OPT_API_KEY),
    json_output: bool = typer.Option(False, "--json-output", help=ht.OPT_JSON_OUTPUT),
    json_errors: bool = typer.Option(False, "--json-errors", help=ht.OPT_JSON_ERRORS),
) -> None:
    jo, je, timeout = flags(ctx, json_output, json_errors)
    try:
        day = parse_day(date)
        key = resolve_key("train", api_key)
        window = TRAIN_FULL_INTERVAL if full else TRAIN_READ_INTERVAL
        bucket = f"train-read-full:{day}" if full else f"train-read:{day}"
        wait = reserve(bucket, window)
        if wait is not None:
            raise XunjiError(
                EXIT_HTTP_4XX,
                "too_frequent",
                f"本地限频窗口未结束，请等待 {wait} 毫秒。这次没有发请求。",
                retry_after_ms=wait,
            )
        payload = {
            "schema_version": TRAIN_SCHEMA,
            "datestr": day,
            "include_full_data": bool(full),
        }
        result = post_json(TRAIN_URL, key, payload, timeout, kind="train")
        saved_to = save_result("train", payload, result.body)
        if jo:
            emit_json(network_envelope(result, saved_to))
        else:
            lines = train_lines(result.body)
            if full:
                detail = train_detail_lines(result.body)
                if detail:
                    lines.append("")
                    lines.extend(detail)
            else:
                lines.append(light_read_hint(day))
            lines.append(f"已保存到 {saved_to}")
            emit_lines(lines)
    except XunjiError as err:
        handle(err, json_errors=je)


@train_app.command("show", help=ht.CMD_TRAIN_SHOW)
def train_show(
    ctx: typer.Context,
    json_output: bool = typer.Option(False, "--json-output", help=ht.OPT_JSON_OUTPUT),
    json_errors: bool = typer.Option(False, "--json-errors", help=ht.OPT_JSON_ERRORS),
) -> None:
    jo, je, _timeout = flags(ctx, json_output, json_errors)
    _run_show(jo, je)
