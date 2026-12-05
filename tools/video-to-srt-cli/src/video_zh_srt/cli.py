import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Cue:
    start: float
    end: float
    english: str
    chinese: str = ""


CACHE_VERSION = 2


def legacy_checkpoint_path(video: Path) -> Path:
    return video.with_name(video.stem + ".video-to-srt.json")


def atomic_write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                     suffix=".tmp", delete=False) as temporary:
        json.dump(value, temporary, ensure_ascii=False)
        temporary.write("\n")
        temporary_path = Path(temporary.name)
    temporary_path.replace(path)


def video_content_id(video: Path) -> dict:
    stat = video.stat()
    digest = hashlib.sha256()
    with video.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return {"size": stat.st_size, "sha256": digest.hexdigest()}


def transcript_cache_root() -> Path:
    override = os.getenv("VIDEO_TO_SRT_CACHE")
    if override:
        return Path(override)
    xdg = os.getenv("XDG_CACHE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".cache"
    return base / "video-to-srt"


def _cache_component(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("._")
    return cleaned or "default"


def transcript_cache_path(content: dict, model_name: str, device: str) -> Path:
    return (transcript_cache_root() / content["sha256"] /
            f"{_cache_component(model_name)}__{_cache_component(device)}.json")


def _transcript_identity(content: dict, model_name: str, device: str) -> dict:
    return {"sha256": content["sha256"], "size": content["size"],
            "whisper_model": model_name, "device": device}


def _empty_transcript(content: dict, model_name: str, device: str,
                      translation_identity: dict | None) -> dict:
    return {"version": CACHE_VERSION,
            "identity": _transcript_identity(content, model_name, device),
            "translation_identity": translation_identity or {},
            "cues": [], "next_chunk": 0, "transcription_complete": False}


def _apply_translation_identity(data: dict, path: Path,
                                translation_identity: dict | None) -> dict:
    new_translation_identity = translation_identity or {}
    if data.get("translation_identity") != new_translation_identity:
        for cue in data["cues"]:
            cue["chinese"] = ""
        data["translation_identity"] = new_translation_identity
        atomic_write_json(path, data)
    return data


def _import_legacy_checkpoint(video: Path, identity: dict) -> dict | None:
    path = legacy_checkpoint_path(video)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"旧检查点无法读取：{path}（{exc}）；请先备份或删除后重试") from exc
    old_identity = data.get("identity") if isinstance(data, dict) else None
    fingerprint = old_identity.get("fingerprint") if isinstance(old_identity, dict) else None
    if (not isinstance(fingerprint, dict) or fingerprint.get("sha256") != identity["sha256"]
            or old_identity.get("whisper_model") != identity["whisper_model"]
            or old_identity.get("device") != identity["device"]):
        return None
    if not isinstance(data.get("cues"), list) or not isinstance(data.get("next_chunk"), int):
        raise ValueError(f"旧检查点格式无效：{path}；请使用 --restart-transcription 重建")
    return {"version": CACHE_VERSION, "identity": identity,
            "translation_identity": data.get("translation_identity") or {},
            "cues": data["cues"], "next_chunk": data["next_chunk"],
            "transcription_complete": bool(data.get("transcription_complete"))}


def load_checkpoint(video: Path, model_name: str, device: str,
                    translation_identity: dict | None = None,
                    content: dict | None = None) -> dict:
    content = content or video_content_id(video)
    path = transcript_cache_path(content, model_name, device)
    identity = _transcript_identity(content, model_name, device)
    if not path.exists():
        imported = _import_legacy_checkpoint(video, identity)
        if imported is None:
            return _empty_transcript(content, model_name, device, translation_identity)
        atomic_write_json(path, imported)
        legacy_checkpoint_path(video).unlink(missing_ok=True)
        return _apply_translation_identity(imported, path, translation_identity)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"转写记录无法读取：{path}（{exc}）；请先备份或删除后重试") from exc
    if data.get("version") != CACHE_VERSION or data.get("identity") != identity:
        raise ValueError(f"转写记录与当前文件内容或识别参数不匹配：{path}；请使用 --restart-transcription 重建")
    if not isinstance(data.get("cues"), list) or not isinstance(data.get("next_chunk"), int):
        raise ValueError(f"转写记录格式无效：{path}；请使用 --restart-transcription 重建")
    return _apply_translation_identity(data, path, translation_identity)


