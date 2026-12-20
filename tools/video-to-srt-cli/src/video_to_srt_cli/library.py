"""Stable subtitle file names under ~/MyResource/字幕."""
import hashlib
import json
import shutil
import threading
from pathlib import Path

from .capabilities import subtitle_filenames
from .config import SUBTITLE_DIR, _path_component, cache_root
from .store import atomic_write_json

_OUTPUT_NAME_LOCK = threading.Lock()

def subtitle_dir_name(video: Path) -> str:
    """Use the file name without its extension as the subtitle folder."""
    return video.stem or video.name


def srt_filename(dir_name: str, model_name: str, language: str,
                 source_language: str = "en") -> str:
    """Name the SRT after the work and model so a player menu can tell files apart."""
    suffix = subtitle_filenames().get(language)
    if suffix is None:
        raise ValueError(f"不支持的字幕语言模式：{language}")
    return f"{dir_name}.{_path_component(model_name)}.src-{_path_component(source_language)}.{suffix}"


def library_srt_path(root: Path, video: Path, model_name: str, language: str,
                     dir_name: str | None = None, *, source_language: str = "en") -> Path:
    """Keep finished outputs in one folder, namespaced by recognition mode."""
    name = dir_name or subtitle_dir_name(video)
    return root / SUBTITLE_DIR / srt_filename(name, model_name, language, source_language)


def output_names_path(fingerprint: dict) -> Path:
    return cache_root() / fingerprint["sha256"] / "output-names.json"


def load_output_names(fingerprint: dict) -> dict[str, str]:
    path = output_names_path(fingerprint)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"字幕目录名无法读取：{path}（{exc}）") from exc
    raw = data.get("dirs") if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        raise ValueError(f"字幕目录名格式无效：{path}")
    return {str(source): str(name) for source, name in raw.items()
            if isinstance(source, str) and isinstance(name, str)}


def _owned_titles(names: dict[str, str]) -> list[str]:
    found = []
    for name in names.values():
        if name not in found:
            found.append(name)
    return found


def _reservations_path(library: Path) -> Path:
    key = hashlib.sha256(str(library.resolve()).encode()).hexdigest()
    return cache_root() / "titles" / key / "titles.json"


def _load_reservations(library: Path) -> dict[str, str]:
    path = _reservations_path(library)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    raw = data.get("titles") if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        return {}
    return {
        str(title): str(owner)
        for title, owner in raw.items()
        if isinstance(title, str) and isinstance(owner, str)
    }


def _remember_title(library: Path, title: str, sha: str) -> None:
    titles = _load_reservations(library)
    if titles.get(title) == sha:
        return
    if title in titles:
        return
    titles[title] = sha
    atomic_write_json(_reservations_path(library), {"version": 1, "titles": titles})


def _title_taken(library: Path, title: str, sha: str) -> bool:
    folder = library / SUBTITLE_DIR
    prefix = f"{title}."
    if folder.is_dir() and any(path.is_file() and path.suffix.lower() == ".srt"
                               and path.name.startswith(prefix) for path in folder.iterdir()):
        return True
    if (library / title).exists():
        return True
    owner = _load_reservations(library).get(title)
    return owner is not None and owner != sha


def _remove_subtitle_dir(directory: Path) -> None:
    if not directory.is_dir():
        return
    files = [path for path in directory.rglob("*") if path.is_file()]
    if any(path.suffix.lower() != ".srt" for path in files):
        return
    shutil.rmtree(directory)


def allocate_output_name(library: Path, video: Path, fingerprint: dict) -> str:
    """Keep the first title for this content. All SRT files share ~/MyResource/字幕."""
    with _OUTPUT_NAME_LOCK:
        names = load_output_names(fingerprint)
        source = str(video.resolve())
        sha = str(fingerprint["sha256"])
        owned = _owned_titles(names)
        if owned:
            chosen = owned[0]
            for extra in owned[1:]:
                _remove_subtitle_dir(library / extra)
            updated = {item: chosen for item in names}
            updated[source] = chosen
            if updated != names:
                atomic_write_json(output_names_path(fingerprint),
                                  {"version": 1, "dirs": updated})
            _remember_title(library, chosen, sha)
            return chosen
        base = subtitle_dir_name(video)
        candidate = base
        number = 2
        while _title_taken(library, candidate, sha):
            candidate = f"{base}-{number}"
            number += 1
        (library / SUBTITLE_DIR).mkdir(parents=True, exist_ok=True)
        atomic_write_json(output_names_path(fingerprint),
                          {"version": 1, "dirs": {source: candidate}})
        _remember_title(library, candidate, sha)
        return candidate

def existing_srt_outputs(root: Path, video: Path, model_name: str,
                         dir_name: str, *, source_language: str = "en") -> dict[str, Path]:
    # Old untagged files cannot prove which source mode produced them.
    # Leave them untouched rather than promoting them to a verified cache hit.
    outputs = {}
    for language in subtitle_filenames():
        path = library_srt_path(root, video, model_name, language, dir_name,
                                source_language=source_language)
        if path.is_file():
            outputs[language] = path
    return outputs
