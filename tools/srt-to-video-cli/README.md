# srt-to-video

[简体中文](README.zh.md)

Part of the [MyWikiTools](../../README.md) monorepo (`tools/srt-to-video-cli/`).

Merge an SRT file into a new video. `video-to-srt` (`vts`) writes the SRT. This tool does the reverse step: burn the words into the picture, or keep the original video and add a subtitle track.

| Entry | Command |
|-------|---------|
| Short | **`stv`** |
| Long | **`srt-to-video`** |

Requires Python 3.11+ and `ffmpeg` on `PATH`. Burn-in uses ffmpeg's `subtitles` filter, which needs a build with libass. Homebrew's `ffmpeg` formula does not include that filter; `ffmpeg-full` does. Soft embedding does not need libass.

```bash
pipx install ./tools/srt-to-video-cli
stv video.mp4 video.srt -o video.burned.mp4
stv video.mp4 video.srt -o video.soft.mp4 --mode soft
```

Reinstall an older copy with `pipx install --force ./tools/srt-to-video-cli`.

## Modes

`--mode burn` is the default. It re-encodes the video with libx264 (CRF 20, preset `medium`, `yuv420p`) and copies the audio. Paths with spaces, colons, quotes, commas, or brackets are escaped for the subtitles filter and passed to ffmpeg without a shell, on macOS and Windows.

`--mode soft` copies video and audio and adds one subtitle track:

| Output | Subtitle codec |
|--------|----------------|
| `.mp4` `.m4v` `.mov` | `mov_text` |
| `.mkv` | `srt` |
| `.webm` | `webvtt` |

The soft track language defaults to `chi`. Override it with `--subtitle-language eng`. mp4 timed text does not keep advanced SRT styling.

If `-o` and the optional `OUTPUT` argument are both omitted, the file is written to `~/MyResource/视频/<stem>.subtitled<suffix>` (or `$VIDEO_TO_SRT_LIBRARY/视频`, the same library root as `vts`). The folder is created when missing. An existing file is left in place unless `--force`.

```bash
vts --language zh video.mp4
stv video.mp4 ~/MyResource/字幕/video.medium.src-en.zh.srt -o video.zh.mp4
stv video.mp4 subs.srt video.soft.mkv --mode soft
stv video.mp4 "my subs.srt" -o out.mp4 --dry-run
```

`--dry-run` prints the ffmpeg command and does not run it. `--json-output` prints one JSON object on stdout (`status`, `mode`, paths, codecs, `ffmpeg` argv). Failures that this tool detects use exit code 2 and, with `--json-errors`, `{"status":"error","error":"..."}` on stderr. ffmpeg failures use exit code 1.

Help language: `--lang both|en|zh` or `STV_CLI_LANG`.

On macOS the burn-in font defaults to PingFang SC. On Windows it defaults to Microsoft YaHei. Pass `--font` to change it, or `--font ""` to leave the choice to libass.

Burn-in applies safe margins by default (`--margin` 56 px left/right, `--margin-v` 48 px bottom) so long lines wrap inside the frame. Margins scale with the video resolution; increase them when you need more inset, e.g. `stv … --margin 96 --margin-v 72`.

Agent skill: [`skills/srt-to-video-cli/SKILL.md`](../../skills/srt-to-video-cli/SKILL.md).
