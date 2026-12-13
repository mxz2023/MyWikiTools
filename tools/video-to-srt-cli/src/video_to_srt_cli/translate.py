"""Translate heard lines. Today this is English to Simplified Chinese.

A later language pair keeps this node and changes the prompt and the field
that stores the translation. The stop check between batches stays.
"""
import json
import re
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from .cues import Cue, cue_to_dict
from .interrupt import finish_subprocess, raise_if_stopped
from .progress import progress
from .store import atomic_write_json

def parse_translation(content: str, expected: int) -> list[str]:
    content = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", content.strip(), flags=re.I)
    value = json.loads(content)
    translations = value.get("translations")
    if not isinstance(translations, list) or len(translations) != expected:
        raise ValueError("翻译条目数量与英文字幕数量不一致")
    if any(not isinstance(text, str) or not text.strip() for text in translations):
        raise ValueError("翻译存在空白或非文本条目")
    return [text.strip().replace("\n", " ") for text in translations]


def translation_prompt(lines: list[str], source: str = "英语", target: str = "简体中文") -> str:
    return (
        f"把以下{source}视频字幕逐条翻译成{target}。保持顺序和条目数；简洁自然，适合屏幕阅读；"
        "保留人名和数字的准确性。不要运行工具或读取文件。只返回 JSON 对象，格式为 "
        '{"translations":["第一条","第二条"]}。\n'
        + json.dumps(lines, ensure_ascii=False)
    )


def translate_with_agent(lines: list[str], agent: str, directory: Path,
                         model: str | None = None, source_label: str = "英语",
                         target_label: str = "简体中文") -> list[str]:
    prompt = translation_prompt(lines, source_label, target_label)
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
        command = ["agent", "-p", "--trust", "--mode=ask", "--output-format", "json",
                   "--workspace", str(directory), prompt]
        result = finish_subprocess(subprocess.run(
            command, text=True, capture_output=True, check=False, timeout=600))
        return parse_translation(json.loads(result.stdout)["result"], len(lines))
    raise ValueError(f"不支持的翻译工具：{agent}")


def translate_batch(lines: list[str], api_url: str, api_key: str, model: str,
                    source_label: str = "英语", target_label: str = "简体中文") -> list[str]:
    prompt = translation_prompt(lines, source_label, target_label)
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
                         batch_label: str = "", source_label: str = "英语",
                         target_label: str = "简体中文") -> list[str]:
    """Translate one batch, splitting malformed responses to isolate bad outputs."""
    try:
        extras = {}
        if source_label != "英语" or target_label != "简体中文":
            extras = {"source_label": source_label, "target_label": target_label}
        if translator == "api":
            if not all((api_url, api_key, api_model)):
                raise ValueError("API 翻译缺少 URL、Key 或模型配置")
            return translate_batch(lines, api_url, api_key, api_model, **extras)
        return translate_with_agent(lines, translator, directory, model=model, **extras)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        if len(lines) == 1:
            label = f"（批次 {batch_label}）" if batch_label else ""
            origin = "英文原文" if source_label == "英语" else "原文"
            raise ValueError(f"单条字幕翻译失败{label}：{exc}；{origin}：{lines[0]}") from exc
        midpoint = len(lines) // 2
        progress(f"翻译批次输出不完整，拆分重试 {len(lines)} 条 → {midpoint}+{len(lines) - midpoint} 条")
        shared = dict(model=model, api_url=api_url, api_key=api_key, api_model=api_model,
                      source_label=source_label, target_label=target_label)
        left = translate_with_retry(lines[:midpoint], translator, directory,
                                    batch_label=f"{batch_label}.1" if batch_label else "1", **shared)
        right = translate_with_retry(lines[midpoint:], translator, directory,
                                     batch_label=f"{batch_label}.2" if batch_label else "2", **shared)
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
