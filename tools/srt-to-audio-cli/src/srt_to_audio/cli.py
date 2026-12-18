"""srt-to-audio / sta: speak an SRT into one audio file."""

from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path
from typing import Optional

import typer

from srt_to_audio import help_text as ht
from srt_to_audio.errors import ToolError
from srt_to_audio.render import render_srt

typer_app = typer.Typer(
    rich_markup_mode=None,
    pretty_exceptions_enable=False,
    add_completion=False,
    context_settings={"help_option_names": ["-h", "--help"]},
)


def cli_command() -> typer.core.TyperCommand:
    command = typer.main.get_command(typer_app)
    if hasattr(command, "commands"):
        command = next(iter(command.commands.values()))
    return command


def app() -> None:
    name = Path(sys.argv[0]).name
    if name in {"__main__.py", "cli.py"}:
        name = "srt-to-audio"
    cli_command().main(prog_name=name)


@typer_app.command(
    help=ht.ROOT_HELP,
    epilog=ht.EPILOG,
    no_args_is_help=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)
def speak(
    srt: Path = typer.Argument(..., help=ht.ARG_SRT),
    output: Optional[Path] = typer.Option(None, "-o", "--output", help=ht.OPT_OUTPUT),
    force: bool = typer.Option(False, "--force", "-f", help=ht.OPT_FORCE),
    dry_run: bool = typer.Option(False, "--dry-run", help=ht.OPT_DRY_RUN),
    voice: Optional[str] = typer.Option(None, "--voice", "-v", help=ht.OPT_VOICE),
    rate: Optional[int] = typer.Option(None, "--rate", "-r", help=ht.OPT_RATE),
    engine: str = typer.Option("edge", "--engine", help=ht.OPT_ENGINE),
    json_output: bool = typer.Option(False, "--json-output", "-j", help=ht.OPT_JSON_OUTPUT),
    json_errors: bool = typer.Option(False, "--json-errors", "-e", help=ht.OPT_JSON_ERRORS),
    lang: str = typer.Option("both", "--lang", help=ht.OPT_LANG),
) -> None:
    del lang
    try:
        payload = render_srt(
            srt,
            output,
            force=force,
            dry_run=dry_run,
            voice=voice,
            rate=rate,
            engine=engine,
            show_progress=not json_output,
        )
    except ToolError as err:
        _fail(err, json_errors)
    _emit(payload, json_output)


def _emit(payload: dict, json_output: bool) -> None:
    if json_output:
        print(json.dumps(payload, ensure_ascii=False))
        return
    if payload["status"] == "dry-run":
        voice = payload["voice"] or "系统默认"
        print(f"输出：{payload['output']}")
        print(f"条数：{payload['cues']}")
        print(f"引擎：{payload['engine']}")
        print(f"声音：{voice}")
        print("对齐：按字幕开始时间插入静音；一句说超出会顺延后面的字幕")
        if payload.get("say"):
            print(shlex.join(payload["say"]))
        else:
            delivery = payload.get("delivery") or {}
            print(
                f"语气：{delivery.get('tone')}，语速 {delivery.get('rate')}，音高 {delivery.get('pitch')}"
            )
        return
    print(payload["output"])
    shifted = payload.get("shifted_cues") or 0
    if shifted:
        print(f"有 {shifted} 条因上一句太长，开始时间往后顺延。", file=sys.stderr)
    else:
        print("各条按字幕开始时间对齐。", file=sys.stderr)


def _fail(err: ToolError, json_errors: bool) -> None:
    if json_errors:
        print(json.dumps({"status": "error", "error": err.message}, ensure_ascii=False), file=sys.stderr)
    else:
        print(err.message, file=sys.stderr)
    raise typer.Exit(code=err.code)
