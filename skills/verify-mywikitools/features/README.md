# MyWikiTools media CLI verification map

This directory is the maintained source for verifying the local media CLIs. Read this index before driving, then use the matching feature file as the recipe.

## Baseline preconditions

- Launch with `skills/verify-mywikitools/scripts/control-mywikitools launch`.
- Source `/tmp/mwt-verify-state/current` for `RUN_DIR` and `EVIDENCE_DIR`.
- Set `CTRL=skills/verify-mywikitools/scripts/control-mywikitools`.
- Run `$CTRL doctor` and require `doctor: ok`.
- Drive only binaries from the verification venv.
- Never drive an instance that was not started by this verification run.
- Never write `~/MyResource`.

## Driving conventions

- Start every recipe from the baseline fixtures unless its preconditions say otherwise.
- Treat every command as literal. Keep quoted names and flags unchanged.
- Run terminal actions through `$CTRL cli -- <command>`.
- After a write, probe the output file. Do not trust JSON `status` alone.
- Restore nothing in the user's library. The run library is disposable.
- Do not remove proof artifacts during cleanup.

## Proof and skip reporting

- Capture the user action and the resulting state, not only the final exit code.
- CLI proof includes the command, stdout, stderr, and exit code.
- Mutation proof includes `ffprobe` of the output and a check that the source file is unchanged.
- Record the feature ID and entry point used with every artifact.
- Report an unreachable path with the attempted command and the unmet precondition.
- Do not report a skipped entry point as verified through a different path.

## Feature entry contract

Each feature file starts with an H1 title and one paragraph describing the user-visible behavior. It then uses exactly four H2 sections in this order.

1. `Sub-features` lists short IDs with one line for each behavior.
2. `How to get to it (user POV)` lists every user entry point.
3. `Driving it with control-mywikitools` starts with `Preconditions:` and uses labeled bullets that pair each user action with an exact command and observable result.
4. `Gotchas` lists traps that can waste or invalidate a verification run.

Keep implementation details out of the map. Name only user paths, stable handles, required state, commands, and observable proof.

## Features

- [Cut a span from audio](./cut-audio.md) covers `acut` start/end, start/duration, JSON output, and duration proof.
- [Extract audio from a video](./extract-audio.md) covers `vea` wav extract and the missing-audio refusal.
- [Keep an existing output](./keep-existing-output.md) covers overwrite refusal without `--force`.
- [Embed subtitles as a soft track](./soft-embed-srt.md) covers `stv --mode soft` without libass.
