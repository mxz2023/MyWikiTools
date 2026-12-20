"""srt-to-video / stv: burn an SRT into a video, or embed it."""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

import typer

from srt_to_video import help_text as ht
from srt_to_video.command import (
    DEFAULT_BURN_FONT_SIZE,
    DEFAULT_BURN_MARGIN_LR,
    DEFAULT_BURN_MARGIN_V,
    MergePlan,
    chars_for_video_width,
    build_ffmpeg_command,
    default_font,
    default_output_path,
    locate_ffmpeg_executable,
    probe_video_size,
    resolve_ffmpeg,
    subtitle_codec_for,
)
from srt_to_video.errors import ToolError
from srt_to_video.srt_prepare import prepare_srt_for_burn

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
        name = "srt-to-video"
    cli_command().main(prog_name=name)


@typer_app.command(
    help=ht.ROOT_HELP,
    epilog=ht.EPILOG,
    no_args_is_help=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)
def merge(
    video: Path = typer.Argument(..., help=ht.ARG_VIDEO),
    srt: Path = typer.Argument(..., help=ht.ARG_SRT),
    output_path: Optional[Path] = typer.Argument(None, metavar="OUTPUT", help=ht.ARG_OUTPUT),
    output: Optional[Path] = typer.Option(None, "-o", "--output", help=ht.OPT_OUTPUT),
    mode: str = typer.Option("burn", "--mode", "-m", help=ht.OPT_MODE),
    force: bool = typer.Option(False, "--force", "-f", help=ht.OPT_FORCE),
    dry_run: bool = typer.Option(False, "--dry-run", help=ht.OPT_DRY_RUN),
    video_codec: str = typer.Option("libx264", "--video-codec", help=ht.OPT_VIDEO_CODEC),
    audio_codec: str = typer.Option("copy", "--audio-codec", help=ht.OPT_AUDIO_CODEC),
    crf: int = typer.Option(20, "--crf", help=ht.OPT_CRF),
    preset: str = typer.Option("medium", "--preset", help=ht.OPT_PRESET),
    font: Optional[str] = typer.Option(None, "--font", help=ht.OPT_FONT),
    fonts_dir: Optional[Path] = typer.Option(None, "--fonts-dir", help=ht.OPT_FONTS_DIR),
    margin: int = typer.Option(DEFAULT_BURN_MARGIN_LR, "--margin", help=ht.OPT_MARGIN),
    margin_v: Optional[int] = typer.Option(None, "--margin-v", help=ht.OPT_MARGIN_V),
    font_size: int = typer.Option(DEFAULT_BURN_FONT_SIZE, "--font-size", help=ht.OPT_FONT_SIZE),
    split_clauses: bool = typer.Option(True, "--split-clauses/--no-split-clauses", help=ht.OPT_SPLIT_CLAUSES),
    wrap_chars: Optional[int] = typer.Option(None, "--wrap-chars", help=ht.OPT_WRAP_CHARS),
    subtitle_codec: Optional[str] = typer.Option(None, "--subtitle-codec", help=ht.OPT_SUBTITLE_CODEC),
    subtitle_language: str = typer.Option("chi", "--subtitle-language", help=ht.OPT_SUBTITLE_LANGUAGE),
    ffmpeg: str = typer.Option("ffmpeg", "--ffmpeg", help=ht.OPT_FFMPEG),
    json_output: bool = typer.Option(False, "--json-output", "-j", help=ht.OPT_JSON_OUTPUT),
    json_errors: bool = typer.Option(False, "--json-errors", "-e", help=ht.OPT_JSON_ERRORS),
    lang: str = typer.Option("both", "--lang", help=ht.OPT_LANG),
) -> None:
    del lang
    try:
        _merge(
            video=video,
            srt=srt,
            output_path=output_path,
            output=output,
            mode=mode,
            force=force,
            dry_run=dry_run,
            video_codec=video_codec,
            audio_codec=audio_codec,
            crf=crf,
            preset=preset,
            font=font,
            fonts_dir=fonts_dir,
            margin=margin,
            margin_v=margin_v,
            font_size=font_size,
            split_clauses=split_clauses,
            wrap_chars=wrap_chars,
            subtitle_codec=subtitle_codec,
            subtitle_language=subtitle_language,
            ffmpeg=ffmpeg,
            json_output=json_output,
        )
    except ToolError as err:
        _fail(err, json_errors)


