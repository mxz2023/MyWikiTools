"""Command line. Parsing and the run loop stay here; each step lives in its own module."""
import argparse
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .capabilities import (
    monolingual_codes, resolve_outputs, speech_codes, subtitle_codes,
    subtitle_contract, translation_targets,
)
from .config import CACHE_ENV, LIBRARY_ENV, VIDEO_EXTENSIONS, iter_videos, library_root
from .cues import (
    Cue, OutputExistsError, normalize_cues, segment_to_cues, subtitle_end,
)
from .interrupt import (
    StopRequested, _STOP, _begin_interrupt_guard, _end_interrupt_guard,
    _finish_immediately, _handle_sigint, _process_was_interrupted,
)
from .library import library_srt_path, output_names_path
from .pipeline import _video_groups, _worker_count, process_one
from .progress import colorize, format_duration, progress
from .srt import format_srt, merge_overlapping_srt
from .store import cache_item_dir, checkpoint_path, load_checkpoint, video_fingerprint
from .transcribe import transcribe, transcribe_chunks
from .translate import parse_translation, translate_with_agent, translate_with_retry

__all__ = [
    "Cue", "VIDEO_EXTENSIONS", "cache_item_dir", "checkpoint_path", "colorize",
    "format_duration", "format_srt", "iter_videos", "library_root", "library_srt_path",
    "load_checkpoint", "main", "merge_overlapping_srt", "normalize_cues",
    "output_names_path", "parse_translation", "segment_to_cues", "subtitle_end",
    "transcribe", "transcribe_chunks", "translate_with_agent", "video_fingerprint",
]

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
        usage="%(prog)s [OPTIONS] [COMMAND] [PATH]",
        description="Generate synchronized subtitle files from a local English-language video or directory. / 从本地英语视频或目录生成同步字幕。",
        epilog=("Commands:\n"
                "  generate PATH   Generate SRT files for a video or directory / 为视频或目录生成字幕\n"
                "  describe        Print JSON CLI contract / 输出 JSON 命令契约\n\n"
                "The PATH argument also works without 'generate'. A file is transcribed as-is; "
                "a directory is scanned recursively. / 路径可直接传入。文件直接转写；目录会递归扫描。\n"
                "Default SRT files are written to ~/MyResource/字幕/<title>.<model>.src-<source-language>.<language>.srt. "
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
    parser.add_argument("-L", "--source-language", choices=speech_codes(), default="en",
                        help="Spoken language. multi hears only Chinese and English; any other language must be named alone, such as ja or fr (default: en) / 片源对白。multi 只在中文和英文里判断；其他语言必须单独指定，如 ja、fr（默认：en）")
    parser.add_argument("-l", "--language", choices=subtitle_codes(), default="both",
                        help="zh Simplified Chinese, zht Traditional Chinese, en English, both primary Simplified Chinese and secondary English (default) / zh 简体、zht 繁体、en 英文；both 为主简体、辅英文（默认）")
    parser.add_argument("-lp", "--primary", choices=monolingual_codes(),
                        help="Primary line of a bilingual subtitle; requires -ls / 双语主字幕，必须同时指定辅字幕")
    parser.add_argument("-ls", "--secondary", choices=monolingual_codes(),
                        help="Secondary line of a bilingual subtitle; requires -lp / 双语辅字幕，必须同时指定主字幕")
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
                "layout": "字幕/<title>.<whisper-model>.src-<source-language>.{zh,en,bilingual}.srt",
                "duplicate_names": "If <title> is taken by different content, use <title>-2, <title>-3, and so on.",
                "same_content": "The title is fixed the first time this content is seen. Renaming or copying the video reuses that folder and does not write another SRT.",
                "contents": "finished SRT files only",
                "skip": "Skip transcription and translation when this content already has every requested SRT for the whisper model and source language.",
                "missing_language": "Reuse cached cues for the same source language and translate; do not run whisper again.",
                "custom_output": "Single-file -o also writes that path. Directory mode rejects -o.",
                "legacy_srt": "Untagged SRT files are preserved, not reused.",
            },
            "cache": {
                "root": "~/.cache/video-to-srt",
                "env": CACHE_ENV,
                "layout": "<sha256>/output-names.json and <sha256>/<whisper-model>/src-<source-language>/{checkpoint.json,cues.json}",
                "contents": "in-progress checkpoint and saved cues; not finished SRT files",
            },
            "arguments": {
                "video": {"type": "path", "required": True,
                          "accepts": ["file", "directory"]},
                "help": {"flag": "--help", "short_flag": "-h"},
                "describe": {"flag": "--describe", "short_flag": "-s", "type": "boolean", "default": False},
                "language": {"flag": "--language", "short_flag": "-l", "choices": subtitle_codes(), "default": "both"},
                "primary": {"flag": "--primary", "short_flag": "-lp", "choices": monolingual_codes(), "default": None},
                "secondary": {"flag": "--secondary", "short_flag": "-ls", "choices": monolingual_codes(), "default": None},
                "source_language": {"flag": "--source-language", "short_flag": "-L", "choices": speech_codes(), "default": "en"},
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
                           "default": "~/MyResource/字幕/<title>.<whisper-model>.src-<source-language>.<language>.srt",
                           "directory": "rejected"},
                "force": {"flag": "--force", "short_flag": "-f", "type": "boolean", "default": False},
                "restart_transcription": {"flag": "--restart-transcription", "short_flag": "-r", "type": "boolean", "default": False},
                "json_output": {"flag": "--json-output", "short_flag": "-j", "type": "boolean", "default": False},
                "json_errors": {"flag": "--json-errors", "short_flag": "-e", "type": "boolean", "default": False},
            },
            "language_modes": subtitle_contract(),
            "progress": "stderr",
            "success_stdout": {
                "default": "output path per line for files that were written",
                "json_file": "JSON object with status success|skipped|error, video, outputs, cue_count and elapsed_seconds on success",
                "json_directory": "JSON object with status and results; each result is success, skipped, or error",
            },
            "error_json_stderr": {"flag": "--json-errors", "shape": {"status": "error", "error": "message"}},
            "progress_stderr": "human-readable progress lines prefixed with the video file name; a finished file reports elapsed time; skips include the previously seen path and historical SRT paths",
            "checkpoint": {
                "path_pattern": "~/.cache/video-to-srt/<sha256>/<whisper-model>/src-<source-language>/checkpoint.json",
                "identity": ["sha256", "size", "whisper_model", "source_language", "device"],
                "saved_after": ["each transcription window", "each translation batch"],
                "resume": "automatic when file hash, whisper model, source language, and device match; the absolute path is not required",
                "completed_outputs": "skipped when this file name already has the requested SRTs for the whisper model and source language, even if device differs",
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
    try:
        languages = resolve_outputs(args.language, args.primary, args.secondary, args.all_languages)
    except ValueError as exc:
        _argument_error(parser, str(exc), json_errors)
    if args.all_languages and args.output:
        _argument_error(parser, "--output 不能与 --all-languages 一起使用；三个文件会按语言自动命名", json_errors)
    if args.batch_size < 1:
        _argument_error(parser, "--batch-size 必须大于 0", json_errors)
    if args.workers is not None and args.workers < 1:
        _argument_error(parser, "--workers 必须大于 0", json_errors)
    needs_translation = bool(translation_targets(args.source_language, languages))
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