def output_path(video: Path, language: str = "both") -> Path:
    suffix = {"zh": ".zh", "en": ".en", "both": ".bilingual"}.get(language)
    if suffix is None:
        raise ValueError(f"不支持的字幕语言模式：{language}")
    return video.with_name(video.stem + suffix + ".srt")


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
        subprocess.run(command, input=prompt, text=True, capture_output=True,
                       check=True, timeout=600)
        return parse_translation(result_file.read_text(encoding="utf-8"), len(lines))
    if agent == "cursor":
        command = ["agent", "-p", "--mode=ask", "--output-format", "json",
                   "--workspace", str(directory), prompt]
        result = subprocess.run(command, text=True, capture_output=True,
                                check=True, timeout=600)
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
        print(f"翻译批次输出不完整，拆分重试 {len(lines)} 条 → {midpoint}+{len(lines) - midpoint} 条",
              file=sys.stderr)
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
        batch = cues[start:start + batch_size]
        if all(cue.chinese for cue in batch):
            print(f"已恢复翻译 {min(start + len(batch), total)}/{total} 条", file=sys.stderr)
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
        print(f"已翻译 {start + len(batch)}/{total} 条", file=sys.stderr)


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
        if core_start >= duration:
            break
        if chunk_index < next_chunk:
            continue
        clip_start = max(0, core_start - context_seconds)
        clip_end = min(duration, core_start + window_seconds + context_seconds)
        clip = audio[round(clip_start * sample_rate):round(clip_end * sample_rate)]
        segments, _ = model.transcribe(clip, language="en", vad_filter=True,
                                       beam_size=5, word_timestamps=True,
                                       condition_on_previous_text=False)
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
                rescue_segments, _ = model.transcribe(
                    rescue_audio, language="en", vad_filter=False, beam_size=5,
                    word_timestamps=True, condition_on_previous_text=False)
                for segment in rescue_segments:
                    for cue in segment_to_cues(segment, rescue_start):
                        midpoint = (cue.start + cue.end) / 2
                        if gap_start <= midpoint < gap_end and cue.english:
                            cues.append(cue)
        print(f"已转写 {min(core_start + window_seconds, round(duration))}/{round(duration)} 秒",
              file=sys.stderr)
        if checkpoint is not None and checkpoint_file is not None:
            checkpoint["cues"] = [cue_to_dict(cue) for cue in cues]
            checkpoint["next_chunk"] = chunk_index + 1
            atomic_write_json(checkpoint_file, checkpoint)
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
        print(f"该文件内容已有转写记录，跳过识别，使用 {len(checkpoint.get('cues', []))} 条字幕。",
              file=sys.stderr)
        return [cue_from_dict(item) for item in checkpoint.get("cues", [])]
    import numpy as np
    from faster_whisper import WhisperModel

    with tempfile.TemporaryDirectory() as directory:
        audio = Path(directory) / "audio.f32le"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i",
                        str(video), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le",
                        str(audio)], check=True)
        model = WhisperModel(model_name, device=device, compute_type="auto")
        return transcribe_chunks(model, np.fromfile(audio, dtype=np.float32),
                                 checkpoint=checkpoint, checkpoint_file=checkpoint_file)