def _merge(
    *,
    video: Path,
    srt: Path,
    output_path: Path | None,
    output: Path | None,
    mode: str,
    force: bool,
    dry_run: bool,
    video_codec: str,
    audio_codec: str,
    crf: int,
    preset: str,
    font: str | None,
    fonts_dir: Path | None,
    margin: int,
    margin_v: int | None,
    font_size: int,
    split_clauses: bool,
    wrap_chars: int | None,
    subtitle_codec: str | None,
    subtitle_language: str,
    ffmpeg: str,
    json_output: bool,
) -> None:
    if mode not in ("burn", "soft"):
        raise ToolError(2, "mode 只能是 burn 或 soft")
    video = _existing_file(video, "视频")
    srt = _existing_file(srt, "字幕")
    destination = _choose_output(video, output_path, output)
    if destination.resolve() == video.resolve():
        raise ToolError(2, "输出路径和原视频相同")
    if destination.resolve() == srt.resolve():
        raise ToolError(2, "输出路径和字幕文件相同")
    if not destination.parent.exists():
        raise ToolError(2, f"输出目录不存在：{destination.parent}")
    if destination.exists() and not force:
        raise ToolError(2, f"输出已存在：{destination}。加上 --force 覆盖。")
    if destination.exists() and destination.is_dir():
        raise ToolError(2, f"输出路径是目录：{destination}")
    if fonts_dir is not None and not fonts_dir.expanduser().resolve().is_dir():
        raise ToolError(2, f"字体目录不存在：{fonts_dir}")
    if wrap_chars is not None and (wrap_chars < 8 or wrap_chars > 80):
        raise ToolError(2, "wrap-chars 须在 8 到 80 之间")

    ffmpeg_bin = resolve_ffmpeg(ffmpeg, need_subtitles=mode == "burn")
    play_size = probe_video_size(ffmpeg_bin, video) if mode == "burn" else None
    chosen_font = font
    if mode == "burn" and chosen_font is None:
        chosen_font = default_font()
    if chosen_font == "":
        chosen_font = None

    burn_margin_v = margin_v if margin_v is not None else DEFAULT_BURN_MARGIN_V
    burn_margin = margin
    line_limit = wrap_chars
    if mode == "burn" and line_limit is None:
        if play_size is not None:
            line_limit = chars_for_video_width(play_size[0], font_size, burn_margin, burn_margin)
        else:
            line_limit = 14
    srt_for_ffmpeg = srt
    temp_srt: Path | None = None
    if mode == "burn":
        source_srt = srt.read_text(encoding="utf-8-sig")
        try:
            adjusted, split_count, wrap_count = prepare_srt_for_burn(
                source_srt,
                split_clauses=split_clauses,
                wrap_chars=line_limit or 14,
            )
        except ValueError as err:
            raise ToolError(2, str(err)) from err
        if adjusted.strip() and adjusted != source_srt:
            handle = tempfile.NamedTemporaryFile(
                mode="w",
                suffix=".srt",
                delete=False,
                encoding="utf-8",
            )
            handle.write(adjusted)
            handle.close()
            temp_srt = Path(handle.name)
            srt_for_ffmpeg = temp_srt
        if not json_output:
            width_note = f"视频宽 {play_size[0]} 像素，" if play_size else ""
            print(
                f"{width_note}一行最多 {line_limit} 字；按标点拆出 {split_count} 条，换行 {wrap_count} 处",
                file=sys.stderr,
            )

    plan = MergePlan(
        ffmpeg=ffmpeg_bin,
        video=video,
        srt=srt_for_ffmpeg,
        output=destination,
        mode=mode,
        overwrite=force,
        video_codec=video_codec,
        audio_codec=audio_codec,
        crf=crf,
        preset=preset,
        font=chosen_font if mode == "burn" else None,
        fonts_dir=fonts_dir.expanduser().resolve() if mode == "burn" and fonts_dir else None,
        margin_l=margin if mode == "burn" else DEFAULT_BURN_MARGIN_LR,
        margin_r=margin if mode == "burn" else DEFAULT_BURN_MARGIN_LR,
        margin_v=burn_margin_v if mode == "burn" else DEFAULT_BURN_MARGIN_V,
        font_size=font_size if mode == "burn" else DEFAULT_BURN_FONT_SIZE,
        play_size=play_size if mode == "burn" else None,
        subtitle_codec=subtitle_codec if mode == "soft" else None,
        subtitle_language=subtitle_language,
    )
    try:
        command = build_ffmpeg_command(plan)
    except ToolError:
        if temp_srt is not None and not dry_run:
            temp_srt.unlink(missing_ok=True)
        raise
    payload = {
        "status": "dry-run" if dry_run else "success",
        "mode": mode,
        "video": str(video),
        "srt": str(srt),
        "prepared_srt": str(srt_for_ffmpeg) if srt_for_ffmpeg != srt else None,
        "output": str(destination),
        "video_codec": "copy" if mode == "soft" else video_codec,
        "audio_codec": "copy" if mode == "soft" else audio_codec,
        "subtitle_codec": subtitle_codec_for(plan),
        "ffmpeg": command,
    }
    try:
        if dry_run:
            _emit(payload, json_output, command)
            return
        if not json_output:
            if mode == "burn":
                if ffmpeg_bin != locate_ffmpeg_executable(ffmpeg):
                    print(f"PATH 的 ffmpeg 无法烧录，改用：{ffmpeg_bin}", file=sys.stderr)
                print(f"正在烧录字幕，视频会重编码：{destination.name}", file=sys.stderr)
            else:
                print(f"正在嵌入软字幕：{destination.name}", file=sys.stderr)
        _run_ffmpeg(command)
        if not json_output and not dry_run and mode == "soft":
            print(
                "软字幕已写入单独轨道；播放器里需手动开启字幕/CC 才会显示。"
                "若要字幕直接出现在画面上，请去掉 --mode soft（默认烧录）。",
                file=sys.stderr,
            )
        _emit(payload, json_output, command)
    finally:
        if temp_srt is not None and not dry_run:
            temp_srt.unlink(missing_ok=True)


def _choose_output(video: Path, positional: Path | None, option: Path | None) -> Path:
    if positional is not None and option is not None:
        if positional.expanduser().resolve() != option.expanduser().resolve():
            raise ToolError(2, "位置参数 OUTPUT 和 -o 指向不同文件")
        return option.expanduser().resolve()
    if option is not None:
        return option.expanduser().resolve()
    if positional is not None:
        return positional.expanduser().resolve()
    destination = default_output_path(video).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    return destination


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
