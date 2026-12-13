"""Help language from argv or XUNJI_CLI_LANG. Default is both."""

from __future__ import annotations

import os
import sys

Lang = str


def _read_lang() -> Lang:
    argv = sys.argv[1:]
    for index, arg in enumerate(argv):
        if arg == "--lang" and index + 1 < len(argv):
            value = argv[index + 1]
            return value if value in ("both", "en", "zh") else "both"
        if arg.startswith("--lang="):
            value = arg.split("=", 1)[1]
            return value if value in ("both", "en", "zh") else "both"
    env = os.environ.get("XUNJI_CLI_LANG", "")
    if env in ("both", "en", "zh"):
        return env
    return "both"


LANG: Lang = _read_lang()


def T(en: str, zh: str) -> str:
    if LANG == "en":
        return en
    if LANG == "zh":
        return zh
    return f"{en} / {zh}"
