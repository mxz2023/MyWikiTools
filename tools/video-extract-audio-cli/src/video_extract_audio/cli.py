"""video-extract-audio / vea: write a video's audio to wav or mp3."""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Optional

import typer

from video_extract_audio import help_text as ht
from video_extract_audio.command import (
    DEFAULT_MP3_BITRATE,
    ExtractPlan,
    apply_format_suffix,
    build_ffmpeg_command,
    codec_for,
    default_output_path,
    ensure_audio_track,
    locate_ffmpeg_executable,
    normalize_bitrate,
    resolve_format,
)
from video_extract_audio.errors import ToolError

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
        name = "video-extract-audio"
    cli_command().main(prog_name=name)


@typer_app.command(
    help=ht.ROOT_HELP,
    epilog=ht.EPILOG,
    no_args_is_help=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)
def extract(
    video: Path = typer.Argument(..., help=ht.ARG_VIDEO),
    output_path: Optional[Path] = typer.Argument(None, metavar="OUTPUT", help=ht.ARG_OUTPUT),
    output: Optional[Path] = typer.Option(None, "-o", "--output", help=ht.OPT_OUTPUT),
    audio_format: Optional[str] = typer.Option(None, "--format", help=ht.OPT_FORMAT),
    bitrate: Optional[str] = typer.Option(None, "--bitrate", "-b", help=ht.OPT_BITRATE),
    track: int = typer.Option(0, "--track", min=0, help=ht.OPT_TRACK),
    force: bool = typer.Option(False, "--force", "-f", help=ht.OPT_FORCE),
    dry_run: bool = typer.Option(False, "--dry-run", help=ht.OPT_DRY_RUN),
    ffmpeg: str = typer.Option("ffmpeg", "--ffmpeg", help=ht.OPT_FFMPEG),
    json_output: bool = typer.Option(False, "--json-output", "-j", help=ht.OPT_JSON_OUTPUT),
    json_errors: bool = typer.Option(False, "--json-errors", "-e", help=ht.OPT_JSON_ERRORS),
    lang: str = typer.Option("both", "--lang", help=ht.OPT_LANG),
) -> None:
    del lang
    try:
        _extract(
            video=video,
            output_path=output_path,
            output=output,
            audio_format=audio_format,
            bitrate=bitrate,
            track=track,
            force=force,
            dry_run=dry_run,
            ffmpeg=ffmpeg,
            json_output=json_output,
        )
    except ToolError as err:
        _fail(err, json_errors)


def _extract(
    *,
    video: Path,
    output_path: Path | None,
    output: Path | None,
    audio_format: str | None,
    bitrate: str | None,
    track: int,
    force: bool,
    dry_run: bool,
    ffmpeg: str,
    json_output: bool,
) -> None:
    video = _existing_file(video, "视频")
    chosen = resolve_format(audio_format, output or output_path)
    destination = _choose_output(video, output_path, output, chosen)
    if destination.exists() and destination.is_dir():
        raise ToolError(2, f"输出路径是目录：{destination}")
    destination = apply_format_suffix(destination, chosen)
    chosen = resolve_format(audio_format, destination)
    if bitrate is not None and chosen != "mp3":
        raise ToolError(2, "wav 不使用码率，去掉 --bitrate，或改成 mp3")
    mp3_bitrate = normalize_bitrate(bitrate) if bitrate is not None else DEFAULT_MP3_BITRATE
    if destination.resolve() == video.resolve():
        raise ToolError(2, "输出路径和原视频相同")
    if not destination.parent.exists():
        raise ToolError(2, f"输出目录不存在：{destination.parent}")
    if destination.exists() and not force:
        raise ToolError(2, f"输出已存在：{destination}。加上 --force 覆盖。")

    ffmpeg_bin = locate_ffmpeg_executable(ffmpeg)
    if not dry_run:
        ensure_audio_track(ffmpeg_bin, video, track)
    plan = ExtractPlan(
        ffmpeg=ffmpeg_bin,
        video=video,
        output=destination,
        audio_format=chosen,
        overwrite=force,
        bitrate=mp3_bitrate,
        track=track,
    )
    command = build_ffmpeg_command(plan)
    payload = {
        "status": "dry-run" if dry_run else "success",
        "video": str(video),
        "output": str(destination),
        "format": chosen,
        "audio_codec": codec_for(chosen),
        "bitrate": mp3_bitrate if chosen == "mp3" else None,
        "track": track,
        "ffmpeg": command,
    }
    if dry_run:
        _emit(payload, json_output, command)
        return
    if not json_output:
        print(f"正在提取音频：{destination.name}", file=sys.stderr)
    _run_ffmpeg(command)
    _emit(payload, json_output, command)


def _choose_output(video: Path, positional: Path | None, option: Path | None, audio_format: str) -> Path:
    if positional is not None and option is not None:
        if positional.expanduser().resolve() != option.expanduser().resolve():
            raise ToolError(2, "位置参数 OUTPUT 和 -o 指向不同文件")
        return option.expanduser().resolve()
    if option is not None:
        return option.expanduser().resolve()
    if positional is not None:
        return positional.expanduser().resolve()
    return default_output_path(video, audio_format).resolve()


def _existing_file(path: Path, label: str) -> Path:
    resolved = path.expanduser().resolve()
    if not resolved.exists():
        raise ToolError(2, f"{label}不存在：{path}")
    if not resolved.is_file():
        raise ToolError(2, f"{label}必须是文件：{path}")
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
