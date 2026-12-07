"""Stable subtitle file names under ~/MyResource/字幕."""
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


def srt_filename(dir_name: str, model_name: str, language: str) -> str:
    """Name the SRT after the work and model so a player menu can tell files apart."""
    suffix = subtitle_filenames().get(language)
    if suffix is None:
        raise ValueError(f"不支持的字幕语言模式：{language}")
    return f"{dir_name}.{_path_component(model_name)}.{suffix}"


def library_srt_path(root: Path, video: Path, model_name: str, language: str,
                     dir_name: str | None = None) -> Path:
    """Keep every finished SRT in one folder. The file name is title.model.language.srt."""
    name = dir_name or subtitle_dir_name(video)
    return root / SUBTITLE_DIR / srt_filename(name, model_name, language)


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


def _title_taken(library: Path, title: str) -> bool:
    folder = library / SUBTITLE_DIR
    prefix = f"{title}."
    if folder.is_dir() and any(path.is_file() and path.suffix.lower() == ".srt"
                               and path.name.startswith(prefix) for path in folder.iterdir()):
        return True
    return (library / title).exists()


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
            return chosen
        base = subtitle_dir_name(video)
        candidate = base
        number = 2
        while _title_taken(library, candidate):
            candidate = f"{base}-{number}"
            number += 1
        (library / SUBTITLE_DIR).mkdir(parents=True, exist_ok=True)
        atomic_write_json(output_names_path(fingerprint),
                          {"version": 1, "dirs": {source: candidate}})
        return candidate

def _legacy_srt_paths(root: Path, path: Path, dir_name: str, model_name: str,
                      language: str) -> list[Path]:
    plain_name = subtitle_filenames()[language]
    model = _path_component(model_name)
    old = root / dir_name
    return [
        old / path.name,
        old / model / path.name,
        old / model / f"{dir_name}.{plain_name}",
        old / model / plain_name,
        old / f"{dir_name}.{plain_name}",
        old / plain_name,
        path.with_name(f"{dir_name}.{plain_name}"),
        path.with_name(plain_name),
    ]


def existing_srt_outputs(root: Path, video: Path, model_name: str,
                         dir_name: str) -> dict[str, Path]:
    outputs = {}
    for language in subtitle_filenames():
        path = library_srt_path(root, video, model_name, language, dir_name)
        legacies = [item for item in _legacy_srt_paths(root, path, dir_name, model_name, language)
                    if item != path]
        if path.is_file():
            for legacy in legacies:
                if legacy.is_file():
                    legacy.unlink()
            outputs[language] = path
        else:
            for legacy in legacies:
                if legacy.is_file():
                    path.parent.mkdir(parents=True, exist_ok=True)
                    legacy.replace(path)
                    outputs[language] = path
                    break
        emptied = []
        for legacy in legacies:
            parent = legacy.parent
            if parent != path.parent and parent.is_dir() and not any(parent.iterdir()):
                parent.rmdir()
                emptied.append(parent.parent)
        for parent in emptied:
            if parent not in {root, path.parent} and parent.is_dir() and not any(parent.iterdir()):
                parent.rmdir()
    return outputs
