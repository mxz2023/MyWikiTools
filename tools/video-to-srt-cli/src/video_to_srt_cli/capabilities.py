"""Spoken languages and subtitle files the pipeline can use.

The seven-step run does not mention a particular language. To hear a new
language, register a speech capability. To write a new SRT, register a
subtitle capability. To fill a line that was not heard, register a translation
from the spoken language to that line. Existing checkpoints stay valid: the
default path is still English speech, with zh, en, and bilingual files.
"""
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .cues import cue_to_dict
from .store import atomic_write_json
from .translate import translate_cues, translate_with_retry


@dataclass(frozen=True)
class SpeechLanguage:
    """One language Whisper is asked to hear."""

    code: str
    label: str
    empty_message: str


@dataclass(frozen=True)
class SubtitleLine:
    """One line inside an SRT cue. language is the code stored on the cue."""

    language: str
    chinese_join: bool
    max_chars: int
    script: str = ""


@dataclass(frozen=True)
class SubtitleFormat:
    """One SRT file shape, such as Chinese only or Chinese then English."""

    code: str
    filename: str
    meaning: str
    lines: tuple[SubtitleLine, ...]


SPEECH: dict[str, SpeechLanguage] = {}
SUBTITLES: dict[str, SubtitleFormat] = {}
TRANSLATIONS: dict[tuple[str, str], object] = {}


def register_speech(language: SpeechLanguage) -> None:
    """Add a spoken language. Do this before the command parses arguments."""
    SPEECH[language.code] = language


def register_subtitle(fmt: SubtitleFormat) -> None:
    """Add an output SRT. A file shows one language, or a primary and a secondary."""
    if not 1 <= len(fmt.lines) <= 2:
        raise ValueError("字幕只能显示一种语言，或一种主字幕加一种辅字幕")
    SUBTITLES[fmt.code] = fmt


def register_translation(source: str, target: str, runner) -> None:
    """Add a way to fill target lines from heard source lines."""
    TRANSLATIONS[(source, target)] = runner


def speech_codes() -> list[str]:
    return list(SPEECH)


def subtitle_codes() -> list[str]:
    return list(SUBTITLES)


def bundled_subtitle_codes() -> list[str]:
    """Files written by --all-languages. Traditional Chinese is chosen on its own."""
    return [code for code in ("zh", "en", "both") if code in SUBTITLES]


def speech_language(code: str) -> SpeechLanguage:
    try:
        return SPEECH[code]
    except KeyError as exc:
        raise ValueError(f"还不能听写这种语言：{code}") from exc


def subtitle_format(code: str) -> SubtitleFormat:
    try:
        return SUBTITLES[code]
    except KeyError as exc:
        raise ValueError(f"不支持的字幕语言模式：{code}") from exc


def subtitle_filenames() -> dict[str, str]:
    return {code: fmt.filename for code, fmt in SUBTITLES.items()}


def subtitle_contract() -> dict:
    """Describe registered SRT files for the machine-readable command contract."""
    modes = {
        code: {
            "meaning": fmt.meaning,
            "filename": f"<stem>.<whisper-model>.src-<source-language>.{fmt.filename}",
        }
        for code, fmt in SUBTITLES.items()
    }
    modes["all_languages"] = bundled_subtitle_codes()
    return modes


def monolingual_codes() -> list[str]:
    return [code for code, fmt in SUBTITLES.items() if len(fmt.lines) == 1]


def resolve_outputs(language: str, primary: str | None, secondary: str | None,
                    all_languages: bool) -> list[str]:
    """One single-language file, or one primary line plus one secondary line."""
    if all_languages:
        if primary or secondary:
            raise ValueError("全部字幕不能和主辅字幕一起选择")
        return bundled_subtitle_codes()
    if primary or secondary:
        if not primary or not secondary:
            raise ValueError("双语字幕必须同时选择主字幕和辅字幕")
        if primary == secondary:
            raise ValueError("主字幕和辅字幕不能是同一种语言")
        if language not in {"both"}:
            raise ValueError("单语字幕和双语字幕不能一起选")
        for code in (primary, secondary):
            fmt = subtitle_format(code)
            if len(fmt.lines) != 1:
                raise ValueError(f"{code} 不是单语字幕")
        return [_ensure_bilingual(primary, secondary)]
    fmt = subtitle_format(language)
    if len(fmt.lines) > 2:
        raise ValueError("字幕只能显示一种语言，或一种主字幕加一种辅字幕")
    return [language]


def _ensure_bilingual(primary: str, secondary: str) -> str:
    if primary == "zh" and secondary == "en":
        return "both"
    code = f"{primary}+{secondary}"
    if code not in SUBTITLES:
        register_subtitle(SubtitleFormat(
            code, f"{primary}-{secondary}.srt", f"{primary} then {secondary}",
            (subtitle_format(primary).lines[0], subtitle_format(secondary).lines[0]),
        ))
    return code


def output_line_languages(formats: list[str]) -> list[str]:
    needed: list[str] = []
    for code in formats:
        for line in subtitle_format(code).lines:
            if line.language not in needed:
                needed.append(line.language)
    return needed


def translation_targets(speech: str, formats: list[str]) -> list[str]:
    """Languages that must be translated because they were not heard as the whole file."""
    if speech == "multi":
        return output_line_languages(formats)
    needed: list[str] = []
    for language in output_line_languages(formats):
        if language != speech and language not in needed:
            needed.append(language)
    return needed


