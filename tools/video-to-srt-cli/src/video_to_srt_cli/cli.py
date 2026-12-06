import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path


VIDEO_EXTENSIONS = {
    ".mp4", ".mkv", ".mov", ".m4v", ".avi", ".webm",
    ".ts", ".m2ts", ".wmv", ".flv", ".mpg", ".mpeg",
}
LANGUAGE_FILENAMES = {"zh": "zh.srt", "en": "en.srt", "both": "bilingual.srt"}
SUBTITLE_DIR = "字幕"
LIBRARY_ENV = "VIDEO_TO_SRT_LIBRARY"
CACHE_ENV = "VIDEO_TO_SRT_CACHE"


@dataclass
class Cue:
    start: float
    end: float
    english: str
    chinese: str = ""


class OutputExistsError(ValueError):
    """Raised when a single-file -o path already exists and --force was not given."""


class StopRequested(Exception):
    """The user pressed Ctrl+C. Completed subtitles stay; this is not a failure."""

    def __init__(self, video: Path | None = None):
        self.video = video
        super().__init__("stopped")


_STOP = threading.Event()
_INTERRUPT_HITS = 0
_EXITING = False


def raise_if_stopped() -> None:
    if _STOP.is_set():
        raise StopRequested()


def finish_subprocess(completed):
    """Treat a child killed by Ctrl+C as a stop, not a failed command."""
    raise_if_stopped()
    if completed is None:
        return None
    if getattr(completed, "returncode", 0) == -signal.SIGINT:
        raise StopRequested()
    check = getattr(completed, "check_returncode", None)
    if check is not None:
        check()
    return completed


def _process_was_interrupted(exc: BaseException) -> bool:
    return isinstance(exc, subprocess.CalledProcessError) and (
        _STOP.is_set() or exc.returncode == -signal.SIGINT)


def _finish_immediately(code: int = 130) -> None:
    """Stop without waiting, and hand back named semaphores before exit.

    A running thread cannot be marked daemon. Returning normally makes the
    interpreter join those threads, and a further Ctrl+C becomes a traceback.
    os._exit skips the semaphore hand-back, so do that first, then leave.
    """
    global _EXITING
    if _EXITING:
        os._exit(code)
    _EXITING = True
    try:
        print("已主动终止。", file=sys.stderr, flush=True)
        try:
            from multiprocessing.util import _exit_function
            _exit_function()
        except Exception:
            pass
        try:
            from multiprocessing.resource_tracker import _resource_tracker
            _resource_tracker._stop()
        except Exception:
            pass
    finally:
        os._exit(code)


def _handle_sigint(signum, frame) -> None:
    """Ask workers to finish the current slice. A second Ctrl+C leaves at once."""
    global _INTERRUPT_HITS
    if _EXITING:
        os._exit(130)
    _INTERRUPT_HITS += 1
    _STOP.set()
    if _INTERRUPT_HITS >= 2:
        try:
            _finish_immediately(130)
        finally:
            os._exit(130)
    print("正在停止。当前这一步结束后退出；再按一次 Ctrl+C 会立刻退出。",
          file=sys.stderr, flush=True)


def _begin_interrupt_guard():
    global _INTERRUPT_HITS, _EXITING
    _INTERRUPT_HITS = 0
    _EXITING = False
    _STOP.clear()
    previous = signal.getsignal(signal.SIGINT)
    signal.signal(signal.SIGINT, _handle_sigint)
    return previous


def _end_interrupt_guard(previous) -> None:
    global _INTERRUPT_HITS, _EXITING
    signal.signal(signal.SIGINT, previous)
    _STOP.clear()
    _INTERRUPT_HITS = 0
    _EXITING = False


def library_root(root: Path | None = None) -> Path:
    """Return the folder that stores finished SRT files.

    Pass ``root`` from tests or callers. Otherwise ``VIDEO_TO_SRT_LIBRARY``
    overrides ``~/MyResource``.
    """
    if root is not None:
        return Path(root)
    override = os.getenv(LIBRARY_ENV)
    if override:
        return Path(override).expanduser()
    return Path.home() / "MyResource"


def subtitle_dir_name(video: Path) -> str:
    """Use the file name without its extension as the subtitle folder."""
    return video.stem or video.name


def srt_filename(dir_name: str, model_name: str, language: str) -> str:
    """Name the SRT after the work and model so a player menu can tell files apart."""
    suffix = LANGUAGE_FILENAMES.get(language)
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


_OUTPUT_NAME_LOCK = threading.Lock()
_progress_local = threading.local()


def progress(message: str) -> None:
    """Print a progress line for the video currently running on this thread."""
    label = getattr(_progress_local, "label", "")
    if label:
        print(f"{label} {message}", file=sys.stderr)
    else:
        print(message, file=sys.stderr)


def colorize(text: str) -> str:
    """Highlight text on a color terminal. Piped output stays plain."""
    if os.getenv("NO_COLOR") or not sys.stderr.isatty():
        return text
    return f"\033[1;36m{text}\033[0m"


