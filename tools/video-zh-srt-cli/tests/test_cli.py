from pathlib import Path

import pytest

from video_zh_srt.cli import Cue, format_srt, output_path, parse_translation, translate_with_agent, transcribe_chunks, segment_to_cues


def test_output_path_keeps_video_stem(tmp_path):
    assert output_path(tmp_path / "偷情1.mp4") == tmp_path / "偷情1.srt"


def test_srt_uses_original_times_and_bilingual_text():
    cues = [Cue(1.235, 3.5, "Hello", "你好"), Cue(4, 5, "Bye", "再见")]
    assert format_srt(cues) == (
        "1\n00:00:01,235 --> 00:00:03,500\n你好\nHello\n\n"
        "2\n00:00:04,000 --> 00:00:05,000\n再见\nBye\n"
    )


def test_translation_rejects_missing_items():
    with pytest.raises(ValueError, match="数量"):
        parse_translation('{"translations":["你好"]}', 2)


def test_translation_accepts_fenced_json():
    assert parse_translation('```json\n{"translations":["你好"]}\n```', 1) == ["你好"]


def test_codex_translation_uses_read_only_and_result_file(tmp_path, monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        result_file = Path(command[command.index("--output-last-message") + 1])
        result_file.write_text('{"translations":["你好"]}', encoding="utf-8")

    monkeypatch.setattr("video_zh_srt.cli.subprocess.run", fake_run)
    assert translate_with_agent(["Hello"], "codex", tmp_path) == ["你好"]
    command, kwargs = calls[0]
    assert command[:2] == ["codex", "exec"]
    assert command[command.index("--sandbox") + 1] == "read-only"
    assert kwargs["input"].find("Hello") >= 0


def test_cursor_translation_reads_final_result(tmp_path, monkeypatch):
    class Result:
        stdout = '{"type":"result","result":"{\\"translations\\":[\\"你好\\"]}"}'

    def fake_run(command, **kwargs):
        assert "--mode=ask" in command
        return Result()

    monkeypatch.setattr("video_zh_srt.cli.subprocess.run", fake_run)
    assert translate_with_agent(["Hello"], "cursor", tmp_path) == ["你好"]


def test_chunk_transcription_keeps_absolute_times_and_deduplicates_overlap():
    from types import SimpleNamespace
    import numpy as np

    class Model:
        calls = 0

        def transcribe(self, audio, **kwargs):
            self.calls += 1
            if self.calls == 1:
                return iter([SimpleNamespace(start=4, end=6, text="first")]), None
            return iter([SimpleNamespace(start=0, end=2, text="first"),
                         SimpleNamespace(start=3, end=5, text="second")]), None

    cues = transcribe_chunks(Model(), np.zeros(12 * 16000, dtype=np.float32),
                             window_seconds=6, context_seconds=2)
    assert [(cue.start, cue.end, cue.english) for cue in cues] == [
        (4, 6, "first"), (7, 9, "second")]


def test_word_timing_splits_speech_across_long_pause():
    from types import SimpleNamespace as Word
    segment = Word(start=0, end=44, text=" No, you", words=[
        Word(start=0, end=0.5, word=" No,"),
        Word(start=30, end=30.4, word=" you")])
    cues = segment_to_cues(segment, offset=100)
    assert [(c.start, c.end, c.english) for c in cues] == [
        (100, 100.9, "No,"), (130, 130.8, "you")]


def test_default_window_includes_five_seconds_of_context():
    import numpy as np

    class Model:
        sizes = []

        def transcribe(self, audio, **kwargs):
            self.sizes.append(len(audio))
            return iter(()), None

    model = Model()
    transcribe_chunks(model, np.zeros(20 * 16000, dtype=np.float32), window_seconds=10)
    assert model.sizes == [15 * 16000, 15 * 16000]
