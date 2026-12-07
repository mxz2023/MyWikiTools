"""Hear the video. Today the spoken language is English.

A later source language is selected before this node. Word-level alignment
still falls back to a whole-line time when a slice has no time grid.
Ctrl+C is checked between slices, not inside a Whisper call.
"""
import subprocess
import tempfile
from pathlib import Path

from .cues import Cue, cue_from_dict, cue_to_dict, normalize_cues, segment_to_cues
from .interrupt import finish_subprocess, raise_if_stopped
from .progress import progress
from .store import atomic_write_json

def transcribe_window(model, audio, *, vad_filter: bool, language: str = "en"):
    """Transcribe one clip. A bad word-alignment falls back to sentence times."""
    def run(word_timestamps: bool):
        segments, _info = model.transcribe(
            audio, language=language, vad_filter=vad_filter, beam_size=5,
            word_timestamps=word_timestamps, condition_on_previous_text=False)
        return list(segments)

    try:
        return run(True)
    except IndexError:
        progress("这一小段词级对齐失败，改为按整句时间继续。")
        return run(False)


def _mixed_language(detected: str, all_probs) -> str:
    """Mixed hearing only chooses Chinese or English, never a third language."""
    scores = {code: float(score) for code, score in (all_probs or [])}
    chinese = scores.get("zh", 0.0)
    english = scores.get("en", 0.0)
    if chinese == 0 and english == 0:
        return detected if detected in {"zh", "en"} else "zh"
    return "zh" if chinese >= english else "en"


def _speech_spans(window, sample_rate: int):
    from faster_whisper.vad import get_speech_timestamps
    return get_speech_timestamps(window, sampling_rate=sample_rate) or []


def _mixed_core_cues(model, audio, core_start: float, core_end: float, sample_rate: int):
    """Hear each speech span in its own language instead of locking the window."""
    start = round(core_start * sample_rate)
    end = round(core_end * sample_rate)
    window = audio[start:end]
    spans = _speech_spans(window, sample_rate)
    if not spans:
        spans = [{"start": 0, "end": len(window)}]
    cues = []
    for span in spans:
        raise_if_stopped()
        piece = window[int(span["start"]):int(span["end"])]
        if len(piece) < int(sample_rate * 0.3):
            continue
        detected, _probability, all_probs = model.detect_language(piece)
        detected = _mixed_language(detected or "en", all_probs)
        segments = transcribe_window(model, piece, vad_filter=False, language=detected)
        offset = core_start + int(span["start"]) / sample_rate
        for segment in segments:
            for cue in segment_to_cues(segment, offset, detected):
                if cue.line(detected) and cue.end > cue.start:
                    cues.append(cue)
    return cues


def transcribe_chunks(model, audio, window_seconds: int = 60,
                      context_seconds: int = 5, rescue_vad: bool = True,
                      checkpoint: dict | None = None,
                      checkpoint_file: Path | None = None,
                      language: str = "en") -> list[Cue]:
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
        core_end = min(duration, core_start + window_seconds)
        if language == "multi":
            core_cues = _mixed_core_cues(model, audio, core_start, core_end, sample_rate)
        else:
            segments = transcribe_window(model, clip, vad_filter=True, language=language)
            core_cues = []
            for segment in segments:
                for cue in segment_to_cues(segment, clip_start, language):
                    midpoint = (cue.start + cue.end) / 2
                    if (core_start <= midpoint < core_end and cue.line(language)
                            and cue.end > cue.start):
                        core_cues.append(cue)
        cues.extend(core_cues)
        if rescue_vad and language != "multi":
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
                rescue_segments = transcribe_window(
                    model, rescue_audio, vad_filter=False, language=language)
                for segment in rescue_segments:
                    for cue in segment_to_cues(segment, rescue_start, language):
                        midpoint = (cue.start + cue.end) / 2
                        if gap_start <= midpoint < gap_end and cue.line(language):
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
               checkpoint_file: Path | None = None,
               language: str = "en") -> list[Cue]:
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
                                 checkpoint=checkpoint, checkpoint_file=checkpoint_file,
                                 language=language)
