from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import typer

from . import help_text
from .engines.say import SayEngine, SayError

app = typer.Typer(help=help_text.ROOT_HELP, epilog=help_text.EPILOG, invoke_without_command=True)


def read_input(text: str | None, file: Path | None) -> str:
    sources = 0
    if text:
        sources += 1
    if file is not None:
        sources += 1
    stdin_text = ""
    if not sys.stdin.isatty():
        stdin_text = sys.stdin.read()
        if stdin_text.strip():
            sources += 1
    if sources > 1:
        raise typer.BadParameter("文字只能来自一处：参数、--file 或管道")
    if text:
        body = text
    elif file is not None:
        body = file.read_text(encoding="utf-8")
    else:
        body = stdin_text
    if not body.strip():
        raise typer.BadParameter("没有可朗读的文字")
    return body


def _emit(payload: dict, json_output: bool) -> None:
    if json_output:
        typer.echo(json.dumps(payload, ensure_ascii=False))


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    text: Optional[str] = typer.Argument(None, help=help_text.OPT_TEXT),
    file: Optional[Path] = typer.Option(None, "--file", "-f", help=help_text.OPT_FILE),
    voice: Optional[str] = typer.Option(None, "--voice", "-v", help=help_text.OPT_VOICE),
    rate: Optional[int] = typer.Option(None, "--rate", "-r", help=help_text.OPT_RATE),
    json_output: bool = typer.Option(False, "--json-output", help=help_text.OPT_JSON_OUTPUT),
    lang: str = typer.Option("both", "--lang", help=help_text.OPT_LANG),
) -> None:
    del lang
    if ctx.invoked_subcommand is not None:
        return
    engine = SayEngine()
    try:
        body = read_input(text, file)
        chosen = engine.resolve_voice(voice)
        engine.speak(body, voice=chosen, rate=rate)
    except SayError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(3) from exc
    except typer.BadParameter as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    _emit(
        {
            "status": "ok",
            "voice": chosen,
            "characters": len(body),
            "rate": rate,
        },
        json_output,
    )


@app.command("voices", help=help_text.CMD_VOICES)
def voices(
    json_output: bool = typer.Option(False, "--json-output", help=help_text.OPT_JSON_OUTPUT),
) -> None:
    engine = SayEngine()
    try:
        found = engine.list_voices()
    except SayError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(3) from exc
    rows = [{"name": item.name, "lang": item.lang, "sample": item.sample} for item in found]
    if json_output:
        typer.echo(json.dumps(rows, ensure_ascii=False))
        return
    for item in found:
        typer.echo(f"{item.name}\t{item.lang}\t{item.sample}")
