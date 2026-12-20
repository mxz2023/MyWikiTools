"""One video from fingerprint to subtitle file.

Nodes, in order:
1. Collect inputs. One file, or every video in one directory.
   Several paths can be added later without changing the nodes below.
2. Group identical contents so they are heard once.
3. Keep the first title for that content.
4. Skip when the requested subtitle files already exist.
5. Hear the registered spoken language, resuming from the checkpoint.
6. Translate any subtitle line that was not heard, using a registered pair.
7. Write one SRT per registered format that was requested.

Ctrl+C during hashing, a slice, or a translation command is a stop, not a failure.
"""
import os
import shutil
import time
from datetime import datetime
from pathlib import Path

from .capabilities import run_translations, speech_language, translation_targets
from .cues import OutputExistsError, cue_from_dict, cue_to_dict
from .interrupt import StopRequested, raise_if_stopped
from .library import allocate_output_name, existing_srt_outputs, library_srt_path
from .progress import _progress_local, colorize, format_duration, progress
from .srt import write_srt_file
from .store import (
    cache_item_dir, checkpoint_identity, checkpoint_path, load_checkpoint,
    load_stored_cues, remember_source, remembered_sources, save_stored_cues,
    translation_identity_for, video_fingerprint,
)
from .transcribe import transcribe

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
    speech = speech_language(getattr(args, "source_language", "en"))
    item = cache_item_dir(fingerprint, model_name, speech.code)
    translation_identity = translation_identity_for(args)
    known_outputs = existing_srt_outputs(library, video, model_name, dir_name,
                                         source_language=speech.code)
    sources = remembered_sources(item, fingerprint, model_name)
    resolved_source = str(video.resolve())
    previous_sources = [source for source in sources if source != resolved_source]
    missing = [language for language in languages if language not in known_outputs]
    if args.output is not None and args.output.exists() and not args.force:
        raise OutputExistsError(f"输出已存在：{args.output}；如需覆盖，使用 --force")
    if not missing and not args.force:
        outputs = [known_outputs[language].resolve() for language in languages]
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(known_outputs[languages[0]], args.output)
            outputs[0] = args.output.resolve()
        remember_source(item, fingerprint, model_name, video)
        report_skipped(video, previous_sources, outputs)
        result = {"status": "skipped", "video": str(video),
                  "outputs": [str(path) for path in outputs], "languages": languages}
        if previous_sources:
            result["matched_source"] = previous_sources[0]
        return result

    progress(f"转写，开始 {colorize(datetime.now().strftime('%H:%M:%S'))}")

    item.mkdir(parents=True, exist_ok=True)
    checkpoint_file = checkpoint_path(item)
    cues = None
    checkpoint = None
    if not args.force and not args.restart_transcription and checkpoint_file.exists():
        checkpoint = load_checkpoint(checkpoint_file, video, model_name, args.device,
                                     translation_identity, fingerprint, speech.code)
        if checkpoint.get("transcription_complete"):
            cues = [cue_from_dict(value) for value in checkpoint.get("cues", [])]
        else:
            if checkpoint.get("next_chunk"):
                progress(f"检测到检查点，将从约 {checkpoint['next_chunk'] * 60} 秒处继续转写。")
            cues = transcribe(video, model_name, args.device, checkpoint=checkpoint,
                              checkpoint_file=checkpoint_file, language=speech.code)
    elif not args.force and not args.restart_transcription:
        cues = load_stored_cues(item, fingerprint, model_name, translation_identity, speech.code)
        if cues is not None:
            progress(f"该文件内容已有转写记录，跳过识别，使用 {len(cues)} 条字幕。")

    if cues is None:
        if checkpoint_file.exists() and (args.force or args.restart_transcription):
            checkpoint_file.unlink()
        checkpoint = load_checkpoint(checkpoint_file, video, model_name, args.device,
                                     translation_identity, fingerprint, speech.code)
        if checkpoint.get("next_chunk"):
            progress(f"检测到检查点，将从约 {checkpoint['next_chunk'] * 60} 秒处继续转写。")
        cues = transcribe(video, model_name, args.device, checkpoint=checkpoint,
                          checkpoint_file=checkpoint_file, language=speech.code)
    raise_if_stopped()
    if not cues:
        raise ValueError(speech.empty_message)
    if checkpoint is None:
        checkpoint = {
            "version": 1,
            "identity": checkpoint_identity(fingerprint, model_name, args.device, speech.code),
            "translation_identity": translation_identity,
            "cues": [cue_to_dict(cue) for cue in cues],
            "next_chunk": 0,
            "transcription_complete": True,
        }
    targets = translation_targets(speech.code, languages)
    if targets:
        run_translations(speech.code, targets, cues, args, checkpoint_file, checkpoint)
    write_languages = list(languages) if args.force else missing
    written: dict[str, Path] = {}
    for language in write_languages:
        destination = library_srt_path(library, video, model_name, language, dir_name,
                                       source_language=speech.code)
        write_srt_file(destination, cues, language)
        written[language] = destination
    if args.output is not None:
        write_srt_file(args.output, cues, languages[0])
        written[languages[0]] = args.output
    save_stored_cues(item, cues, fingerprint, model_name, translation_identity, video, speech.code)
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
