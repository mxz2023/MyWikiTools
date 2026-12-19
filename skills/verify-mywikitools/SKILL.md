---
name: verify-mywikitools
description: >-
  Drive MyWikiTools local media CLIs (acut, vea, stv) the way a user does and
  capture proof. Use when verifying audio cut, video audio extract, subtitle
  merge, overwrite refusal, or any change under tools/audio-cut-cli,
  tools/video-extract-audio-cli, or tools/srt-to-video-cli.
---

# Verify MyWikiTools media CLIs

This repo is a monorepo of pipx CLIs. The surface a user touches is the terminal. This skill drives the local media tools that can run without personal accounts: `acut` / `audio-cut`, `vea` / `video-extract-audio`, and `stv` / `srt-to-video`.

Other surfaces exist and are out of the default drive path:

- `gmp`, `ahp`, `mfp`, `xj` read personal health or training data. Do not query the user's live stores.
- `fnotify` sends Feishu messages. Do not send.
- `video-to-srt` / `vts` needs Whisper models and writes `~/MyResource` unless isolated.
- `sta` / `srt-to-audio` defaults to a network voice.
- `vehicle-restriction` fetches official city pages.
- `tts` uses the macOS speech engine.

Canonical files live in `skills/verify-mywikitools/`. `.cursor/skills/verify-mywikitools` is a symlink to that directory.

Read [features/README.md](features/README.md) before driving. Use the matching feature file as the recipe.

## Launch

From the repo root of this checkout:

```bash
skills/verify-mywikitools/scripts/control-mywikitools launch
```

Launch creates `/tmp/mwt-verify-<run_id>/`, a venv, installs the three media packages from **this checkout**, and writes fixtures with ffmpeg:

- `fixtures/talk.wav` — 3 second 440 Hz tone
- `fixtures/clip.mp4` — 3 second black video with the same tone
- `fixtures/clip.srt` — two cues

Ready means launch printed `ready run_id=...` and the three fixture files exist. There is no long-lived server. Each drive is a new process.

State lives in `/tmp/mwt-verify-state/current`. Evidence lives in `/tmp/mwt-verify-evidence-<run_id>/`.

Two launches cannot share the state file. If launch says a run is already active, run cleanup or refuse. Never drive `~/.local/bin/acut` or any other pipx copy; those are not this checkout.

Set `VIDEO_TO_SRT_LIBRARY` to the run library. Never write `~/MyResource`.

## Doctor

```bash
skills/verify-mywikitools/scripts/control-mywikitools doctor
```

Doctor is read-only. It requires:

- `acut`, `vea`, and `stv` resolve inside the verification venv
- `VIDEO_TO_SRT_LIBRARY` is the run library, not `~/MyResource`
- `ffmpeg` and `ffprobe` are on `PATH`
- fixtures exist
- `acut --help` exits 0

If doctor fails, do not drive.

## Drive

Put the helper on a known path and run user commands through it:

```bash
CTRL=skills/verify-mywikitools/scripts/control-mywikitools
$CTRL cli -- acut "$RUN_DIR/fixtures/talk.wav" --start 0 --duration 1 -o "$RUN_DIR/work/clip.wav" --json-output --json-errors
```

`cli` prepends the verification venv to `PATH`, sets the disposable library, records stdout, stderr, exit code, and the command under the evidence directory, then reprints stdout and stderr.

These CLIs are short-lived and non-interactive. Drive them as literal argv. Do not wrap them in a shell string. Prefer `--json-output --json-errors` for assertions.

Stable handles:

- `acut SOURCE --start TIME --end TIME|-duration TIME -o OUTPUT`
- `vea VIDEO -o OUTPUT`
- `stv VIDEO SRT -o OUTPUT --mode soft`
- `--force` is required to overwrite
- `--dry-run` prints the ffmpeg argv and must not create the output file

After a mutating command, confirm the output with `ffprobe`, not only the JSON status.

## Evidence

Proof standards:

- Exercise the real CLI path a user would type. Do not call Python setters.
- Capture the command and the resulting file state, not only the exit code.
- Check side effects: output file exists, duration from `ffprobe`, original file unchanged, `~/MyResource` untouched.
- `--dry-run` is safe only after observing that the output path is still absent.
- Keep artifacts in `/tmp/mwt-verify-evidence-<run_id>/`. Cleanup must not delete that directory.

For each proof, keep the helper `.meta.txt`, `.stdout.txt`, `.stderr.txt`, `.exit.txt`, plus `ffprobe` output for media files.

## Cleanup

```bash
skills/verify-mywikitools/scripts/control-mywikitools cleanup
```

Cleanup deletes the run directory and the state file. It does not kill processes by name. These drives do not leave servers. It never deletes `/tmp/mwt-verify-evidence-<run_id>/`.

After cleanup, confirm the evidence directory still exists.

## Helpers

`skills/verify-mywikitools/scripts/control-mywikitools` is executable. Invoke it as shown above. Subcommands: `launch`, `doctor`, `cli -- ...`, `cleanup`.
