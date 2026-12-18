"""audio-cut / acut: cut one span from an audio file."""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Optional

import typer

from audio_cut import help_text as ht
from audio_cut.command import (
    build_ffmpeg_command,
    default_output_path,
    ensure_span_fits,
    locate_ffmpeg,
    locate_ffprobe,
    probe_duration,
)
from audio_cut.errors import ToolError
from audio_cut.span import format_seconds, resolve_span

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
        name = "audio-cut"
    cli_command().main(prog_name=name)


@typer_app.command(
    help=ht.ROOT_HELP,
    epilog=ht.EPILOG,
    no_args_is_help=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)
def cut(
    source: Path = typer.Argument(..., help=ht.ARG_INPUT),
    output_path: Optional[Path] = typer.Argument(None, metavar="OUTPUT", help=ht.ARG_OUTPUT),
    output: Optional[Path] = typer.Option(None, "-o", "--output", help=ht.OPT_OUTPUT),
    start: str = typer.Option(..., "--start", "-s", help=ht.OPT_START),
    end: Optional[str] = typer.Option(None, "--end", "-e", help=ht.OPT_END),
    duration: Optional[str] = typer.Option(None, "--duration", "-d", help=ht.OPT_DURATION),
    copy: bool = typer.Option(False, "--copy", help=ht.OPT_COPY),
    force: bool = typer.Option(False, "--force", "-f", help=ht.OPT_FORCE),
    dry_run: bool = typer.Option(False, "--dry-run", help=ht.OPT_DRY_RUN),
    ffmpeg: str = typer.Option("ffmpeg", "--ffmpeg", help=ht.OPT_FFMPEG),
    json_output: bool = typer.Option(False, "--json-output", "-j", help=ht.OPT_JSON_OUTPUT),
    json_errors: bool = typer.Option(False, "--json-errors", help=ht.OPT_JSON_ERRORS),
    lang: str = typer.Option("both", "--lang", help=ht.OPT_LANG),
) -> None:
    del lang
    try:
        _cut(
            source=source,
            output_path=output_path,
            output=output,
            start=start,
            end=end,
            duration=duration,
            copy=copy,
            force=force,
            dry_run=dry_run,
            ffmpeg=ffmpeg,
            json_output=json_output,
        )
    except ToolError as err:
        _fail(err, json_errors)


def _cut(
    *,
    source: Path,
    output_path: Path | None,
    output: Path | None,
    start: str,
    end: str | None,
    duration: str | None,
    copy: bool,
    force: bool,
    dry_run: bool,
    ffmpeg: str,
    json_output: bool,
) -> None:
    source = _existing_file(source)
    start_seconds, length_seconds = resolve_span(start, end, duration)
    destination = _choose_output(source, output_path, output)
    if destination.resolve() == source.resolve():
        raise ToolError(2, "输出路径和原音频相同。")
    if copy and destination.suffix.lower() != source.suffix.lower():
        raise ToolError(2, "换格式时不能用 --copy。去掉 --copy，或让输出扩展名和原文件一致。")
    if destination.exists() and destination.is_dir():
        raise ToolError(2, f"输出路径是目录：{destination}")
    if destination.exists() and not force:
        raise ToolError(2, f"输出已存在：{destination}。加上 --force 覆盖。")
    if not destination.parent.exists():
        raise ToolError(2, f"输出目录不存在：{destination.parent}")

    ffmpeg_bin = locate_ffmpeg(ffmpeg)
    if not dry_run:
        media_length = probe_duration(locate_ffprobe(ffmpeg_bin), source)
        ensure_span_fits(start_seconds, length_seconds, media_length)

    command = build_ffmpeg_command(
        ffmpeg=ffmpeg_bin,
        source=source,
        destination=destination,
        start=start_seconds,
        duration=length_seconds,
        copy=copy,
        overwrite=force,
    )
    payload = {
        "status": "dry-run" if dry_run else "ok",
        "input": str(source),
        "output": str(destination),
        "start": start_seconds,
        "end": start_seconds + length_seconds,
        "duration": length_seconds,
        "copy": copy,
        "ffmpeg": command,
    }
    if dry_run:
        _emit(payload, json_output, command)
        return
    if not json_output:
        print(
            f"正在截取 {format_seconds(start_seconds)}–{format_seconds(start_seconds + length_seconds)} 秒：{destination.name}",
            file=sys.stderr,
        )
    _run_ffmpeg(command)
    _emit(payload, json_output, command)


def _choose_output(source: Path, positional: Path | None, option: Path | None) -> Path:
    if positional is not None and option is not None:
        if positional.expanduser().resolve() != option.expanduser().resolve():
            raise ToolError(2, "位置参数 OUTPUT 和 -o 指向不同文件。")
        chosen = option
    elif option is not None:
        chosen = option
    elif positional is not None:
        chosen = positional
    else:
        destination = default_output_path(source).resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        return destination
    destination = chosen.expanduser().resolve()
    if destination.suffix == "":
        suffix = source.suffix if source.suffix else ".m4a"
        destination = destination.with_suffix(suffix)
    return destination


def _existing_file(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if not resolved.exists():
        raise ToolError(2, f"音频不存在：{path}")
    if not resolved.is_file():
        raise ToolError(2, f"音频必须是文件：{path}")
    return resolved


def _run_ffmpeg(command: list[str]) -> None:
    try:
        completed = subprocess.run(command, check=False, stderr=subprocess.PIPE, text=True)
    except OSError as err:
        raise ToolError(1, f"无法启动 ffmpeg：{err}") from err
    if completed.returncode != 0:
        detail = (completed.stderr or "").strip()
        message = f"ffmpeg 失败（退出码 {completed.returncode}）"
        if detail:
            message = f"{message}\n{detail}"
        raise ToolError(1, message)


def _emit(payload: dict, json_output: bool, command: list[str]) -> None:
    if json_output:
        print(json.dumps(payload, ensure_ascii=False))
        return
    if payload["status"] == "dry-run":
        print(shlex.join(command))
        return
    print(payload["output"])


def _fail(err: ToolError, json_errors: bool) -> None:
    if json_errors:
        print(json.dumps({"status": "error", "error": err.message}, ensure_ascii=False), file=sys.stderr)
    else:
        print(err.message, file=sys.stderr)
    raise typer.Exit(code=err.code)