def format_duration(seconds: float) -> str:
    """Format a finished run as hh:mm:ss."""
    whole = max(0, int(seconds))
    hours, remainder = divmod(whole, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def cache_root() -> Path:
    """Return the folder for in-progress transcripts. Finished SRT files do not go here."""
    override = os.getenv(CACHE_ENV)
    if override:
        return Path(override).expanduser()
    xdg = os.getenv("XDG_CACHE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".cache"
    return base / "video-to-srt"


def _path_component(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("._")
    return cleaned or "default"


def cache_item_dir(fingerprint: dict, model_name: str) -> Path:
    return cache_root() / fingerprint["sha256"] / _path_component(model_name)


def iter_videos(directory: Path):
    """Yield video files under ``directory`` recursively, in sorted path order."""
    for path in sorted(directory.rglob("*")):
        if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS:
            yield path


def checkpoint_path(item: Path) -> Path:
    return item / "checkpoint.json"


def cues_store_path(item: Path) -> Path:
    return item / "cues.json"


def checkpoint_identity(fingerprint: dict, model_name: str, device: str) -> dict:
    """Identity for an in-progress checkpoint.

    Completed outputs are skipped by hash and model only. Device stays here so
    a mismatched in-progress checkpoint still fails instead of resuming.
    """
    return {
        "sha256": fingerprint["sha256"],
        "size": fingerprint["size"],
        "whisper_model": model_name,
        "device": device,
    }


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
                    fingerprint: dict | None = None) -> dict:
    fingerprint = video_fingerprint(video) if fingerprint is None else fingerprint
    identity = checkpoint_identity(fingerprint, model_name, device)
    if not path.exists():
        return {"version": 1, "identity": identity,
                "translation_identity": translation_identity or {},
                "cues": [], "next_chunk": 0,
                "transcription_complete": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"检查点无法读取：{path}（{exc}）；请先备份或删除检查点后重试") from exc
    if data.get("version") != 1 or data.get("identity") != identity:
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


def _legacy_srt_paths(root: Path, path: Path, dir_name: str, model_name: str,
                      language: str) -> list[Path]:
    plain_name = LANGUAGE_FILENAMES[language]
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
    for language in LANGUAGE_FILENAMES:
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
                     translation_identity: dict | None) -> list[Cue] | None:
    data = _read_cues_record(item)
    if data is None:
        return None
    if data.get("sha256") != fingerprint["sha256"] or data.get("whisper_model") != model_name:
        return None
    if data.get("translation_identity") != (translation_identity or {}):
        for cue in data["cues"]:
            if isinstance(cue, dict):
                cue["chinese"] = ""
    return [cue_from_dict(cue) for cue in data["cues"]]


def save_stored_cues(item: Path, cues: list[Cue], fingerprint: dict, model_name: str,
                     translation_identity: dict | None, source: Path) -> list[str]:
    path = cues_store_path(item)
    current = _read_cues_record(item) if path.exists() else None
    sources = []
    if current is not None:
        raw_sources = current.get("sources") or []
        sources = [item for item in raw_sources if isinstance(item, str)]
    resolved = str(source.resolve())
    if resolved not in sources:
        sources.append(resolved)
    atomic_write_json(path, {
        "version": 1,
        "sha256": fingerprint["sha256"],
        "size": fingerprint["size"],
        "whisper_model": model_name,
        "translation_identity": translation_identity or {},
        "sources": sources,
        "cues": [cue_to_dict(cue) for cue in cues],
    })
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


def write_srt_file(destination: Path, cues: list[Cue], language: str) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=destination.parent,
                                     suffix=".srt", delete=False) as temporary:
        temporary.write(format_srt(cues, language))
        temporary_path = Path(temporary.name)
    checked_srt, overlap_count = merge_overlapping_srt(
        temporary_path.read_text(encoding="utf-8"), language)
    if overlap_count:
        temporary_path.write_text(checked_srt, encoding="utf-8")
    progress(f"已检查 {language} 字幕时间段，合并 {overlap_count} 处重叠。")
    temporary_path.replace(destination)


def report_skipped(video: Path, previous_sources: list[str], outputs: list[Path]) -> None:
    progress(f"已转写，跳过：{video}")
    if previous_sources:
        progress(f"内容与此前路径相同：{previous_sources[0]}")
    for path in outputs:
        progress(f"历史字幕：{path}")


def process_one(video: Path, args, library: Path, languages: list[str]) -> dict:
    """Transcribe one video, or reuse the cache when this file name already has the SRTs."""
    if not video.is_file():
        raise ValueError(f"视频不存在：{video}")
    _progress_local.label = video.name
    started = time.perf_counter()
    fingerprint = video_fingerprint(video)
    model_name = args.whisper_model
    dir_name = allocate_output_name(library, video, fingerprint)
    item = cache_item_dir(fingerprint, model_name)
    translation_identity = translation_identity_for(args)
    known_outputs = existing_srt_outputs(library, video, model_name, dir_name)
    sources = remembered_sources(item, fingerprint, model_name)
    resolved_source = str(video.resolve())
    previous_sources = [source for source in sources if source != resolved_source]
    missing = [language for language in languages if language not in known_outputs]
    if not missing and not args.force:
        outputs = [known_outputs[language].resolve() for language in languages]
        remember_source(item, fingerprint, model_name, video)
        report_skipped(video, previous_sources, outputs)
        result = {"status": "skipped", "video": str(video),
                  "outputs": [str(path) for path in outputs], "languages": languages}
        if previous_sources:
            result["matched_source"] = previous_sources[0]
        return result

    progress(f"转写，开始 {colorize(datetime.now().strftime('%H:%M:%S'))}")
    if args.output is not None and args.output.exists() and not args.force:
        raise OutputExistsError(f"输出已存在：{args.output}；如需覆盖，使用 --force")

    item.mkdir(parents=True, exist_ok=True)
    checkpoint_file = checkpoint_path(item)
    cues = None
    checkpoint = None
    if not args.force and not args.restart_transcription and checkpoint_file.exists():
        checkpoint = load_checkpoint(checkpoint_file, video, model_name, args.device,
                                     translation_identity, fingerprint)
        if checkpoint.get("transcription_complete"):
            cues = [cue_from_dict(value) for value in checkpoint.get("cues", [])]
        else:
            if checkpoint.get("next_chunk"):
                progress(f"检测到检查点，将从约 {checkpoint['next_chunk'] * 60} 秒处继续转写。")
            cues = transcribe(video, model_name, args.device, checkpoint=checkpoint,
                              checkpoint_file=checkpoint_file)
    elif not args.force and not args.restart_transcription:
        cues = load_stored_cues(item, fingerprint, model_name, translation_identity)
        if cues is not None:
            progress(f"该文件内容已有转写记录，跳过识别，使用 {len(cues)} 条字幕。")

    if cues is None:
        if checkpoint_file.exists() and (args.force or args.restart_transcription):
            checkpoint_file.unlink()
        checkpoint = load_checkpoint(checkpoint_file, video, model_name, args.device,
                                     translation_identity, fingerprint)
        if checkpoint.get("next_chunk"):
            progress(f"检测到检查点，将从约 {checkpoint['next_chunk'] * 60} 秒处继续转写。")
        cues = transcribe(video, model_name, args.device, checkpoint=checkpoint,
                          checkpoint_file=checkpoint_file)
    raise_if_stopped()
    if not cues:
        raise ValueError("未识别到英语语音")
    if checkpoint is None:
        checkpoint = {
            "version": 1,
            "identity": checkpoint_identity(fingerprint, model_name, args.device),
            "translation_identity": translation_identity,
            "cues": [cue_to_dict(cue) for cue in cues],
            "next_chunk": 0,
            "transcription_complete": True,
        }
    if any(language in {"zh", "both"} for language in languages):
        translate_cues(cues, args.translator, args.batch_size, api_url=args.api_url,
                       api_key=os.getenv("SUBTITLE_API_KEY"), api_model=args.api_model,
                       model=args.codex_model if args.translator == "codex" else None,
                       checkpoint_file=checkpoint_file, checkpoint=checkpoint)
    write_languages = list(languages) if args.force else missing
    written: dict[str, Path] = {}
    for language in write_languages:
        destination = library_srt_path(library, video, model_name, language, dir_name)
        write_srt_file(destination, cues, language)
        written[language] = destination
    if args.output is not None:
        write_srt_file(args.output, cues, languages[0])
        written[languages[0]] = args.output
    save_stored_cues(item, cues, fingerprint, model_name, translation_identity, video)
    checkpoint_file.unlink(missing_ok=True)
    merged = dict(known_outputs)
    merged.update(written)
    completed = [Path(merged[language]).resolve() for language in languages]
    elapsed = time.perf_counter() - started
    finished = datetime.now().strftime("%H:%M:%S")
    progress(
        f"转写完成，结束 {colorize(finished)}，用时 {colorize(format_duration(elapsed))}"
    )
    return {"status": "success", "video": str(video),
            "outputs": [str(path) for path in completed],
            "cue_count": len(cues), "languages": languages,
            "elapsed_seconds": round(elapsed, 1)}


