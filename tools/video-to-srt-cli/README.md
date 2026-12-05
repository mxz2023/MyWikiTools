# video-to-srt

Generate a Chinese, English, or bilingual `.srt` file from an English video. The video is not modified.

Requires Python 3.10+, `ffmpeg`, `faster-whisper` (installed with the package), and a signed-in Codex CLI by default. No API key is needed.
The package includes `socksio` for environments that download models through a SOCKS proxy. Reinstall an older local copy with `pipx install --force ./tools/video-to-srt-cli`.

```bash
pipx install ./tools/video-to-srt-cli
video-to-srt '/path/to/video.mp4'
```

The command also has a short alias, `vts`, for example `vts -a /path/to/video.mp4`. Reinstall the package to make this new executable available.

Run `vts -h` for `Usage:`, `Options:`, and `Commands:` sections. `vts generate video.mp4` is equivalent to `vts video.mp4`; `vts describe` prints the JSON CLI contract.

Select output language with `--language` (`both` is the default):

```bash
video-to-srt --language zh video.mp4    # video.zh.srt
video-to-srt --language en video.mp4    # video.en.srt
video-to-srt --language both video.mp4  # video.bilingual.srt
```

English-only mode skips translation. Chinese and bilingual modes translate recognized English cues.

Generate all three files in one transcription and translation run:

```bash
video-to-srt --all-languages video.mp4
```

This writes `video.zh.srt`, `video.en.srt`, and `video.bilingual.srt`.

## Reuse transcription by file content

The CLI stores a transcript for the file contents, not for a sidecar next to the video. The key is the SHA-256 of the whole file plus the Whisper model and device. A copy, rename, or move with the same bytes reuses that transcript and skips recognition. Progress is saved after each 60-second window and each translation batch. The cache lives in `~/.cache/video-to-srt/` unless `VIDEO_TO_SRT_CACHE` is set, and it remains after the SRT files are written.

```bash
video-to-srt --all-languages --codex-model gpt-6-luna /path/to/video.mp4
```

Add `--restart-transcription` to discard the saved transcript for this content and start over. A corrupt record, or one that does not match the content, model, and device, is kept and reported. A legacy `视频名.video-to-srt.json` beside the video is imported once when its content hash, model, and device match, then removed.

Use `--translator cursor` with a signed-in Cursor CLI. The optional `--translator api` mode requires `SUBTITLE_API_KEY` and `SUBTITLE_API_MODEL`, and accepts `SUBTITLE_API_URL` for compatible endpoints. The default output is `/path/to/video.bilingual.srt`; use `-o` to change it and `--force` to overwrite it. See [中文说明](README.zh.md).

## Agent / Skill integration

Run `video-to-srt -h` for bilingual English and Chinese descriptions of every argument. Common short options include `-l` for language, `-a` for all languages, `-m` for the Codex model, `-o` for output, `-f` to overwrite, `-r` to restart, `-j` for JSON results, `-e` for JSON errors, and `-s` for the JSON CLI contract. The help output lists the remaining aliases.

Use `--describe` to print the machine-readable JSON contract, including arguments, defaults, language modes, output suffixes, output channels, and exit codes:

```bash
video-to-srt --describe
# Equivalent: video-to-srt -s
```

Add `--json-output` for one JSON result object on stdout; transcription and translation progress remain on stderr:

```bash
video-to-srt --language both --json-output /path/to/video.mp4
# Equivalent: video-to-srt -l both -j -e /path/to/video.mp4
```

Success has the shape `{"status":"success","video":"...","outputs":["..."],"cue_count":42,"languages":["both"]}`. With `--json-errors`, argument and processing errors are written to stderr as `{"status":"error","error":"..."}`. Exit codes are `0` for success, `1` for processing errors, and `2` for argument or configuration errors. Agents should check both the exit code and JSON `status`.

`--all-languages` creates all three language files and cannot be combined with `--output`. Use `-o` to select a single output path in single-language mode. Without `--force`, existing output files are preserved.

After writing each SRT file, the CLI checks for overlapping time ranges and merges them into one display block. Bilingual blocks keep Chinese and English on separate lines. Long chains are split at the next cue start to keep the subtitle readable without overlap; the number of merged overlaps is reported on stderr.
