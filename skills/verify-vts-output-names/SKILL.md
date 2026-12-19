---
name: verify-vts-output-names
description: >-
  Model-check video-to-srt subtitle title allocation. Use when changing
  tools/video-to-srt-cli library output names, folder transcription, or
  ~/MyResource/字幕 file names, or when two videos could share one SRT title.
---

# Verify video-to-srt output names

Property, in one sentence: two videos with different content never receive the same subtitle title in one library, and the same content always keeps the first title.

Harm, in one sentence: if two different `clip.mp4` files share the title `clip`, their finished files `字幕/clip.<model>.src-<lang>.<language>.srt` overwrite each other.

This skill checks that promise. It does not change product code.

Canonical files live in `skills/verify-vts-output-names/`. `.cursor/skills/verify-vts-output-names` is a symlink to that directory.

## Coverage

- `tools/video-to-srt-cli/src/video_to_srt_cli/library.py`
  - `_title_taken`
  - `allocate_output_name`
  - `library_srt_path`
- `tools/video-to-srt-cli/src/video_to_srt_cli/pipeline.py` `process_one` (allocate, later `write_srt_file`)
- `tools/video-to-srt-cli/src/video_to_srt_cli/cli.py` folder mode `ThreadPoolExecutor`

Sync commit: `1e7948883ec71e2cd919544608db4bb82dd2365e`

If any covered file changed after that commit, re-read those functions, update `VtsOutputNames.tla` if the steps changed, rerun the check, and only then move the sync commit forward.

## Tool

TLA+ / TLC, because the question is whether allocation and SRT writes can happen in a bad order. The repo is Python; no SMT verifier for this code is installed. The check also calls the real `allocate_output_name`.

Java must be on `PATH`. The helper downloads a pinned `tla2tools.jar` from the TLA+ v1.8.0 release URL into `/tmp/vts-tlc/`.

When TLC reports a violation, read the result with the pstack `/statechart` skill. Do not copy `/statechart` commands into this skill.

## Bounds and assumptions

- Three jobs: `A` and `A2` share content `shaA`; `B` has `shaB`.
- All three stems are `clip`.
- One `allocate_output_name` call is one step, matching `_OUTPUT_NAME_LOCK`.
- `_title_taken` sees a title only after an SRT with that prefix exists. The model does not invent a reservation file the code does not write.
- Titles are bounded to `clip` and `clip-2`.
- Out of scope: Whisper, translation, cache checkpoints, two machines, and titles beyond `-2`.

## Run

From the repo root:

```bash
skills/verify-vts-output-names/scripts/check-vts-output-names
```

The helper runs:

1. TLC on the current model (`VtsOutputNames.cfg`)
2. TLC on the mutant that ignores an already owned title (`VtsOutputNamesMutant.cfg`)
3. The real `allocate_output_name` on two different `clip.mp4` files before any SRT exists, then a second path with the same content after a dummy `字幕/<title>.medium.src-en.zh.srt` is written

## How to read the result

`SameContentSameTitle` currently holds: a second path with the same sha reuses the first title.

`DifferentContentDifferentTitle` currently fails. Counterexample in code words:

1. `process_one` hashes `a/clip.mp4` and `allocate_output_name` returns `clip`, writing only `cache/<shaA>/output-names.json`.
2. Before `write_srt_file` creates `字幕/clip.*.srt`, the folder worker hashes `b/clip.mp4`.
3. `_title_taken("clip")` looks for `字幕/clip.*.srt` or a `library/clip` directory. Neither exists yet.
4. The second video also receives `clip`.
5. Both later write the same SRT paths.

The Python probe prints `FINDING:` for that collision. That finding stays a finding. Do not weaken `DifferentContentDifferentTitle` to make TLC pass. Do not change product code unless the user asks.

The mutant config must fail `SameContentSameTitle`. If the mutant passes, the check is not able to fail and is not trustworthy.

A TLC failure of `SameContentSameTitle` on the current config, or a Python `FINDING` that the same content got two titles, is a real bug or a model that no longer matches the code. Re-read `allocate_output_name` before editing the spec.

## Scratch proof that the check can fail

On a scratch copy of `library.py`, skip the `if owned:` reuse branch so every call picks a new candidate. Rerun the helper. After the dummy SRT exists, the Python same-content probe must print `FINDING: the same content received two titles.` Restore the file. The current finding on different contents must still be present.

## Helpers

`skills/verify-vts-output-names/scripts/check-vts-output-names` is executable.
