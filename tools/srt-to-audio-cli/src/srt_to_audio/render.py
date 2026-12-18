"""Read an SRT file and write one spoken audio file."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from srt_to_audio.cues import Cue, parse_srt
from srt_to_audio.edge_audio import edge_voice, require_edge_host, speak_edge
from srt_to_audio.errors import ToolError
from srt_to_audio.say_audio import (
    AFCONVERT_MISSING,
    afconvert_command,
    audio_kind,
    build_say_command,
    default_output_path,
    parse_voice_list,
    pick_chinese_voice,
    require_macos_say,
)
from srt_to_audio.stitch import load_wav, stitch_clips
from srt_to_audio.tone import DELIVERY, infer_tone


def render_srt(
    srt: Path,
    output: Path | None,
    *,
    force: bool,
    dry_run: bool,
    voice: str | None,
    rate: int | None,
    engine: str = "edge",
    show_progress: bool = True,
    which=None,
    runner=None,
    platform: str | None = None,
    speaker=None,
) -> dict:
    finder = which or shutil.which
    run = runner or subprocess.run
    chosen_engine = _engine(engine)
    if chosen_engine == "say":
        if rate is not None and not 1 <= rate <= 600:
            raise ToolError(2, "语速 --rate 须在 1 到 600 之间")
    elif rate is not None:
        raise ToolError(2, "语速 --rate 只对 --engine say 有效")
    source = _existing_srt(srt)
    if output is not None:
        destination = output.expanduser().resolve()
    else:
        destination = default_output_path(source).resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
    _check_destination(source, destination, force)
    kind = audio_kind(destination)
    if chosen_engine == "say":
        require_macos_say(which=finder, platform=platform)
        chosen = voice.strip() if voice else None
        if not chosen:
            chosen = _default_voice(run)
    else:
        require_edge_host(finder, platform)
        chosen = edge_voice(voice)
    cues = _load_cues(source)
    tones = [infer_tone(cue.text) for cue in cues]
    payload = {
        "status": "dry-run" if dry_run else "success",
        "input": str(source),
        "output": str(destination),
        "cues": len(cues),
        "characters": sum(len(cue.text) for cue in cues),
        "voice": chosen,
        "rate": rate if chosen_engine == "say" else None,
        "format": kind,
        "timing": "srt-start",
        "engine": chosen_engine,
    }
    if chosen_engine == "say":
        payload["say"] = build_say_command(
            voice=chosen,
            rate=rate,
            output_wav=Path("cue.wav"),
            text_file=Path("cue.txt"),
        )
    else:
        sample = DELIVERY[tones[0]]
        payload["tones"] = _tone_counts(tones)
        payload["delivery"] = {"tone": tones[0].value, "rate": sample.rate, "pitch": sample.pitch}
    if dry_run:
        return payload

    with tempfile.TemporaryDirectory(prefix="sta-") as folder:
        folder_path = Path(folder)
        clips = []
        for index, cue in enumerate(cues, start=1):
            if show_progress:
                preview = cue.text if len(cue.text) <= 24 else cue.text[:24] + "…"
                verb = "正在说" if chosen_engine == "edge" else "正在朗读"
                print(f"{verb} {index}/{len(cues)}：{preview}", file=sys.stderr)
            text_path = folder_path / f"{index}.txt"
            wav_path = folder_path / f"{index}.wav"
            if chosen_engine == "say":
                _synthesize_cue(
                    index=index,
                    text=cue.text,
                    text_path=text_path,
                    wav_path=wav_path,
                    voice=chosen,
                    rate=rate,
                    runner=run,
                )
            elif speaker is not None:
                speaker(index=index, text=cue.text, wav_path=wav_path, voice=chosen, tone=tones[index - 1])
            else:
                speak_edge(
                    index=index,
                    text=cue.text,
                    wav_path=wav_path,
                    voice=chosen,
                    tone=tones[index - 1],
                    which=finder,
                    runner=run,
                )
            try:
                clips.append(load_wav(wav_path))
            except ToolError as err:
                raise ToolError(1, f"第 {index} 条字幕没有生成可读的 WAV 音频") from err
        stitched = folder_path / "all.wav"
        result = stitch_clips(
            [cue.start_ms for cue in cues],
            cues[-1].end_ms,
            clips,
            stitched,
        )
        _export_audio(stitched, destination, kind, which=finder, runner=run)
    payload["duration_ms"] = result.duration_ms
    payload["shifted_cues"] = result.shifted_cues
    payload["sample_rate"] = result.sample_rate
    return payload


def _engine(value: str) -> str:
    name = value.strip().lower()
    if name not in {"edge", "say"}:
        raise ToolError(2, "引擎只支持 edge 或 say")
    return name


def _tone_counts(tones) -> dict[str, int]:
    counts: dict[str, int] = {}
    for tone in tones:
        counts[tone.value] = counts.get(tone.value, 0) + 1
    return counts


def _existing_srt(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if not resolved.exists():
        raise ToolError(2, f"字幕不存在：{path}")
    if not resolved.is_file():
        raise ToolError(2, f"字幕必须是文件：{path}")
    return resolved


def _check_destination(srt: Path, dest: Path, force: bool) -> None:
    if dest == srt:
        raise ToolError(2, "输出路径和字幕文件相同")
    if not dest.parent.exists():
        raise ToolError(2, f"输出目录不存在：{dest.parent}")
    if dest.exists() and dest.is_dir():
        raise ToolError(2, f"输出路径是目录：{dest}")
    if dest.exists() and not force:
        raise ToolError(2, f"输出已存在：{dest}。加上 --force 覆盖。")


def _load_cues(path: Path) -> list[Cue]:
    try:
        content = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as err:
        raise ToolError(2, f"字幕不是 UTF-8：{path}") from err
    cues = parse_srt(content)
    if not cues:
        raise ToolError(2, "字幕里没有可朗读的文字")
    return cues


def _default_voice(runner) -> str | None:
    completed = runner(["say", "-v", "?"], check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        message = "无法读取 say 声音列表"
        if detail:
            message = f"{message}：{detail}"
        raise ToolError(1, message)
    return pick_chinese_voice(parse_voice_list(completed.stdout or ""))


def _synthesize_cue(
    *,
    index: int,
    text: str,
    text_path: Path,
    wav_path: Path,
    voice: str | None,
    rate: int | None,
    runner,
) -> None:
    text_path.write_text(text + "\n", encoding="utf-8")
    command = build_say_command(voice=voice, rate=rate, output_wav=wav_path, text_file=text_path)
    completed = runner(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        message = f"第 {index} 条字幕朗读失败（say 退出码 {completed.returncode}）"
        if detail:
            message = f"{message}：{detail}"
        raise ToolError(1, message)
    if not wav_path.is_file() or wav_path.stat().st_size == 0:
        raise ToolError(1, f"第 {index} 条字幕没有生成音频")


def _export_audio(wav_path: Path, dest: Path, kind: str, *, which, runner) -> None:
    partial = dest.with_name(f"{dest.stem}.sta-partial{dest.suffix}")
    partial.unlink(missing_ok=True)
    try:
        if kind == "wav":
            shutil.copyfile(wav_path, partial)
        else:
            converter = which("afconvert")
            if not converter:
                raise ToolError(1, AFCONVERT_MISSING)
            command = afconvert_command(converter, wav_path, partial, kind)
            completed = runner(command, check=False, capture_output=True, text=True)
            if completed.returncode != 0:
                detail = (completed.stderr or completed.stdout or "").strip()
                message = "afconvert 失败"
                if detail:
                    message = f"{message}：{detail}"
                raise ToolError(1, message)
            if not partial.is_file() or partial.stat().st_size == 0:
                raise ToolError(1, "afconvert 没有写出音频")
        partial.replace(dest)
    finally:
        partial.unlink(missing_ok=True)
