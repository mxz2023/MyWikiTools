"""macOS say, the same engine tts-cli uses, writing one WAV per cue.

Voice order matches tts-cli: Tingting, then Meijia, then Sinji, then any zh_*.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from srt_to_audio.errors import ToolError

SAY_MISSING = "找不到 say 命令。请在 macOS 上使用系统自带的 say。"
NOT_MAC = "这一版只用 macOS 的 say 把字幕读成音频。"
AFCONVERT_MISSING = "找不到 afconvert，无法写成 aiff 或 m4a。请把输出改成 .wav。"

WAVE_DATA_FORMAT = "LEI16@22050"
# say -v ? columns collapse to one space when the voice name is long.
_VOICE_LINE = re.compile(r"^(.+?)\s+(\S+)\s+#\s*(.*)$")
_PREFERRED_ZH = ("Tingting", "Meijia", "Sinji")
_KINDS = {
    ".wav": "wav",
    ".wave": "wav",
    ".aiff": "aiff",
    ".aif": "aiff",
    ".m4a": "m4a",
}


@dataclass(frozen=True)
class Voice:
    name: str
    lang: str
    sample: str


def require_macos_say(which=None, platform: str | None = None) -> str:
    finder = which or shutil.which
    system = sys.platform if platform is None else platform
    if system != "darwin":
        raise ToolError(3, NOT_MAC)
    found = finder("say")
    if not found:
        raise ToolError(3, SAY_MISSING)
    return found


def parse_voice_list(output: str) -> list[Voice]:
    voices: list[Voice] = []
    for line in output.splitlines():
        match = _VOICE_LINE.match(line.rstrip())
        if not match:
            continue
        voices.append(Voice(name=match.group(1), lang=match.group(2), sample=match.group(3)))
    return voices


def pick_chinese_voice(voices: list[Voice]) -> str | None:
    """Prefer Tingting, then Meijia, then Sinji.

    Current macOS lists them as ``Tingting (中文（中国大陆）)``, so a prefix match counts.
    """
    chinese = [voice for voice in voices if voice.lang.lower().startswith("zh")]
    for name in _PREFERRED_ZH:
        for voice in chinese:
            if voice.name == name or voice.name.startswith(name + " ") or voice.name.startswith(name + "("):
                return voice.name
    if chinese:
        return chinese[0].name
    return None


def audio_kind(path: Path) -> str:
    kind = _KINDS.get(path.suffix.lower())
    if kind is None:
        raise ToolError(2, "输出格式只支持 .aiff、.aif、.wav、.m4a")
    return kind


AUDIO_DIR = "音频"
LIBRARY_ENV = "VIDEO_TO_SRT_LIBRARY"


def library_root() -> Path:
    """Same finished-file root as vts: VIDEO_TO_SRT_LIBRARY, else ~/MyResource."""
    override = os.getenv(LIBRARY_ENV)
    if override:
        return Path(override).expanduser()
    return Path.home() / "MyResource"


def default_output_path(srt: Path, library: Path | None = None) -> Path:
    root = library if library is not None else library_root()
    return (root / AUDIO_DIR / f"{srt.stem}.aiff").expanduser()


def build_say_command(
    *,
    voice: str | None,
    rate: int | None,
    output_wav: Path,
    text_file: Path,
) -> list[str]:
    command = ["say"]
    if voice:
        command.extend(["-v", voice])
    if rate is not None:
        command.extend(["-r", str(rate)])
    command.extend(
        [
            "-o",
            str(output_wav),
            "--file-format=WAVE",
            f"--data-format={WAVE_DATA_FORMAT}",
            "-f",
            str(text_file),
        ]
    )
    return command


def afconvert_command(executable: str, source: Path, dest: Path, kind: str) -> list[str]:
    if kind == "aiff":
        return [executable, "-f", "AIFF", "-d", "BEI16@22050", str(source), str(dest)]
    if kind == "m4a":
        return [executable, "-f", "m4af", "-d", "aac", str(source), str(dest)]
    raise ToolError(2, f"不需要转换的格式：{kind}")
