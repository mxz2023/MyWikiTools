# video-to-srt

Generate a Chinese, English, or bilingual `.srt` file from an English video. The video is not modified.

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
video-to-srt --language zh video.mp4    # <library>/zh.srt
video-to-srt --language en video.mp4    # <library>/en.srt
video-to-srt --language both video.mp4  # <library>/bilingual.srt
```

English-only mode skips translation. Chinese and bilingual modes translate recognized English cues.

Generate all three files in one transcription and translation run:

```bash
video-to-srt --all-languages video.mp4
```

This writes `zh.srt`, `en.srt`, and `bilingual.srt` under the library directory for that file and model.

## Subtitle library

Finished subtitles are not written next to the video. The default directory is `~/MyResource/video-to-srt`. Set `VIDEO_TO_SRT_LIBRARY` to use another directory (tests use this so they do not write to your home folder).

Each file is identified by the SHA-256 of its full contents:

```text
~/MyResource/video-to-srt/items/<sha256>/<whisper-model>/zh.srt
~/MyResource/video-to-srt/items/<sha256>/<whisper-model>/en.srt
~/MyResource/video-to-srt/items/<sha256>/<whisper-model>/bilingual.srt
```

`index.json` in the library root maps each hash to its size and, per whisper model, the output paths and source paths that have been seen. Writes are atomic. A different whisper model gets its own subdirectory and does not replace the other model.

When the same hash, the same model, and every requested language file already exist, transcription and translation are skipped. The program prints that on stderr, names a previously seen path when there is one, and prints the existing SRT paths. It does not copy another SRT. The new source path is added to the index. Subtitles that already sit beside a video are not imported; only results recorded in this library are skipped.

If the same content is missing a requested language, whisper is not run again. Stored English cues are translated and only the missing SRT files are written. Changing `--device` does not redo a finished result. `--force` overwrites and transcribes again.

`-o` / `--output` is only for one file and one language. That path is written and recorded in the index, so a later identical file is skipped and pointed at it. Directory mode rejects `-o`, because one path cannot hold every video. In a directory, one failure does not stop the remaining files. The exit code is `1` if any file failed, and `0` if every file succeeded or was skipped. `--json-output` on a directory lists each file as `success`, `skipped`, or `error`.

## Reuse transcription by file content

The in-progress checkpoint is `<library>/items/<sha256>/<whisper-model>/checkpoint.json`, next to the subtitles, not beside the video. It saves after each 60-second transcription window and each completed translation batch. Rerunning resumes automatically. The checkpoint identity is the file hash, size, whisper model, and device, so a renamed or copied file can continue. It does not require the same absolute path. A device mismatch on an unfinished checkpoint is still an error. The checkpoint is removed after the requested SRT files are written. Use `--restart-transcription` to discard an unfinished checkpoint. `--force` starts over even when finished subtitles already exist.

```bash
video-to-srt --all-languages --codex-model gpt-6-luna /path/to/video.mp4
```

Add `--restart-transcription` to discard the saved transcript for this content and start over. A corrupt record, or one that does not match the content, model, and device, is kept and reported. A legacy `视频名.video-to-srt.json` beside the video is imported once when its content hash, model, and device match, then removed.

Use `--translator cursor` with a signed-in Cursor CLI. The optional `--translator api` mode requires `SUBTITLE_API_KEY` and `SUBTITLE_API_MODEL`, and accepts `SUBTITLE_API_URL` for compatible endpoints. The default bilingual file is `bilingual.srt` in the library. Use `-o` for one video and `--force` to overwrite a finished result. See [中文说明](README.zh.md).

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
