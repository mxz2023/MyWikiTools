# Keep an existing output

The media CLIs refuse to overwrite an existing output unless the user passes `--force`.

## Sub-features

- `keep-acut` leaves an existing `acut` output in place.
- `keep-vea` leaves an existing `vea` output in place.
- `keep-force` overwrites only when `--force` is present.

## How to get to it (user POV)

- Run the same `acut` or `vea` command a second time without `--force`.
- Add `--force` only when the user asked to replace the file.

## Driving it with control-mywikitools

Preconditions:

- `$CTRL doctor` prints `doctor: ok`.
- A first successful cut has written `$RUN_DIR/work/keep.wav`.

- **Refuse overwrite.** Run `$CTRL cli -- acut "$RUN_DIR/fixtures/talk.wav" --start 0 --duration 1 -o "$RUN_DIR/work/keep.wav" --json-output --json-errors`. Exit code `2`. stderr JSON or text says the output already exists.
- **File unchanged.** Record `ffprobe` duration and file size before and after the refused command. Both stay the same.
- **Force overwrite.** Run the same command with `--force`. Exit code `0` and the file is rewritten.
- **Proof.** Keep both command transcripts and the before/after size listing under `$EVIDENCE_DIR`.

## Gotchas

- A refused overwrite is success for this feature. Do not treat exit 2 as a broken cut.
- `--json-errors` puts the error object on stderr, not stdout.
