import argparse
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
                      context_seconds: int = 5, rescue_vad: bool = True) -> list[Cue]:
    sample_rate = 16000
    duration = len(audio) / sample_rate
    cues = []
    for core_start in range(0, int(duration) + 1, window_seconds):
        if core_start >= duration:
            break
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
    return normalize_cues(cues)


def transcribe(video: Path, model_name: str, device: str) -> list[Cue]:
    import numpy as np
    from faster_whisper import WhisperModel

    with tempfile.TemporaryDirectory() as directory:
        audio = Path(directory) / "audio.f32le"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i",
                        str(video), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le",
                        str(audio)], check=True)
        model = WhisperModel(model_name, device=device, compute_type="auto")
        return transcribe_chunks(model, np.fromfile(audio, dtype=np.float32))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从英语视频生成同步的简体中文字幕 SRT")
    parser.add_argument("video", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--whisper-model", default="medium", help="faster-whisper 模型，默认 medium")
    parser.add_argument("--device", default="auto", help="cpu/cuda/auto，默认 auto")
    parser.add_argument("--translator", choices=["codex", "cursor", "api"], default="codex",
                        help="翻译工具，默认 codex；无需 API Key")
    parser.add_argument("--codex-model", help="Codex 翻译模型，例如 gpt-6-luna；默认使用 Codex 配置")
    parser.add_argument("--language", choices=["zh", "en", "both"], default="both",
                        help="输出语言：zh 中文，en 英文，both 中英双语（默认）")
    parser.add_argument("--all-languages", action="store_true",
                        help="一次生成中文、英文和中英双语三个 SRT")
    parser.add_argument("--api-url", default=os.getenv("SUBTITLE_API_URL", "https://api.openai.com/v1/chat/completions"))
    parser.add_argument("--api-model", default=os.getenv("SUBTITLE_API_MODEL"))
    parser.add_argument("--batch-size", type=int, default=20)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    languages = ["zh", "en", "both"] if args.all_languages else [args.language]
    destinations = ([args.output] if args.output else
                    [output_path(args.video, language) for language in languages])
    if not args.video.is_file():
        parser.error(f"视频不存在：{args.video}")
    existing = [path for path in destinations if path.exists()]
    if existing and not args.force:
        parser.error(f"输出已存在：{', '.join(map(str, existing))}；如需覆盖，使用 --force")
    if args.translator == "api" and (not os.getenv("SUBTITLE_API_KEY") or not args.api_model):
        parser.error("需要设置 SUBTITLE_API_KEY 和 SUBTITLE_API_MODEL（或传入 --api-model）")
    if args.translator != "api" and not shutil.which("codex" if args.translator == "codex" else "agent"):
        parser.error(f"找不到 {args.translator} 命令，请先安装并登录")
    if args.batch_size < 1:
        parser.error("--batch-size 必须大于 0")
    try:
        cues = transcribe(args.video, args.whisper_model, args.device)
        if not cues:
            raise ValueError("未识别到英语语音")
        if any(language in {"zh", "both"} for language in languages):
            for start in range(0, len(cues), args.batch_size):
                batch = cues[start:start + args.batch_size]
                if args.translator == "api":
                    translations = translate_batch([cue.english for cue in batch], args.api_url,
                                                   os.environ["SUBTITLE_API_KEY"], args.api_model)
                else:
                    with tempfile.TemporaryDirectory() as directory:
                        translations = translate_with_agent([cue.english for cue in batch],
                                                            args.translator, Path(directory),
                                                            model=args.codex_model if args.translator == "codex" else None)
                for cue, chinese in zip(batch, translations):
                    cue.chinese = chinese
                print(f"已翻译 {start + len(batch)}/{len(cues)} 条", file=sys.stderr)
        completed = []
        for language, destination in zip(languages, destinations):
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=destination.parent,
                                             suffix=".srt", delete=False) as temporary:
                temporary.write(format_srt(cues, language))
                temporary_path = Path(temporary.name)
            temporary_path.replace(destination)
            completed.append(destination)
        for path in completed:
            print(path)
        return 0
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired,
            ValueError, KeyError, ImportError) as exc:
        print(f"生成失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
