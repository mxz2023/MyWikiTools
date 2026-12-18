"""Neural speech through edge-tts. One mp3 per cue, then afconvert to the WAV stitch expects."""

from __future__ import annotations

import sys
from pathlib import Path

from srt_to_audio.errors import ToolError
from srt_to_audio.say_audio import AFCONVERT_MISSING
from srt_to_audio.tone import DELIVERY, Tone

DEFAULT_VOICE = "zh-CN-XiaoxiaoNeural"
NOT_MAC = "神经网络说话这一版只用 macOS，因为要把音频转成 WAV。"
EDGE_IMPORT = "没有安装 edge-tts，无法用神经网络说话。"


def require_edge_host(which, platform: str | None = None) -> str:
    system = sys.platform if platform is None else platform
    if system != "darwin":
        raise ToolError(3, NOT_MAC)
    converter = which("afconvert")
    if not converter:
        raise ToolError(1, AFCONVERT_MISSING)
    return converter


def edge_voice(voice: str | None) -> str:
    if voice is None or not voice.strip():
        return DEFAULT_VOICE
    name = voice.strip()
    if "Neural" not in name:
        raise ToolError(
            2,
            f"edge 的声音要像 {DEFAULT_VOICE} 这样的名字，不能用 {name}。机械朗读请加 --engine say。",
        )
    return name


def mp3_to_wav_command(executable: str, source: Path, dest: Path) -> list[str]:
    return [executable, "-f", "WAVE", "-d", "LEI16@22050", "-c", "1", str(source), str(dest)]


def speak_edge(
    *,
    index: int,
    text: str,
    wav_path: Path,
    voice: str,
    tone: Tone,
    which,
    runner,
) -> None:
    delivery = DELIVERY[tone]
    mp3_path = wav_path.with_suffix(".mp3")
    try:
        import edge_tts
    except ImportError as err:
        raise ToolError(1, EDGE_IMPORT) from err
    try:
        edge_tts.Communicate(
            text,
            voice,
            rate=delivery.rate,
            pitch=delivery.pitch,
        ).save_sync(str(mp3_path))
    except Exception as err:
        detail = str(err).strip()
        message = f"第 {index} 条字幕没能说出来"
        if detail:
            message = f"{message}：{detail}"
        raise ToolError(1, message) from err
    if not mp3_path.is_file() or mp3_path.stat().st_size == 0:
        raise ToolError(1, f"第 {index} 条字幕没有生成音频")
    converter = which("afconvert")
    if not converter:
        raise ToolError(1, AFCONVERT_MISSING)
    command = mp3_to_wav_command(converter, mp3_path, wav_path)
    completed = runner(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        message = f"第 {index} 条字幕转成 WAV 失败"
        if detail:
            message = f"{message}：{detail}"
        raise ToolError(1, message)
    if not wav_path.is_file() or wav_path.stat().st_size == 0:
        raise ToolError(1, f"第 {index} 条字幕没有生成可读的 WAV 音频")