def timestamp(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, remaining = divmod(milliseconds, 3600000)
    minutes, remaining = divmod(remaining, 60000)
    seconds, milliseconds = divmod(remaining, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}"


def format_srt(cues: list[Cue], language: str = "both") -> str:
    if language not in {"zh", "en", "both"}:
        raise ValueError(f"不支持的字幕语言模式：{language}")
    return "\n\n".join(
        f"{number}\n{timestamp(cue.start)} --> {timestamp(subtitle_end(cue))}\n"
        + (f"{cue.chinese}\n" if language in {"zh", "both"} else "")
        + (cue.english if language in {"en", "both"} else "")
        for number, cue in enumerate(cues, 1)
    ) + "\n"


def subtitle_end(cue: Cue, minimum: float = 2.5, maximum: float = 7.0) -> float:
    return cue.start + min(maximum, max(minimum, cue.end - cue.start))


def parse_timestamp(value: str) -> float:
    match = re.fullmatch(r"(\d{2}):(\d{2}):(\d{2}),(\d{3})", value)
    if match is None:
        raise ValueError(f"无效的 SRT 时间码：{value}")
    hours, minutes, seconds, milliseconds = map(int, match.groups())
    return hours * 3600 + minutes * 60 + seconds + milliseconds / 1000


def join_subtitle_fragments(fragments: list[str], chinese: bool) -> str:
    parts = [fragment.strip() for fragment in fragments if fragment.strip()]
    if not parts:
        return ""
    result = parts[0]
    for part in parts[1:]:
        if chinese:
            separator = "" if result.endswith(tuple("。！？!?；;，,、…：:")) else "，"
        else:
            separator = " " if result.endswith(tuple(".!?;,:…")) else ", "
        result += separator + part
    return result


def merge_overlapping_srt(content: str, language: str) -> tuple[str, int]:
    """Merge overlapping SRT entries into one display block per language."""
    expected_lines = 2 if language == "both" else 1
    max_duration = 7.0
    max_line_lengths = [55, 90] if language == "both" else [55 if language == "zh" else 90]
    chinese_lines = [True, False] if language == "both" else [language == "zh"]
    entries = []
    for block in re.split(r"\n\s*\n", content.strip()):
        lines = block.splitlines()
        if len(lines) != expected_lines + 2 or not lines[0].isdigit():
            raise ValueError("SRT 条目格式无效")
        times = lines[1].split(" --> ")
        if len(times) != 2:
            raise ValueError("SRT 时间段格式无效")
        start, end = (parse_timestamp(value) for value in times)
        if end <= start:
            raise ValueError("SRT 时间段结束时间必须晚于开始时间")
        entries.append((start, end, [line.strip() for line in lines[2:]]))
    entries.sort(key=lambda entry: entry[0])
    merged = []
    for start, end, lines in entries:
        if merged and start < merged[-1][1]:
            previous = merged[-1]
            combined = [group + ([] if line in group else [line])
                        for group, line in zip(previous[2], lines)]
            too_long = (max(previous[1], end) - previous[0] > max_duration
                        or any(len(join_subtitle_fragments(group, chinese)) > limit
                               for group, chinese, limit in zip(combined, chinese_lines,
                                                                max_line_lengths)))
            if too_long and start > previous[0] + 0.1:
                previous[1] = start
            else:
                previous[1] = max(previous[1], end)
                previous[2] = combined
                continue
        merged.append([start, end, [[line] for line in lines]])
    rendered = []
    for number, (start, end, line_groups) in enumerate(merged, 1):
        text_lines = [join_subtitle_fragments(group, chinese)
                      for group, chinese in zip(line_groups, chinese_lines)]
        rendered.append(f"{number}\n{timestamp(start)} --> {timestamp(end)}\n"
                        + "\n".join(text_lines))
    return "\n\n".join(rendered) + "\n", len(entries) - len(merged)


def parse_translation(content: str, expected: int) -> list[str]:
    content = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", content.strip(), flags=re.I)
    value = json.loads(content)
    translations = value.get("translations")
    if not isinstance(translations, list) or len(translations) != expected:
        raise ValueError("翻译条目数量与英文字幕数量不一致")
    if any(not isinstance(text, str) or not text.strip() for text in translations):
        raise ValueError("翻译存在空白或非文本条目")
    return [text.strip().replace("\n", " ") for text in translations]


def translation_prompt(lines: list[str]) -> str:
    return (
        "把以下英语视频字幕逐条翻译成简体中文。保持顺序和条目数；简洁自然，适合屏幕阅读；"
        "保留人名和数字的准确性。不要运行工具或读取文件。只返回 JSON 对象，格式为 "
        '{"translations":["第一条","第二条"]}。\n'
        + json.dumps(lines, ensure_ascii=False)
    )


def translate_with_agent(lines: list[str], agent: str, directory: Path,
                         model: str | None = None) -> list[str]:
    prompt = translation_prompt(lines)
    if agent == "codex":
        result_file = directory / "translation.json"
        schema_file = directory / "schema.json"
        schema_file.write_text(json.dumps({
            "type": "object", "properties": {"translations": {
                "type": "array", "items": {"type": "string"}}},
            "required": ["translations"], "additionalProperties": False,
        }), encoding="utf-8")
        command = ["codex", "exec", "--ephemeral", "--skip-git-repo-check",
                   "--sandbox", "read-only", "-C", str(directory),
                   "--output-schema", str(schema_file), "--output-last-message", str(result_file), "-"]
        if model:
            command[2:2] = ["--model", model]
        finish_subprocess(subprocess.run(
            command, input=prompt, text=True, capture_output=True,
            check=False, timeout=600))
        return parse_translation(result_file.read_text(encoding="utf-8"), len(lines))
    if agent == "cursor":
        command = ["agent", "-p", "--mode=ask", "--output-format", "json",
                   "--workspace", str(directory), prompt]
        result = finish_subprocess(subprocess.run(
            command, text=True, capture_output=True, check=False, timeout=600))
        return parse_translation(json.loads(result.stdout)["result"], len(lines))
    raise ValueError(f"不支持的翻译工具：{agent}")


def translate_batch(lines: list[str], api_url: str, api_key: str, model: str) -> list[str]:
    prompt = translation_prompt(lines)
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}],
                       "temperature": 0}).encode()
    request = urllib.request.Request(api_url, data=body, headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {api_key}"})
    with urllib.request.urlopen(request, timeout=180) as response:
        result = json.load(response)
    return parse_translation(result["choices"][0]["message"]["content"], len(lines))


def translate_with_retry(lines: list[str], translator: str, directory: Path,
                         model: str | None = None, api_url: str | None = None,
                         api_key: str | None = None, api_model: str | None = None,
                         batch_label: str = "") -> list[str]:
    """Translate one batch, splitting malformed responses to isolate bad outputs."""
    try:
        if translator == "api":
            if not all((api_url, api_key, api_model)):
                raise ValueError("API 翻译缺少 URL、Key 或模型配置")
            return translate_batch(lines, api_url, api_key, api_model)
        return translate_with_agent(lines, translator, directory, model=model)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        if len(lines) == 1:
            label = f"（批次 {batch_label}）" if batch_label else ""
            raise ValueError(f"单条字幕翻译失败{label}：{exc}；英文原文：{lines[0]}") from exc
        midpoint = len(lines) // 2
        progress(f"翻译批次输出不完整，拆分重试 {len(lines)} 条 → {midpoint}+{len(lines) - midpoint} 条")
        left = translate_with_retry(lines[:midpoint], translator, directory, model=model,
                                    api_url=api_url, api_key=api_key, api_model=api_model,
                                    batch_label=f"{batch_label}.1" if batch_label else "1")
        right = translate_with_retry(lines[midpoint:], translator, directory, model=model,
                                     api_url=api_url, api_key=api_key, api_model=api_model,
                                     batch_label=f"{batch_label}.2" if batch_label else "2")
        return left + right


def translate_cues(cues: list[Cue], translator: str, batch_size: int,
                   api_url: str | None = None, api_key: str | None = None,
                   api_model: str | None = None, model: str | None = None,
                   checkpoint_file: Path | None = None,
                   checkpoint: dict | None = None) -> None:
    total = len(cues)
    for start in range(0, total, batch_size):
        raise_if_stopped()
        batch = cues[start:start + batch_size]
        if all(cue.chinese for cue in batch):
            progress(f"已恢复翻译 {min(start + len(batch), total)}/{total} 条")
            continue
        with tempfile.TemporaryDirectory() as directory:
            translations = translate_with_retry(
                [cue.english for cue in batch], translator, Path(directory), model=model,
                api_url=api_url, api_key=api_key, api_model=api_model,
                batch_label=str(start // batch_size + 1))
        for cue, chinese in zip(batch, translations):
            cue.chinese = chinese
        if checkpoint_file is not None and checkpoint is not None:
            checkpoint["cues"] = [cue_to_dict(cue) for cue in cues]
            atomic_write_json(checkpoint_file, checkpoint)
        progress(f"已翻译 {start + len(batch)}/{total} 条")


def cue_to_dict(cue: Cue) -> dict:
    return {"start": cue.start, "end": cue.end, "english": cue.english,
            "chinese": cue.chinese}


def cue_from_dict(value: dict) -> Cue:
    return Cue(float(value["start"]), float(value["end"]),
               str(value["english"]), str(value.get("chinese", "")))


def segment_to_cues(segment, offset: float) -> list[Cue]:
    words = getattr(segment, "words", None)
    if not words:
        return [Cue(offset + segment.start, offset + segment.end, segment.text.strip())]
    groups = []
    current = []
    for word in words:
        if current and (word.start - current[-1].end > 0.8
                        or word.end - current[0].start > 7):
            groups.append(current)
            current = []
        current.append(word)
    if current:
        groups.append(current)
    return [Cue(offset + group[0].start, offset + group[-1].end + 0.4,
                "".join(word.word for word in group).strip()) for group in groups]


def normalize_cues(cues: list[Cue]) -> list[Cue]:
    cues.sort(key=lambda cue: cue.start)
    merged = []
    for cue in cues:
        if merged and cue.start < subtitle_end(merged[-1]):
            previous = merged[-1]
            same_text = (cue.english.casefold() in previous.english.casefold()
                         or previous.english.casefold() in cue.english.casefold())
            close_start = cue.start - previous.start <= 0.6
            if same_text and close_start:
                if len(cue.english) > len(previous.english):
                    cue.start = previous.start
                    merged[-1] = cue
                else:
                    previous.end = max(previous.end, cue.end)
                continue
            previous.end = max(previous.start + 0.3, cue.start)
        merged.append(cue)
    return merged


def transcribe_window(model, audio, *, vad_filter: bool):
    """Transcribe one clip. A bad word-alignment falls back to sentence times."""
    def run(word_timestamps: bool):
        segments, _info = model.transcribe(
            audio, language="en", vad_filter=vad_filter, beam_size=5,
            word_timestamps=word_timestamps, condition_on_previous_text=False)
        return list(segments)

    try:
        return run(True)
    except IndexError:
        progress("这一小段词级对齐失败，改为按整句时间继续。")
        return run(False)


def transcribe_chunks(model, audio, window_seconds: int = 60,
                      context_seconds: int = 5, rescue_vad: bool = True,
                      checkpoint: dict | None = None,
                      checkpoint_file: Path | None = None) -> list[Cue]:
    sample_rate = 16000
    duration = len(audio) / sample_rate
    cues = ([cue_from_dict(item) for item in checkpoint.get("cues", [])]
            if checkpoint is not None else [])
    next_chunk = checkpoint.get("next_chunk", 0) if checkpoint is not None else 0
    for chunk_index, core_start in enumerate(range(0, int(duration) + 1, window_seconds)):
        raise_if_stopped()
        if core_start >= duration:
            break
        if chunk_index < next_chunk:
            continue
        clip_start = max(0, core_start - context_seconds)
        clip_end = min(duration, core_start + window_seconds + context_seconds)
        clip = audio[round(clip_start * sample_rate):round(clip_end * sample_rate)]
        segments = transcribe_window(model, clip, vad_filter=True)
        core_end = min(duration, core_start + window_seconds)
        core_cues = []
        for segment in segments:
            for cue in segment_to_cues(segment, clip_start):
                midpoint = (cue.start + cue.end) / 2
                if (core_start <= midpoint < core_end and cue.english
                        and cue.end > cue.start):
                    core_cues.append(cue)
        cues.extend(core_cues)
        if rescue_vad:
            gaps = []
            cursor = core_start
            for cue in core_cues:
                if cue.start - cursor > 1.5:
                    gaps.append((cursor, cue.start))
                cursor = max(cursor, cue.end)
            if core_end - cursor > 1.5:
                gaps.append((cursor, core_end))
            for gap_start, gap_end in gaps:
                rescue_start = max(clip_start, gap_start - 1)
                rescue_end = min(clip_end, gap_end + 1)
                rescue_audio = audio[round(rescue_start * sample_rate):round(rescue_end * sample_rate)]
                rescue_segments = transcribe_window(model, rescue_audio, vad_filter=False)
                for segment in rescue_segments:
                    for cue in segment_to_cues(segment, rescue_start):
                        midpoint = (cue.start + cue.end) / 2
                        if gap_start <= midpoint < gap_end and cue.english:
                            cues.append(cue)
        progress(f"已转写 {min(core_start + window_seconds, round(duration))}/{round(duration)} 秒")
        if checkpoint is not None and checkpoint_file is not None:
            checkpoint["cues"] = [cue_to_dict(cue) for cue in cues]
            checkpoint["next_chunk"] = chunk_index + 1
            atomic_write_json(checkpoint_file, checkpoint)
    raise_if_stopped()
    normalized = normalize_cues(cues)
    if checkpoint is not None and checkpoint_file is not None:
        checkpoint["cues"] = [cue_to_dict(cue) for cue in normalized]
        checkpoint["next_chunk"] = (int(duration) + window_seconds - 1) // window_seconds
        checkpoint["transcription_complete"] = True
        atomic_write_json(checkpoint_file, checkpoint)
    return normalized


def transcribe(video: Path, model_name: str, device: str,
               checkpoint: dict | None = None,
               checkpoint_file: Path | None = None) -> list[Cue]:
    if checkpoint and checkpoint.get("transcription_complete"):
        progress(f"该文件内容已有转写记录，跳过识别，使用 {len(checkpoint.get('cues', []))} 条字幕。")
        return [cue_from_dict(item) for item in checkpoint.get("cues", [])]
    import numpy as np
    from faster_whisper import WhisperModel

    with tempfile.TemporaryDirectory() as directory:
        audio = Path(directory) / "audio.f32le"
        finish_subprocess(subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i",
             str(video), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", str(audio)],
            check=False))
        download_root = Path.home() / "MyLLM" / "faster-whisper"
        model = WhisperModel(model_name, device=device, compute_type="auto",
                             download_root=str(download_root))
        return transcribe_chunks(model, np.fromfile(audio, dtype=np.float32),
                                 checkpoint=checkpoint, checkpoint_file=checkpoint_file)


class CliHelpFormatter(argparse.RawDescriptionHelpFormatter):
    """Use the same visible help headings as the project's gmp CLI."""

    def add_usage(self, usage, actions, groups, prefix="Usage: "):
        super().add_usage(usage, actions, groups, prefix)

    def start_section(self, heading):
        super().start_section({"positional arguments": "Arguments",
                               "options": "Options"}.get(heading, heading))


def _video_groups(videos: list[Path]) -> list[list[Path]]:
    """Keep identical file contents together so only one of them is transcribed."""
    grouped: dict[str, list[Path]] = {}
    order: list[str] = []
    for video in videos:
        try:
            digest = video_fingerprint(video)["sha256"]
        except StopRequested as exc:
            if exc.video is None:
                exc.video = video
            raise
        except KeyboardInterrupt:
            raise StopRequested(video) from None
        if digest not in grouped:
            order.append(digest)
            grouped[digest] = []
        grouped[digest].append(video)
    return [grouped[digest] for digest in order]


def _worker_count(requested: int | None, groups: int) -> int:
    if groups <= 1:
        return 1
    auto = min(4, os.cpu_count() or 1)
    chosen = auto if requested is None else requested
    return max(1, min(chosen, groups))


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "generate":
        argv.pop(0)
    elif argv and argv[0] == "describe":
        argv[:1] = ["--describe"]
    json_errors = "--json-errors" in argv or "-e" in argv
    parser = argparse.ArgumentParser(
        prog="video-to-srt",
        usage="%(prog)s [OPTIONS] [COMMAND] [PATH]",
        description="Generate synchronized subtitle files from a local English-language video or directory. / 从本地英语视频或目录生成同步字幕。",
        epilog=("Commands:\n"
                "  generate PATH   Generate SRT files for a video or directory / 为视频或目录生成字幕\n"
                "  describe        Print JSON CLI contract / 输出 JSON 命令契约\n\n"
                "The PATH argument also works without 'generate'. A file is transcribed as-is; "
                "a directory is scanned recursively. / 路径可直接传入。文件直接转写；目录会递归扫描。\n"
                "Default SRT files are written to ~/MyResource/字幕/<title>.<model>.<language>.srt. "
                "/ 默认字幕都写入 ~/MyResource/字幕/<首次文件名>.<模型>.语言.srt。同一内容始终用这一份。重名时末尾加 -2、-3。\n"
                "Command aliases / 命令别名: video-to-srt | vts\n"
                "Defaults / 默认: language=both, translator=codex, whisper-model=medium.\n"
                "Exit codes / 退出码: 0 success or skipped / 成功或跳过; 1 processing error / 处理失败; "
                "2 argument or config error / 参数或配置错误; 130 interrupted / 主动终止。\n"
                "Agent output / Agent 输出: use -j -e for JSON results and errors / "
                "用 -j -e 获取 JSON 结果和错误。"),
        formatter_class=CliHelpFormatter,
        add_help=False)
    parser.add_argument("-h", "--help", action="help",
                        help="Show this help message and exit / 显示帮助并退出")
    parser.add_argument("video", type=Path, nargs="?",
                        help="Local English video file or directory / 本地英语视频文件或目录")
    parser.add_argument("-o", "--output", type=Path,
                        help="Output SRT path for one file and one language; rejected for directories / 单个文件、单种语言的 SRT 输出路径；目录模式不可用")
    parser.add_argument("-w", "--whisper-model", default="medium",
                        help="faster-whisper recognition model (default: medium) / 语音识别模型（默认：medium）")
    parser.add_argument("-d", "--device", default="auto",
                        help="Recognition device: cpu, cuda, auto (default: auto) / 识别设备（默认：auto）")
    parser.add_argument("-t", "--translator", choices=["codex", "cursor", "api"], default="codex",
                        help="Translation backend (default: codex) / 翻译工具（默认：codex）")
    parser.add_argument("-m", "--codex-model",
                        help="Codex translation model (default: Codex config) / Codex 翻译模型（默认：Codex 配置）")
    parser.add_argument("-l", "--language", choices=["zh", "en", "both"], default="both",
                        help="Output language: zh Chinese, en English, both bilingual (default) / 输出语言：zh 中文、en 英文、both 双语（默认）")
    parser.add_argument("-a", "--all-languages", action="store_true",
                        help="Generate Chinese, English and bilingual SRT files / 一次生成中文、英文和双语 SRT")
    parser.add_argument("-u", "--api-url", default=os.getenv("SUBTITLE_API_URL", "https://api.openai.com/v1/chat/completions"),
                        help="Translation API URL (or SUBTITLE_API_URL) / 翻译 API 地址（或环境变量 SUBTITLE_API_URL）")
    parser.add_argument("-M", "--api-model", default=os.getenv("SUBTITLE_API_MODEL"),
                        help="Translation API model (or SUBTITLE_API_MODEL) / 翻译 API 模型（或环境变量 SUBTITLE_API_MODEL）")
    parser.add_argument("-b", "--batch-size", type=int, default=20,
                        help="Translation cues per batch (default: 20) / 每批翻译条数（默认：20）")
    parser.add_argument("-n", "--workers", type=int,
                        help="How many different videos to transcribe at once (default: up to 4) / 同时转写几个不同视频（默认最多 4 个）")
    parser.add_argument("-f", "--force", action="store_true",
                        help="Overwrite existing SRT files / 覆盖已有 SRT 文件")
    parser.add_argument("-r", "--restart-transcription", action="store_true",
                        help="Discard the saved transcript for this file content and start over / 丢弃该文件内容已保存的转写并从头开始")
    parser.add_argument("-j", "--json-output", action="store_true",
                        help="Print a JSON result on stdout / 在标准输出打印 JSON 结果")
    parser.add_argument("-e", "--json-errors", action="store_true",
                        help="Print JSON errors on stderr / 在标准错误打印 JSON 错误")
    parser.add_argument("-s", "--describe", action="store_true",
                        help="Print the CLI contract as JSON and exit / 打印 CLI 的 JSON 契约并退出")
    args = parser.parse_args(argv)
    if args.describe:
        print(json.dumps({
            "command": "video-to-srt",
            "aliases": ["vts"],
            "commands": {"generate": "Generate subtitles from VIDEO",
                         "describe": "Print this JSON contract"},
            "description": "Generate synchronized subtitles from a local English-language video or directory.",
            "input": {
                "file": "Transcribe this file. The extension is not checked; ffmpeg decides.",
                "directory": "Recursively collect videos, then transcribe different files at the same time. One failure does not stop the rest. Identical contents stay in one worker.",
                "extensions": sorted(VIDEO_EXTENSIONS),
            },
            "library": {
                "root": "~/MyResource",
                "env": LIBRARY_ENV,
                "layout": "字幕/<title>.<whisper-model>.{zh,en,bilingual}.srt",
                "duplicate_names": "If <title> is taken by different content, use <title>-2, <title>-3, and so on.",
                "same_content": "The title is fixed the first time this content is seen. Renaming or copying the video reuses that folder and does not write another SRT.",
                "contents": "finished SRT files only",
                "skip": "Skip transcription and translation when this content already has every requested SRT for the whisper model.",
                "missing_language": "Reuse cached English cues and translate; do not run whisper again.",
                "custom_output": "Single-file -o also writes that path. Directory mode rejects -o.",
                "legacy_srt": "SRT files beside the video are not imported.",
            },
            "cache": {
                "root": "~/.cache/video-to-srt",
                "env": CACHE_ENV,
                "layout": "<sha256>/output-names.json and <sha256>/<whisper-model>/{checkpoint.json,cues.json}",
                "contents": "in-progress checkpoint and saved cues; not finished SRT files",
            },
            "arguments": {
                "video": {"type": "path", "required": True,
                          "accepts": ["file", "directory"]},
                "help": {"flag": "--help", "short_flag": "-h"},
                "describe": {"flag": "--describe", "short_flag": "-s", "type": "boolean", "default": False},
                "language": {"flag": "--language", "short_flag": "-l", "choices": ["zh", "en", "both"], "default": "both"},
                "all_languages": {"flag": "--all-languages", "short_flag": "-a", "type": "boolean", "default": False},
                "whisper_model": {"flag": "--whisper-model", "short_flag": "-w", "default": "medium"},
                "device": {"flag": "--device", "short_flag": "-d", "choices": ["cpu", "cuda", "auto"], "default": "auto"},
                "translator": {"flag": "--translator", "short_flag": "-t", "choices": ["codex", "cursor", "api"], "default": "codex"},
                "codex_model": {"flag": "--codex-model", "short_flag": "-m", "default": "Codex configured default"},
                "api_url": {"flag": "--api-url", "short_flag": "-u", "default": "SUBTITLE_API_URL or https://api.openai.com/v1/chat/completions"},
                "api_model": {"flag": "--api-model", "short_flag": "-M", "default": "SUBTITLE_API_MODEL"},
                "batch_size": {"flag": "--batch-size", "short_flag": "-b", "type": "integer", "default": 20},
                "workers": {"flag": "--workers", "short_flag": "-n", "type": "integer",
                            "default": "min(4, CPU count) for a directory; 1 for one file or identical copies"},
                "output": {"flag": "--output", "short_flag": "-o", "type": "path",
                           "default": "~/MyResource/字幕/<title>.<whisper-model>.<language>.srt",
                           "directory": "rejected"},
                "force": {"flag": "--force", "short_flag": "-f", "type": "boolean", "default": False},
                "restart_transcription": {"flag": "--restart-transcription", "short_flag": "-r", "type": "boolean", "default": False},
                "json_output": {"flag": "--json-output", "short_flag": "-j", "type": "boolean", "default": False},
                "json_errors": {"flag": "--json-errors", "short_flag": "-e", "type": "boolean", "default": False},
            },
            "language_modes": {
                "zh": {"meaning": "Chinese translation", "filename": "<stem>.<whisper-model>.zh.srt"},
                "en": {"meaning": "recognized English", "filename": "<stem>.<whisper-model>.en.srt"},
                "both": {"meaning": "Chinese then English", "filename": "<stem>.<whisper-model>.bilingual.srt"},
                "all_languages": ["zh", "en", "both"],
            },
            "progress": "stderr",
            "success_stdout": {
                "default": "output path per line for files that were written",
                "json_file": "JSON object with status success|skipped|error, video, outputs, cue_count and elapsed_seconds on success",
                "json_directory": "JSON object with status and results; each result is success, skipped, or error",
            },
            "error_json_stderr": {"flag": "--json-errors", "shape": {"status": "error", "error": "message"}},
            "progress_stderr": "human-readable progress lines prefixed with the video file name; a finished file reports elapsed time; skips include the previously seen path and historical SRT paths",
            "checkpoint": {
                "path_pattern": "~/.cache/video-to-srt/<sha256>/<whisper-model>/checkpoint.json",
                "identity": ["sha256", "size", "whisper_model", "device"],
                "saved_after": ["each transcription window", "each translation batch"],
                "resume": "automatic when file hash, whisper model, and device match; the absolute path is not required",
                "completed_outputs": "skipped when this file name already has the requested SRTs for the whisper model, even if device differs",
                "removed_after_success": True,
            },
            "exit_codes": {"0": "success or skipped", "1": "processing error",
                           "2": "argument or configuration error", "130": "interrupted by the user"},
        }, ensure_ascii=False))
        return 0
    if args.video is None:
        _argument_error(parser, "必须提供视频文件或目录路径", json_errors)
    if not args.video.exists():
        _argument_error(parser, f"路径不存在：{args.video}", json_errors)
    if args.video.is_dir():
        if args.output is not None:
            _argument_error(parser, "目录模式不能使用 --output；多个视频无法共用一个输出路径", json_errors)
        videos = list(iter_videos(args.video))
        if not videos:
            _argument_error(parser, f"目录中没有可处理的视频：{args.video}", json_errors)
        batch = True
    elif args.video.is_file():
        videos = [args.video]
        batch = False
    else:
        _argument_error(parser, f"路径不是文件或目录：{args.video}", json_errors)
    languages = ["zh", "en", "both"] if args.all_languages else [args.language]
    if args.all_languages and args.output:
        _argument_error(parser, "--output 不能与 --all-languages 一起使用；三个文件会按语言自动命名", json_errors)
    if args.batch_size < 1:
        _argument_error(parser, "--batch-size 必须大于 0", json_errors)
    if args.workers is not None and args.workers < 1:
        _argument_error(parser, "--workers 必须大于 0", json_errors)
    needs_translation = any(language in {"zh", "both"} for language in languages)
    if needs_translation and args.translator == "api" and (not os.getenv("SUBTITLE_API_KEY") or not args.api_model):
        _argument_error(parser, "需要设置 SUBTITLE_API_KEY 和 SUBTITLE_API_MODEL（或传入 --api-model）", json_errors)
    if needs_translation and args.translator != "api" and not shutil.which(
            "codex" if args.translator == "codex" else "agent"):
        _argument_error(parser, f"找不到 {args.translator} 命令，请先安装并登录", json_errors)
    library = library_root()
    results = []
    interrupted: list[Path] = []
    previous_handler = _begin_interrupt_guard()
    try:
        try:
            groups = _video_groups(videos)
        except (KeyboardInterrupt, StopRequested) as exc:
            video = getattr(exc, "video", None) or videos[0]
            interrupted.append(video)
            groups = []
        workers = _worker_count(args.workers, len(groups)) if groups else 1
        if interrupted:
            pass
        elif workers == 1:
            for video in videos:
                if _STOP.is_set():
                    interrupted.append(video)
                    break
                try:
                    results.append(process_one(video, args, library, languages))
                except (KeyboardInterrupt, StopRequested):
                    interrupted.append(video)
                    break
                except OutputExistsError as exc:
                    if not batch:
                        _argument_error(parser, str(exc), json_errors)
                    results.append({"status": "error", "video": str(video), "error": str(exc)})
                    _report_processing_error(video, exc, args.json_output, json_errors)
                except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired,
                        ValueError, KeyError, ImportError, IndexError) as exc:
                    if _process_was_interrupted(exc):
                        interrupted.append(video)
                        break
                    results.append({"status": "error", "video": str(video), "error": str(exc)})
                    _report_processing_error(video, exc, args.json_output, json_errors)
        else:
            print(f"同时转写 {workers} 个视频。", file=sys.stderr)

            def run_group(group: list[Path]) -> list:
                produced = []
                for video in group:
                    if _STOP.is_set():
                        break
                    try:
                        produced.append(process_one(video, args, library, languages))
                    except (KeyboardInterrupt, StopRequested):
                        _STOP.set()
                        produced.append(("__interrupt__", video))
                        break
                    except OutputExistsError as exc:
                        produced.append({"status": "error", "video": str(video), "error": str(exc)})
                        _report_processing_error(video, exc, args.json_output, json_errors)
                    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired,
                            ValueError, KeyError, ImportError, IndexError) as exc:
                        if _process_was_interrupted(exc):
                            _STOP.set()
                            produced.append(("__interrupt__", video))
                            break
                        produced.append({"status": "error", "video": str(video), "error": str(exc)})
                        _report_processing_error(video, exc, args.json_output, json_errors)
                return produced

            finished: dict[str, dict] = {}
            pool = ThreadPoolExecutor(max_workers=workers)
            futures = [pool.submit(run_group, group) for group in groups]
            try:
                for future in as_completed(futures):
                    try:
                        items = future.result()
                    except (KeyboardInterrupt, StopRequested):
                        _STOP.set()
                        continue
                    for item in items:
                        if isinstance(item, tuple) and item and item[0] == "__interrupt__":
                            _STOP.set()
                            if item[1] not in interrupted:
                                interrupted.append(item[1])
                            for pending in futures:
                                pending.cancel()
                        else:
                            finished[str(Path(item["video"]).resolve())] = item
            except (KeyboardInterrupt, StopRequested):
                _STOP.set()
                if not interrupted:
                    interrupted.append(videos[0])
            finally:
                try:
                    pool.shutdown(wait=True, cancel_futures=True)
                except KeyboardInterrupt:
                    _finish_immediately(130)
            results = [finished[str(video.resolve())] for video in videos
                       if str(video.resolve()) in finished]
    finally:
        _end_interrupt_guard(previous_handler)
    if interrupted:
        _report_interrupt(interrupted, results, batch, args.json_output, json_errors)
        return 130
    failed = any(result["status"] == "error" for result in results)
    if args.json_output:
        if batch:
            payload = {"status": "error" if failed else "success", "results": results}
            print(json.dumps(payload, ensure_ascii=False))
        else:
            payload = results[0]
            stream = sys.stderr if json_errors and payload["status"] == "error" else sys.stdout
            print(json.dumps(payload, ensure_ascii=False), file=stream)
    else:
        for result in results:
            if result["status"] == "success":
                for path in result["outputs"]:
                    print(path)
    return 1 if failed else 0


