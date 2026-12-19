# Cut a span from audio

Cut lets a user keep one time span from an audio file and write it to a new file, using either an end time or a duration.

## Sub-features

- `cut-duration` writes a clip from `--start` plus `--duration`.
- `cut-end` writes a clip from `--start` plus `--end`.
- `cut-json` prints one JSON object with the resolved span.
- `cut-proof` shows the output duration matches the requested span.

## How to get to it (user POV)

- Run `acut talk.wav --start 0 --duration 1 -o clip.wav`.
- Run `audio-cut talk.wav --start 0 --end 1 -o clip.wav`.

## Driving it with control-mywikitools

Preconditions:

- `$CTRL doctor` prints `doctor: ok`.
- `$RUN_DIR/fixtures/talk.wav` exists and is about 3 seconds.
- `$RUN_DIR/work/cut-duration.wav` does not exist.

- **Cut by duration.** Run `$CTRL cli -- acut "$RUN_DIR/fixtures/talk.wav" --start 0 --duration 1 -o "$RUN_DIR/work/cut-duration.wav" --json-output --json-errors`. Exit code `0`. stdout JSON has `"status":"ok"`, `"duration":1.0` or `1`, and `"output"` ending in `cut-duration.wav`.
- **Prove duration.** Run `ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "$RUN_DIR/work/cut-duration.wav"`. The printed duration is between `0.9` and `1.2`.
- **Source unchanged.** `ffprobe` duration of `$RUN_DIR/fixtures/talk.wav` is still about `3`.
- **Cut by end.** Run `$CTRL cli -- audio-cut "$RUN_DIR/fixtures/talk.wav" --start 1 --end 2 -o "$RUN_DIR/work/cut-end.wav" --json-output --json-errors`. Exit code `0`. JSON `"start"` is `1` and `"end"` is `2`.
- **Proof.** Keep the helper evidence files and both `ffprobe` transcripts under `$EVIDENCE_DIR`.

## Gotchas

- `--end` and `--duration` together exit 2. That is a refusal, not a successful cut.
- Default output goes under `$VIDEO_TO_SRT_LIBRARY/音频`. Always pass `-o` into `$RUN_DIR/work` so the proof path is obvious.
- `--dry-run` does not read duration and does not write the output. A dry-run is not proof that a cut works.
- Re-encoding can make the probed duration differ from the request by a small fraction of a second. Use a range, not exact equality.
