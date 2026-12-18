# audio-cut

[简体中文](README.zh.md)

Part of the [MyWikiTools](../../README.md) monorepo (`tools/audio-cut-cli/`).

Cut one span from an audio file into a new file. Give a start and an end, or a start and a duration.

| Entry | Command |
|-------|---------|
| Short | **`acut`** |
| Long | **`audio-cut`** |

Requires Python 3.11+ and `ffmpeg` plus `ffprobe` on `PATH`.

```bash
pipx install ./tools/audio-cut-cli
acut talk.m4a --start 1:00 --end 2:30 -o talk.clip.m4a
acut talk.wav --start 12.5 --duration 8 -o talk.clip.wav
```

Reinstall an older copy with `pipx install --force ./tools/audio-cut-cli`.

Times can be seconds (`90`, `90.5`), `M:SS` (`1:30`), `H:MM:SS` (`1:02:03.5`), or `1m30s`. A comma counts as a decimal point, so `1:02:03,5` works.

The default re-encodes so the cut follows the requested time. `--copy` keeps the original packets. That is faster, the cut may miss the exact sample, and the output suffix must match the input.

If `-o` and the optional `OUTPUT` argument are omitted, the file is written to `~/MyResource/音频/<stem>.cut<suffix>` (or `$VIDEO_TO_SRT_LIBRARY/音频`, the same library root as `vts`). The folder is created when missing. An existing file is left in place unless `--force`.

```bash
acut talk.m4a --start 0 --duration 30 --dry-run
acut talk.m4a --start 1:00 --end 1:20 -o talk.clip.m4a --json-output --json-errors
```

`--dry-run` prints the ffmpeg command and does not read the duration. `--json-output` prints one JSON object on stdout (`status`, paths, `start`, `end`, `duration`, `ffmpeg` argv). Failures that this tool detects use exit code 2 and, with `--json-errors`, `{"status":"error","error":"..."}` on stderr. ffmpeg failures use exit code 1.

Output suffixes: `.wav` `.aif` `.aiff` `.caf` `.flac` `.m4a` `.mp4` `.aac` `.mp3` `.ogg` `.opus`.

Help language: `--lang both|en|zh` or `ACUT_CLI_LANG`.

Agent skill: [`skills/audio-cut-cli/SKILL.md`](../../skills/audio-cut-cli/SKILL.md).
