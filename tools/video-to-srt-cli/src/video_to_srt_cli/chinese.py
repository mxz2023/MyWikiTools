"""Turn stored Chinese into the script requested by the subtitle file."""
from functools import lru_cache

from opencc import OpenCC


@lru_cache(maxsize=2)
def _converter(script: str) -> OpenCC:
    return OpenCC("t2s" if script == "hans" else "s2t")


def render_chinese(text: str, script: str) -> str:
    if not text or script not in {"hans", "hant"}:
        return text
    return _converter(script).convert(text)
