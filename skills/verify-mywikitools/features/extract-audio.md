# Extract audio from a video

Extract lets a user save a video's soundtrack as wav or mp3 and drop the picture.

## Sub-features

- `extract-wav` writes a wav next to a chosen output path.
- `extract-json` reports format, track, and output path.
- `extract-proof` shows the wav has an audio stream and a duration near the source.

## How to get to it (user POV)

- Run `vea clip.mp4 -o clip.wav`.
- Run `video-extract-audio clip.mp4 clip.wav`.

## Driving it with control-mywikitools

Preconditions:

- `$CTRL doctor` prints `doctor: ok`.
- `$RUN_DIR/fixtures/clip.mp4` exists.
- `$RUN_DIR/work/extract.wav` does not exist.

- **Extract wav.** Run `$CTRL cli -- vea "$RUN_DIR/fixtures/clip.mp4" -o "$RUN_DIR/work/extract.wav" --json-output --json-errors`. Exit code `0`. stdout JSON has `"status":"success"` and `"format":"wav"`.
- **Prove audio.** Run `ffprobe -v error -select_streams a -show_entries stream=codec_name -of csv=p=0 "$RUN_DIR/work/extract.wav"`. The codec is `pcm_s16le`.
- **Prove duration.** The wav duration is between `2.8` and `3.2`.
- **Proof.** Keep helper evidence and `ffprobe` transcripts under `$EVIDENCE_DIR`.

## Gotchas

- `--dry-run` does not check that the video has audio and does not write a file.
- A video with no audio track exits 2. The fixture `clip.mp4` does have audio.
- Default output is `<stem>.wav` beside the video. Pass `-o` into `$RUN_DIR/work`.
