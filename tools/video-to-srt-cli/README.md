# video-to-srt

Generate a Chinese, English, or bilingual `.srt` file from a video (English speech by default). The video is not modified.

Requires Python 3.10+, `ffmpeg`, `faster-whisper` (installed with the package), and a signed-in Codex CLI by default. No API key is needed.
The package includes `socksio` for environments that download models through a SOCKS proxy. Reinstall an older local copy with `pipx install --force ./tools/video-to-srt-cli`.

Downloaded faster-whisper models are cached in `~/MyLLM/faster-whisper`.

```bash
pipx install ./tools/video-to-srt-cli
video-to-srt '/path/to/video.mp4'
```

The command also has a short alias, `vts`, for example `vts -a /path/to/video.mp4`. Reinstall the package to make this new executable available.

Run `vts -h` for `Usage:`, `Options:`, and `Commands:` sections. `vts generate video.mp4` is equivalent to `vts video.mp4`; `vts describe` prints the JSON CLI contract.

Pass one video file, or a directory. A directory is scanned recursively. These extensions are included, compared without regard to case: `.mp4` `.mkv` `.mov` `.m4v` `.avi` `.webm` `.ts` `.m2ts` `.wmv` `.flv` `.mpg` `.mpeg`. Other files in the directory are ignored. A single file is not rejected by its extension; ffmpeg decides whether it can be read. An `.mkv` file is not given a separate decoder: the existing `ffmpeg -i` path already accepts it, and directory scans now include `.mkv`.

```bash
video-to-srt '/path/to/videos'
```

Select output language with `--language` (`both` is the default):

```bash
video-to-srt --language zh video.mp4    # <library>/video.medium.src-en.zh.srt
video-to-srt --language en video.mp4    # <library>/video.medium.src-en.en.srt
video-to-srt --language both video.mp4  # <library>/video.medium.src-en.bilingual.srt
```

With the default English source, English-only output skips translation. Other output formats translate any missing lines as needed.

Generate all three files in one transcription and translation run:

```bash
video-to-srt --all-languages video.mp4
```

This writes `<name>.<model>.src-<source-language>.zh.srt`, `<name>.<model>.src-<source-language>.en.srt`, and `<name>.<model>.src-<source-language>.bilingual.srt` under that video's file name, so a player menu can tell the video and model apart.

Use `--source-language multi` for mixed Chinese and English speech; `--language both` selects bilingual output, not speech recognition. Each source mode keeps separate subtitles, saved cues, and checkpoints. The first run in a new mode transcribes again without overwriting another mode’s files. Older files without a source-mode tag are kept but are not reused; the first run after upgrading may reprocess a video.

## Finished subtitles

Finished subtitles go to `~/MyResource/字幕` unless `VIDEO_TO_SRT_LIBRARY` is set. That folder contains only `.srt` files. The first time a file's content is seen, its name becomes the file title and stays there:

```text
~/MyResource/字幕/video.medium.src-en.zh.srt
~/MyResource/字幕/video.medium.src-en.en.srt
~/MyResource/字幕/video.medium.src-en.bilingual.srt
```

If that title is already used by different content, the next one gets `video-2`, then `video-3`. Renaming or copying the video does not create another subtitle.

If this content already has every requested language, transcription and translation are skipped. A missing language is translated from the cached English cues. Changing `--device` does not redo a finished result. `--force` overwrites and transcribes again.

`-o` is only for one file and one language, and writes that extra path. Directory mode rejects `-o`. Different videos are transcribed at the same time, up to 4 by default; change that with `--workers`. Each progress line starts with the video file name, for example `a.mp4 已转写 60/120 秒`. A file that is actually transcribed prints `a.mp4 转写，开始 06:33:00` when it starts. When it finishes, its line reports the clock time and how long that run took, for example `a.mp4 转写完成，结束 06:36:12，用时 00:03:12`. Skipped files do not print a start time. On a terminal the start, finish, and elapsed times are cyan. Piped output and `NO_COLOR` stay plain. Identical contents are still transcribed once. One failure does not stop the remaining files. The exit code is `1` if any file failed, and `0` if every file succeeded or was skipped.

## Transcription progress

Progress files live in `~/.cache/video-to-srt/<sha256>/<whisper-model>/src-<source-language>/`. Set `VIDEO_TO_SRT_CACHE` to move that directory. `checkpoint.json` stores an unfinished run and is deleted after the SRT files are written. `cues.json` keeps the recognized and translated cues so the same bytes can be reused. Both are saved after each 60-second window and each translation batch. The checkpoint identity is the file hash, size, whisper model, source language, and device. A device mismatch on an unfinished checkpoint is still an error. `--restart-transcription` discards an unfinished checkpoint. `--force` starts over even when finished subtitles already exist. One Ctrl+C stops videos that have not started. If a file hash, the current short slice, or a translation command is in progress, that step ends, then the command prints a short notice that the next run can continue. A translation command stopped by that Ctrl+C is not reported as a failure. It does not print a traceback. A second Ctrl+C exits immediately. The exit code is `130`.

```bash
video-to-srt --all-languages --codex-model gpt-6-luna /path/to/video.mp4
```

A corrupt checkpoint, or one that does not match the content, model, and device, is kept and reported. Use `--restart-transcription` to discard it and start over. `--force` redoes finished subtitles and is not a repair for a corrupt checkpoint.

Use `--translator cursor` with a signed-in Cursor CLI. The optional `--translator api` mode requires `SUBTITLE_API_KEY` and `SUBTITLE_API_MODEL`, and accepts `SUBTITLE_API_URL` for compatible endpoints. The default bilingual file is `<name>.<model>.src-<source-language>.bilingual.srt` in the library. Use `-o` for one video and `--force` to overwrite a finished result. See [中文说明](README.zh.md).

## Agent / Skill integration

Run `video-to-srt -h` for bilingual English and Chinese descriptions of every argument. Common short options include `-l` for language, `-a` for all languages, `-m` for the Codex model, `-o` for output, `-f` to overwrite, `-r` to restart, `-j` for JSON results, `-e` for JSON errors, and `-s` for the JSON CLI contract. The help output lists the remaining aliases.

Use `--describe` to print the machine-readable JSON contract, including arguments, defaults, language filenames, the library layout, output channels, and exit codes:

```bash
video-to-srt --describe
# Equivalent: video-to-srt -s
```

Add `--json-output` for one JSON result object on stdout; transcription and translation progress remain on stderr:

```bash
video-to-srt --language both --json-output /path/to/video.mp4
# Equivalent: video-to-srt -l both -j -e /path/to/video.mp4
```

A single file succeeds as `{"status":"success","video":"...","outputs":["..."],"cue_count":42,"languages":["both"]}`, or `{"status":"skipped",...}` when the library already has those subtitles. A directory succeeds as `{"status":"success","results":[...]}`, and each result is `success`, `skipped`, or `error`. If any file failed, the top-level status is `error` and the exit code is `1`. With `--json-errors`, argument errors are written to stderr as `{"status":"error","error":"..."}`. Exit codes are `0` for success or skip, `1` for processing errors, and `2` for argument or configuration errors. Agents should check both the exit code and JSON `status`.

`--all-languages` creates all three language files and cannot be combined with `--output`. Use `-o` to select a single output path for one file in single-language mode. Directory mode cannot be combined with `--output`. Without `--force`, a finished library entry is skipped instead of overwritten.

After writing each SRT file, the CLI checks for overlapping time ranges and merges them into one display block. Bilingual blocks keep Chinese and English on separate lines. Long chains are split at the next cue start to keep the subtitle readable without overlap; the number of merged overlaps is reported on stderr.
