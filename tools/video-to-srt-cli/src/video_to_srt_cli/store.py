"""Content hash, checkpoints, and saved cues. Finished SRT files do not live here."""
import hashlib
import json
import tempfile
from pathlib import Path

from .config import _path_component, cache_root
from .cues import Cue, cue_from_dict, cue_to_dict
from .interrupt import raise_if_stopped

def cache_item_dir(fingerprint: dict, model_name: str, source_language: str = "en") -> Path:
    return (cache_root() / fingerprint["sha256"] / _path_component(model_name)
            / f"src-{_path_component(source_language)}")

def checkpoint_path(item: Path) -> Path:
    return item / "checkpoint.json"


def cues_store_path(item: Path) -> Path:
    return item / "cues.json"


def checkpoint_identity(fingerprint: dict, model_name: str, device: str,
                        source_language: str = "en") -> dict:
    """Identity for an in-progress checkpoint.

    Completed outputs are keyed by video content, model, and source mode.
    Device stays here so an incompatible unfinished job cannot be resumed.
    English is omitted so older checkpoints still match.
    """
    identity = {
        "sha256": fingerprint["sha256"],
        "size": fingerprint["size"],
        "whisper_model": model_name,
        "device": device,
    }
    if source_language != "en":
        identity["source_language"] = source_language
    return identity


def _same_checkpoint_identity(saved: dict, current: dict) -> bool:
    left = dict(saved)
    right = dict(current)
    left.setdefault("source_language", "en")
    right.setdefault("source_language", "en")
    return left == right


def atomic_write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                     suffix=".tmp", delete=False) as temporary:
        json.dump(value, temporary, ensure_ascii=False)
        temporary.write("\n")
        temporary_path = Path(temporary.name)
    temporary_path.replace(path)


def video_fingerprint(video: Path) -> dict:
    stat = video.stat()
    digest = hashlib.sha256()
    with video.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            raise_if_stopped()
            digest.update(chunk)
    return {"size": stat.st_size, "sha256": digest.hexdigest()}

def load_checkpoint(path: Path, video: Path, model_name: str, device: str,
                    translation_identity: dict | None = None,
                    fingerprint: dict | None = None,
                    source_language: str = "en") -> dict:
    fingerprint = video_fingerprint(video) if fingerprint is None else fingerprint
    identity = checkpoint_identity(fingerprint, model_name, device, source_language)
    if not path.exists():
        return {"version": 1, "identity": identity,
                "translation_identity": translation_identity or {},
                "cues": [], "next_chunk": 0,
                "transcription_complete": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"检查点无法读取：{path}（{exc}）；请先备份或删除检查点后重试") from exc
    if data.get("version") != 1 or not _same_checkpoint_identity(data.get("identity") or {}, identity):
        raise ValueError(f"检查点与当前视频内容或识别参数不匹配：{path}；请使用 --restart-transcription 重建")
    if not isinstance(data.get("cues"), list) or not isinstance(data.get("next_chunk"), int):
        raise ValueError(f"检查点格式无效：{path}；请使用 --restart-transcription 重建")
    new_translation_identity = translation_identity or {}
    if data.get("translation_identity") != new_translation_identity:
        for cue in data["cues"]:
            cue["chinese"] = ""
        data["translation_identity"] = new_translation_identity
        atomic_write_json(path, data)
    return data


def translation_identity_for(args) -> dict:
    return {
        "translator": args.translator,
        "model": (args.codex_model if args.translator == "codex" else
                  args.api_model if args.translator == "api" else None),
        "api_url": args.api_url if args.translator == "api" else None,
    }

def _read_cues_record(item: Path) -> dict | None:
    path = cues_store_path(item)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"已保存的字幕台词无法读取：{path}（{exc}）") from exc
    if not isinstance(data, dict) or not isinstance(data.get("cues"), list):
        raise ValueError(f"已保存的字幕台词格式无效：{path}")
    return data


def load_stored_cues(item: Path, fingerprint: dict, model_name: str,
                     translation_identity: dict | None,
                     source_language: str = "en") -> list[Cue] | None:
    data = _read_cues_record(item)
    if data is None:
        return None
    if data.get("sha256") != fingerprint["sha256"] or data.get("whisper_model") != model_name:
        return None
    if data.get("source_language", "en") != source_language:
        return None
    if data.get("translation_identity") != (translation_identity or {}):
        for cue in data["cues"]:
            if isinstance(cue, dict):
                cue["chinese"] = ""
    return [cue_from_dict(cue) for cue in data["cues"]]


def save_stored_cues(item: Path, cues: list[Cue], fingerprint: dict, model_name: str,
                     translation_identity: dict | None, source: Path,
                     source_language: str = "en") -> list[str]:
    path = cues_store_path(item)
    current = _read_cues_record(item) if path.exists() else None
    sources = []
    if current is not None:
        raw_sources = current.get("sources") or []
        sources = [item for item in raw_sources if isinstance(item, str)]
    resolved = str(source.resolve())
    if resolved not in sources:
        sources.append(resolved)
    record = {
        "version": 1,
        "sha256": fingerprint["sha256"],
        "size": fingerprint["size"],
        "whisper_model": model_name,
        "translation_identity": translation_identity or {},
        "sources": sources,
        "cues": [cue_to_dict(cue) for cue in cues],
    }
    if source_language != "en":
        record["source_language"] = source_language
    atomic_write_json(path, record)
    return sources


def remembered_sources(item: Path, fingerprint: dict, model_name: str) -> list[str]:
    data = _read_cues_record(item)
    if data is None:
        return []
    if data.get("sha256") != fingerprint["sha256"] or data.get("whisper_model") != model_name:
        return []
    raw_sources = data.get("sources") or []
    return [item for item in raw_sources if isinstance(item, str)]


def remember_source(item: Path, fingerprint: dict, model_name: str, source: Path) -> list[str]:
    data = _read_cues_record(item)
    if data is None or data.get("sha256") != fingerprint["sha256"]:
        return []
    if data.get("whisper_model") != model_name:
        return []
    raw_sources = data.get("sources") or []
    sources = [item for item in raw_sources if isinstance(item, str)]
    resolved = str(source.resolve())
    if resolved not in sources:
        sources.append(resolved)
        data["sources"] = sources
        atomic_write_json(cues_store_path(item), data)
    return sources