def _save_translation_checkpoint(cues, checkpoint_file, checkpoint) -> None:
    if checkpoint_file is None or checkpoint is None:
        return
    checkpoint["cues"] = [cue_to_dict(cue) for cue in cues]
    atomic_write_json(checkpoint_file, checkpoint)


_LANGUAGE_NAMES = {
    "en": "英语",
    "zh": "简体中文",
    "fr": "法语",
    "de": "德语",
    "ja": "日语",
    "ko": "韩语",
    "es": "西班牙语",
    "th": "泰语",
    "haw": "夏威夷语",
    "yue": "粤语",
    "pt": "葡萄牙语",
    "it": "意大利语",
    "ru": "俄语",
    "vi": "越南语",
}


def _translate_group(group, source: str, target: str, args, cues,
                     checkpoint_file, checkpoint) -> None:
    labels = _LANGUAGE_NAMES
    with tempfile.TemporaryDirectory() as directory:
        translated = translate_with_retry(
            [cue.line(source) for cue in group], args.translator, Path(directory),
            model=args.codex_model if args.translator == "codex" else None,
            api_url=args.api_url, api_key=os.getenv("SUBTITLE_API_KEY"),
            api_model=args.api_model, source_label=labels.get(source, source),
            target_label=labels.get(target, target))
    for cue, text in zip(group, translated):
        cue.set_line(target, text)
    _save_translation_checkpoint(cues, checkpoint_file, checkpoint)


def run_translations(speech: str, targets: list[str], cues, args,
                     checkpoint_file, checkpoint) -> None:
    """Fill every requested line. A line already heard in that language stays."""
    for target in targets:
        if (speech == "en" and target == "zh"
                and all(cue.source_language == "en" for cue in cues)):
            _translate_english_to_chinese(cues, args, checkpoint_file, checkpoint)
            continue
        grouped: dict[str, list] = {}
        for cue in cues:
            if cue.line(target).strip() or cue.source_language == target:
                continue
            grouped.setdefault(cue.source_language, []).append(cue)
        for source, group in grouped.items():
            group = [cue for cue in group if cue.line(source).strip()]
            if not group:
                continue
            if source == "en" and target == "zh":
                _translate_english_to_chinese(group, args, None, None)
            else:
                runner = TRANSLATIONS.get((source, target))
                if runner is None and target not in {"zh", "en"}:
                    raise ValueError(f"还没有从 {source} 译成 {target} 的能力")
                if runner is None:
                    _translate_group(group, source, target, args, cues, None, None)
                else:
                    runner(group, args, None, None)
            _save_translation_checkpoint(cues, checkpoint_file, checkpoint)


def _translate_english_to_chinese(cues, args, checkpoint_file, checkpoint) -> None:
    translate_cues(cues, args.translator, args.batch_size, api_url=args.api_url,
                   api_key=os.getenv("SUBTITLE_API_KEY"),
                   api_model=args.api_model,
                   model=args.codex_model if args.translator == "codex" else None,
                   checkpoint_file=checkpoint_file, checkpoint=checkpoint)


def _translate_chinese_to_english(cues, args, checkpoint_file, checkpoint) -> None:
    _translate_group(cues, "zh", "en", args, cues, checkpoint_file, checkpoint)


_WHISPER_LANGUAGE_CODES = (
    "af am ar as az ba be bg bn bo br bs ca cs cy da de el en es et eu fa fi fo fr "
    "gl gu ha haw he hi hr ht hu hy id is it ja jw ka kk km kn ko la lb ln lo lt lv "
    "mg mi mk ml mn mr ms mt my ne nl nn no oc pa pl ps pt ro ru sa sd si sk sl sn "
    "so sq sr su sv sw ta te tg th tk tl tr tt uk ur uz vi yi yo zh yue"
).split()


def _register_single_languages() -> None:
    """Every other Whisper language is a whole-file choice, not part of mixed hearing."""
    for code in _WHISPER_LANGUAGE_CODES:
        if code in SPEECH:
            continue
        label = _LANGUAGE_NAMES.get(code, code)
        register_speech(SpeechLanguage(code, label, f"未识别到{label}语音"))


def register_builtin_languages() -> None:
    """English, Chinese, mixed Chinese/English, and Whisper's other single languages."""
    if "en" in SPEECH:
        return
    register_speech(SpeechLanguage("en", "英语", "未识别到英语语音"))
    register_speech(SpeechLanguage("zh", "汉语", "未识别到中文语音"))
    register_speech(SpeechLanguage("multi", "多语言", "未识别到语音"))
    _register_single_languages()
    register_subtitle(SubtitleFormat(
        "zh", "zh.srt", "Simplified Chinese",
        (SubtitleLine("zh", True, 55, "hans"),),
    ))
    register_subtitle(SubtitleFormat(
        "zht", "zht.srt", "Traditional Chinese",
        (SubtitleLine("zh", True, 55, "hant"),),
    ))
    register_subtitle(SubtitleFormat(
        "en", "en.srt", "recognized English",
        (SubtitleLine("en", False, 90),),
    ))
    register_subtitle(SubtitleFormat(
        "both", "bilingual.srt", "Simplified Chinese then English",
        (SubtitleLine("zh", True, 55, "hans"), SubtitleLine("en", False, 90)),
    ))
    register_translation("en", "zh", _translate_english_to_chinese)
    register_translation("zh", "en", _translate_chinese_to_english)


register_builtin_languages()
