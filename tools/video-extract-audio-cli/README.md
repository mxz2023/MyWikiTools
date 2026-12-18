# video-extract-audio

[简体中文](README.zh.md)

Part of the [MyWikiTools](../../README.md) monorepo (`tools/video-extract-audio-cli/`).

Extract the audio from a video and write a wav or mp3 file. The picture is dropped.

| Entry | Command |
|-------|---------|
| Short | **`vea`** |
| Long | **`video-extract-audio`** |

Requires Python 3.11+ and `ffmpeg` on `PATH`. mp3 uses LAME (`libmp3lame`). Homebrew's `ffmpeg` formula includes it.

```bash
pipx install ./tools/video-extract-audio-cli
vea clip.mp4
vea clip.mp4 -o clip.mp3
```

Reinstall an older copy with `pipx install --force ./tools/video-extract-audio-cli`.

## Output

wav is 16-bit PCM (`pcm_s16le`). mp3 defaults to 192 kbps. Change it with `--bitrate 128k` (32k–320k).

The format is wav unless the output name ends in `.mp3`, or you pass `--format mp3`. `--format` and the file suffix must match.

If `-o` and the optional `OUTPUT` argument are both omitted, the file is written next to the video as `<stem>.wav` (or `<stem>.mp3` when the format is mp3). An existing file is left in place unless `--force`.

`--track 0` selects the audio stream. `0` is the first track.

```bash
vea clip.mp4
vea clip.mp4 talk.wav
vea clip.mp4 -o talk.mp3 --bitrate 320k
vea "my clip.mp4" -o "my clip.wav" --dry-run
```

`--dry-run` prints the ffmpeg command and does not run it. It does not check that the video actually has audio. `--json-output` prints one JSON object on stdout (`status`, `format`, paths, codec, bitrate, track, `ffmpeg` argv). Failures that this tool detects use exit code 2 and, with `--json-errors`, `{"status":"error","error":"..."}` on stderr. ffmpeg failures use exit code 1. A video with no audio track is exit code 2.

Help language: `--lang both|en|zh` or `VEA_CLI_LANG`.

Agent skill: [`skills/video-extract-audio-cli/SKILL.md`](../../skills/video-extract-audio-cli/SKILL.md).
