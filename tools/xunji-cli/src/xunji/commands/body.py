"""Body query and local show."""

from __future__ import annotations

from typing import Optional

import typer

from xunji import help_text as ht
from xunji.client import post_json
from xunji.config import resolve_key
from xunji.constants import BODY_QUERY_INTERVAL, BODY_URL, EXIT_GENERAL, EXIT_HTTP_4XX
from xunji.errors import XunjiError
from xunji.parsing import one_flag, parse_day, parse_non_negative, parse_types
from xunji.present import (
    body_lines,
    emit_json,
    emit_lines,
    flags,
    handle,
    network_envelope,
    show_envelope,
)
from xunji.ratelimit import reserve
from xunji.store import load_result, save_result

body_app = typer.Typer(
    help=ht.CMD_BODY,
    no_args_is_help=True,
    rich_markup_mode=None,
    context_settings={"help_option_names": ["-h", "--help"]},
)


def _payload(
    start: str,
    end: str,
    types: list[str] | None,
    latest: bool | None,
    records: bool | None,
    limit: int | None,
    offset: int | None,
) -> dict:
    payload: dict = {"start_date": start, "end_date": end}
    if types:
        payload["types"] = types
    if latest is not None:
        payload["include_latest"] = latest
    if records is not None:
        payload["include_records"] = records
    if limit is not None:
        payload["limit"] = limit
    if offset is not None:
        payload["offset"] = offset
    return payload


@body_app.command("query", help=ht.CMD_BODY_QUERY)
def body_query(
    ctx: typer.Context,
    start: str = typer.Option(..., "--start", help=ht.OPT_START),
    end: str = typer.Option(..., "--end", help=ht.OPT_END),
    body_type: Optional[list[str]] = typer.Option(None, "--type", help=ht.OPT_TYPE),
    latest: bool = typer.Option(False, "--latest", help=ht.OPT_LATEST),
    no_latest: bool = typer.Option(False, "--no-latest", help=ht.OPT_NO_LATEST),
    records: bool = typer.Option(False, "--records", help=ht.OPT_RECORDS),
    no_records: bool = typer.Option(False, "--no-records", help=ht.OPT_NO_RECORDS),
    limit: Optional[int] = typer.Option(None, "--limit", help=ht.OPT_LIMIT),
    offset: Optional[int] = typer.Option(None, "--offset", help=ht.OPT_OFFSET),
    api_key: Optional[str] = typer.Option(None, "--api-key", help=ht.OPT_API_KEY),
    json_output: bool = typer.Option(False, "--json-output", help=ht.OPT_JSON_OUTPUT),
    json_errors: bool = typer.Option(False, "--json-errors", help=ht.OPT_JSON_ERRORS),
) -> None:
    jo, je, timeout = flags(ctx, json_output, json_errors)
    try:
        start_day = parse_day(start)
        end_day = parse_day(end)
        chosen = parse_types(body_type)
        latest_flag = one_flag(latest, no_latest, "--latest", "--no-latest")
        records_flag = one_flag(records, no_records, "--records", "--no-records")
        limit_value = parse_non_negative("limit", limit)
        offset_value = parse_non_negative("offset", offset)
        key = resolve_key("body", api_key)
        wait = reserve("body-query", BODY_QUERY_INTERVAL)
        if wait is not None:
            raise XunjiError(
                EXIT_HTTP_4XX,
                "too_frequent",
                f"本地限频窗口未结束，请等待 {wait} 毫秒。这次没有发请求。",
                retry_after_ms=wait,
            )
        payload = _payload(
            start_day,
            end_day,
            chosen,
            latest_flag,
            records_flag,
            limit_value,
            offset_value,
        )
        result = post_json(BODY_URL, key, payload, timeout, kind="body")
        saved_to = save_result("body", payload, result.body)
        if jo:
            emit_json(network_envelope(result, saved_to))
        else:
            emit_lines(body_lines(result.body) + [f"已保存到 {saved_to}"])
    except XunjiError as err:
        handle(err, json_errors=je)


@body_app.command("show", help=ht.CMD_BODY_SHOW)
def body_show(
    ctx: typer.Context,
    json_output: bool = typer.Option(False, "--json-output", help=ht.OPT_JSON_OUTPUT),
    json_errors: bool = typer.Option(False, "--json-errors", help=ht.OPT_JSON_ERRORS),
) -> None:
    jo, je, _timeout = flags(ctx, json_output, json_errors)
    try:
        path, stored = load_result("body")
        if stored is None:
            raise XunjiError(EXIT_GENERAL, "no_local_sync", "本机还没有身体同步结果")
        if jo:
            emit_json(show_envelope(path, stored))
        else:
            emit_lines(
                body_lines(stored.get("body"))
                + [
                    f"保存时间 {stored.get('saved_at', '')}",
                    "未访问网络",
                    f"本机文件 {path}",
                ]
            )
    except XunjiError as err:
        handle(err, json_errors=je)
