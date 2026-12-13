from __future__ import annotations

import re
import shutil
import subprocess
import sys
from collections.abc import Sequence

from .base import Voice

_VOICE_LINE = re.compile(r"^(\S(?:.*?\S)?)\s{2,}(\S+)\s+#\s*(.*)$")
_PREFERRED_ZH = ("Tingting", "Meijia", "Sinji")


class SayError(RuntimeError):
    pass


def parse_voice_list(output: str) -> list[Voice]:
    voices: list[Voice] = []
    for line in output.splitlines():
        match = _VOICE_LINE.match(line.rstrip())
        if not match:
            continue
        voices.append(Voice(name=match.group(1), lang=match.group(2), sample=match.group(3)))
    return voices


def pick_chinese_voice(voices: Sequence[Voice]) -> str | None:
    by_name = {voice.name: voice for voice in voices}
    for name in _PREFERRED_ZH:
        voice = by_name.get(name)
        if voice is not None and voice.lang.lower().startswith("zh"):
            return voice.name
    for voice in voices:
        if voice.lang.lower().startswith("zh"):
            return voice.name
    return None


class SayEngine:
    def __init__(self, runner=None, which=None) -> None:
        self._runner = runner or subprocess.run
        self._which = which or shutil.which

    def ensure_available(self) -> None:
        if sys.platform != "darwin":
            raise SayError("tts 这一版只支持 macOS")
        if self._which("say") is None:
            raise SayError("找不到 say 命令")

    def list_voices(self) -> list[Voice]:
        self.ensure_available()
        completed = self._runner(
            ["say", "-v", "?"],
            check=False,
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "").strip()
            raise SayError(detail or "say -v ? 失败")
        return parse_voice_list(completed.stdout or "")

    def speak(self, text: str, *, voice: str | None, rate: int | None) -> None:
        self.ensure_available()
        chosen = voice if voice else pick_chinese_voice(self.list_voices())
        command = ["say"]
        if chosen:
            command.extend(["-v", chosen])
        if rate is not None:
            command.extend(["-r", str(rate)])
        command.append(text)
        completed = self._runner(command, check=False)
        if completed.returncode != 0:
            raise SayError(f"say 退出码 {completed.returncode}")

    def resolve_voice(self, voice: str | None) -> str | None:
        if voice:
            return voice
        return pick_chinese_voice(self.list_voices())
