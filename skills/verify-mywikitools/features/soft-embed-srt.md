# Embed subtitles as a soft track

Soft embed lets a user keep the original picture and add an SRT as a subtitle track.

## Sub-features

- `soft-embed` writes a new video with a subtitle stream.
- `soft-json` reports the output path.
- `soft-proof` shows `ffprobe` lists a subtitle codec.

## How to get to it (user POV)

- Run `stv clip.mp4 clip.srt -o clip.soft.mp4 --mode soft`.
- Run `srt-to-video clip.mp4 clip.srt -o clip.soft.mp4 --mode soft`.

## Driving it with control-mywikitools

Preconditions:

- `$CTRL doctor` prints `doctor: ok`.
- `$RUN_DIR/fixtures/clip.mp4` and `$RUN_DIR/fixtures/clip.srt` exist.
- `$RUN_DIR/work/clip.soft.mp4` does not exist.

- **Soft embed.** Run `$CTRL cli -- stv "$RUN_DIR/fixtures/clip.mp4" "$RUN_DIR/fixtures/clip.srt" -o "$RUN_DIR/work/clip.soft.mp4" --mode soft --json-output --json-errors`. Exit code `0`.
- **Prove subtitle stream.** Run `ffprobe -v error -select_streams s -show_entries stream=codec_name -of csv=p=0 "$RUN_DIR/work/clip.soft.mp4"`. A codec name is printed, typically `mov_text` for `.mp4`.
- **Proof.** Keep helper evidence and the `ffprobe` transcript under `$EVIDENCE_DIR`.

## Gotchas

- Default `--mode burn` needs ffmpeg with the `subtitles` filter. Homebrew `ffmpeg` often lacks it. Use `--mode soft` unless doctor proved burn works.
- Soft embed copies video and audio. It does not prove burned-in pixels.