class CliHelpFormatter(argparse.RawDescriptionHelpFormatter):
    """Use the same visible help headings as the project's gmp CLI."""

    def add_usage(self, usage, actions, groups, prefix="Usage: "):
        super().add_usage(usage, actions, groups, prefix)

    def start_section(self, heading):
        super().start_section({"positional arguments": "Arguments",
                               "options": "Options"}.get(heading, heading))


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "generate":
        argv.pop(0)
    elif argv and argv[0] == "describe":
        argv[:1] = ["--describe"]
    json_errors = "--json-errors" in argv or "-e" in argv
    parser = argparse.ArgumentParser(
        prog="video-to-srt",
        usage="%(prog)s [OPTIONS] [COMMAND] [VIDEO]",
        description="Generate synchronized subtitle files from a local English-language video. / 从本地英语视频生成同步字幕。",
        epilog=("Commands:\n"
                "  generate VIDEO  Generate SRT files / 生成字幕文件\n"
                "  describe        Print JSON CLI contract / 输出 JSON 命令契约\n\n"
                "The VIDEO argument also works without 'generate'. / 视频路径可直接传入。\n"
                "Command aliases / 命令别名: video-to-srt | vts\n"
                "Defaults / 默认: language=both, translator=codex, whisper-model=medium.\n"
                "Exit codes / 退出码: 0 success / 成功; 1 processing error / 处理失败; "
                "2 argument or config error / 参数或配置错误。\n"
                "Agent output / Agent 输出: use -j -e for JSON results and errors / "
                "用 -j -e 获取 JSON 结果和错误。"),
        formatter_class=CliHelpFormatter,
        add_help=False)
    parser.add_argument("-h", "--help", action="help",
                        help="Show this help message and exit / 显示帮助并退出")
    parser.add_argument("video", type=Path, nargs="?",
                        help="Local English video file / 本地英语视频文件")
    parser.add_argument("-o", "--output", type=Path,
                        help="Output SRT path for one language / 单种语言的 SRT 输出路径")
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
            "description": "Generate synchronized subtitles from a local English-language video.",
            "arguments": {
                "video": {"type": "path", "required": True},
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
                "output": {"flag": "--output", "short_flag": "-o", "type": "path", "default": "derived from video stem and language"},
                "force": {"flag": "--force", "short_flag": "-f", "type": "boolean", "default": False},
                "restart_transcription": {"flag": "--restart-transcription", "short_flag": "-r", "type": "boolean", "default": False},
                "json_output": {"flag": "--json-output", "short_flag": "-j", "type": "boolean", "default": False},
                "json_errors": {"flag": "--json-errors", "short_flag": "-e", "type": "boolean", "default": False},
            },
            "language_modes": {
                "zh": {"meaning": "Chinese translation", "output_suffix": ".zh.srt"},
                "en": {"meaning": "recognized English", "output_suffix": ".en.srt"},
                "both": {"meaning": "Chinese then English", "output_suffix": ".bilingual.srt"},
                "all_languages": ["zh", "en", "both"],
            },
            "progress": "stderr",
            "success_stdout": {"default": "output path per line", "json": "JSON object with status, video, outputs, cue_count, languages"},
            "error_json_stderr": {"flag": "--json-errors", "shape": {"status": "error", "error": "message"}},
            "progress_stderr": "human-readable progress lines",
            "transcript_cache": {
                "path_pattern": "$VIDEO_TO_SRT_CACHE or ~/.cache/video-to-srt/<sha256>/<model>__<device>.json",
                "key": "sha256 of file bytes, whisper model, and device",
                "saved_after": ["each transcription window", "each translation batch"],
                "reuse": "same file contents skip transcription and use the saved cues",
                "kept_after_success": True,
            },
            "exit_codes": {"0": "success", "1": "processing error", "2": "argument or configuration error"},
        }, ensure_ascii=False))
        return 0
    if args.video is None:
        _argument_error(parser, "必须提供视频文件路径", json_errors)
    languages = ["zh", "en", "both"] if args.all_languages else [args.language]
    destinations = ([args.output] if args.output else
                    [output_path(args.video, language) for language in languages])
    if not args.video.is_file():
        _argument_error(parser, f"视频不存在：{args.video}", json_errors)
    existing = [path for path in destinations if path.exists()]
    if existing and not args.force:
        _argument_error(parser, f"输出已存在：{', '.join(map(str, existing))}；如需覆盖，使用 --force", json_errors)
    if args.translator == "api" and (not os.getenv("SUBTITLE_API_KEY") or not args.api_model):
        _argument_error(parser, "需要设置 SUBTITLE_API_KEY 和 SUBTITLE_API_MODEL（或传入 --api-model）", json_errors)
    if args.translator != "api" and not shutil.which("codex" if args.translator == "codex" else "agent"):
        _argument_error(parser, f"找不到 {args.translator} 命令，请先安装并登录", json_errors)
    if args.batch_size < 1:
        _argument_error(parser, "--batch-size 必须大于 0", json_errors)
    if args.all_languages and args.output:
        _argument_error(parser, "--output 不能与 --all-languages 一起使用；三个文件会按语言自动命名", json_errors)
    try:
        content = video_content_id(args.video)
        saved_checkpoint = transcript_cache_path(content, args.whisper_model, args.device)
        if args.restart_transcription:
            saved_checkpoint.unlink(missing_ok=True)
            legacy_checkpoint_path(args.video).unlink(missing_ok=True)
        translation_identity = {
            "translator": args.translator,
            "model": (args.codex_model if args.translator == "codex" else
                      args.api_model if args.translator == "api" else None),
            "api_url": args.api_url if args.translator == "api" else None,
        }
        checkpoint = load_checkpoint(args.video, args.whisper_model, args.device,
                                     translation_identity, content=content)
        if (not checkpoint.get("transcription_complete") and checkpoint["next_chunk"]):
            print(f"该文件内容已有转写记录，将从约 {checkpoint['next_chunk'] * 60} 秒处继续。",
                  file=sys.stderr)
        cues = transcribe(args.video, args.whisper_model, args.device,
                          checkpoint=checkpoint, checkpoint_file=saved_checkpoint)
        if not cues:
            raise ValueError("未识别到英语语音")
        if any(language in {"zh", "both"} for language in languages):
            translate_cues(cues, args.translator, args.batch_size, api_url=args.api_url,
                           api_key=os.getenv("SUBTITLE_API_KEY"), api_model=args.api_model,
                           model=args.codex_model if args.translator == "codex" else None,
                           checkpoint_file=saved_checkpoint, checkpoint=checkpoint)
        completed = []
        for language, destination in zip(languages, destinations):
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=destination.parent,
                                             suffix=".srt", delete=False) as temporary:
                temporary.write(format_srt(cues, language))
                temporary_path = Path(temporary.name)
            checked_srt, overlap_count = merge_overlapping_srt(
                temporary_path.read_text(encoding="utf-8"), language)
            if overlap_count:
                temporary_path.write_text(checked_srt, encoding="utf-8")
            print(f"已检查 {language} 字幕时间段，合并 {overlap_count} 处重叠。",
                  file=sys.stderr)
            temporary_path.replace(destination)
            completed.append(destination)
        if args.json_output:
            print(json.dumps({"status": "success", "video": str(args.video),
                              "outputs": [str(path) for path in completed],
                              "cue_count": len(cues), "languages": languages}, ensure_ascii=False))
        else:
            for path in completed:
                print(path)
        return 0
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired,
            ValueError, KeyError, ImportError) as exc:
        if args.json_output or json_errors:
            print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False),
                  file=sys.stderr if json_errors else sys.stdout)
        else:
            print(f"生成失败：{exc}", file=sys.stderr)
        return 1


def _argument_error(parser: argparse.ArgumentParser, message: str, json_errors: bool) -> None:
    if json_errors:
        print(json.dumps({"status": "error", "error": message}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2)
    parser.error(message)


if __name__ == "__main__":
    raise SystemExit(main())