def _report_interrupt(videos: list[Path], results: list, batch: bool, json_output: bool,
                      json_errors: bool) -> None:
    shown = "、".join(str(video) for video in videos)
    message = f"已主动终止。已完成的字幕会保留；未完成的视频下次运行会接着做：{shown}"
    if json_output:
        payload = {"status": "interrupted", "video": str(videos[0]), "error": message}
        if batch:
            payload["results"] = results
        print(json.dumps(payload, ensure_ascii=False),
              file=sys.stderr if json_errors else sys.stdout)
        return
    for result in results:
        if result["status"] == "success":
            for path in result["outputs"]:
                print(path)
    print(message, file=sys.stderr)


def _report_processing_error(video: Path, exc: BaseException, json_output: bool, json_errors: bool) -> None:
    if json_output:
        return
    if json_errors:
        print(json.dumps({"status": "error", "video": str(video), "error": str(exc)},
                         ensure_ascii=False), file=sys.stderr)
        return
    print(f"生成失败：{video}：{exc}", file=sys.stderr)


def _argument_error(parser: argparse.ArgumentParser, message: str, json_errors: bool) -> None:
    if json_errors:
        print(json.dumps({"status": "error", "error": message}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2)
    parser.error(message)


if __name__ == "__main__":
    raise SystemExit(main())
