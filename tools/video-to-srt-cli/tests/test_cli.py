from pathlib import Path

import pytest

from video_zh_srt.cli import Cue, format_srt, merge_overlapping_srt, output_path, parse_translation, translate_with_agent, transcribe_chunks, segment_to_cues, subtitle_end, normalize_cues


def test_output_path_keeps_video_stem(tmp_path):
    video = tmp_path / "偷情1.mp4"
    assert output_path(video, "zh") == tmp_path / "偷情1.zh.srt"
    assert output_path(video, "en") == tmp_path / "偷情1.en.srt"
    assert output_path(video, "both") == tmp_path / "偷情1.bilingual.srt"


def test_all_language_output_paths_are_distinct(tmp_path):
    video = tmp_path / "sample.mp4"
    assert [output_path(video, lang).name for lang in ("zh", "en", "both")] == [
        "sample.zh.srt", "sample.en.srt", "sample.bilingual.srt"]


def test_json_result_contains_output_paths_and_counts(capsys, tmp_path, monkeypatch):
    import json
    from video_zh_srt.cli import main

    video = tmp_path / "clip.mp4"
    video.touch()
    monkeypatch.setattr("video_zh_srt.cli.transcribe", lambda *args, **kwargs: [Cue(0, 1, "hello", "你好")])
    code = main([str(video), "--language", "en", "--json-output"])
    assert code == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "success"
    assert result["outputs"] == [str(tmp_path / "clip.en.srt")]
    assert result["cue_count"] == 1


def test_describe_emits_machine_readable_contract(capsys):
    import json
    from video_zh_srt.cli import main

    assert main(["--describe"]) == 0
    contract = json.loads(capsys.readouterr().out)
    assert contract["command"] == "video-to-srt"
    assert contract["aliases"] == ["vts"]
    assert contract["language_modes"]["zh"]["output_suffix"] == ".zh.srt"
    assert contract["language_modes"]["both"]["output_suffix"] == ".bilingual.srt"
    assert contract["arguments"]["json_errors"]["flag"] == "--json-errors"
    assert contract["arguments"]["language"]["short_flag"] == "-l"


def test_json_errors_reports_validation_error(capsys, tmp_path):
    import json
    from video_zh_srt.cli import main

    with pytest.raises(SystemExit) as exc:
        main([str(tmp_path / "missing.mp4"), "-e"])
    captured = capsys.readouterr()
    assert exc.value.code == 2
    assert json.loads(captured.err)["status"] == "error"
    assert captured.out == ""


def test_all_languages_rejects_single_output_override(capsys, tmp_path):
    import json
    from video_zh_srt.cli import main

    video = tmp_path / "clip.mp4"
    video.touch()
    with pytest.raises(SystemExit) as exc:
        main([str(video), "-a", "-o", str(tmp_path / "out.srt"), "-e"])
    assert exc.value.code == 2
    assert "不能与 --all-languages" in json.loads(capsys.readouterr().err)["error"]


def test_srt_uses_original_times_and_bilingual_text():
    cues = [Cue(1.235, 3.5, "Hello", "你好"), Cue(4, 5, "Bye", "再见")]
    assert format_srt(cues, "both") == (
        "1\n00:00:01,235 --> 00:00:03,735\n你好\nHello\n\n"
        "2\n00:00:04,000 --> 00:00:06,500\n再见\nBye\n"
    )
    assert format_srt(cues, "en").splitlines()[2] == "Hello"
    assert format_srt(cues, "zh").splitlines()[2] == "你好"


def test_srt_postcheck_merges_overlapping_bilingual_entries():
    cues = [Cue(890.84, 891.2, "It's okay.", "没关系。"),
            Cue(891.48, 891.6, "too easy", "太轻松了"),
            Cue(891.5, 894.56, "Jesus, Jesus help us.", "耶稣，耶稣，救救我们。")]
    merged, count = merge_overlapping_srt(format_srt(cues), "both")
    assert count == 2
    assert merged.count(" --> ") == 1
    assert merged.splitlines()[2:] == [
        "没关系。太轻松了，耶稣，耶稣，救救我们。",
        "It's okay. too easy, Jesus, Jesus help us."]


def test_srt_postcheck_separates_fragments_without_punctuation():
    cues = [Cue(0, 1, "first", "第一段"), Cue(1, 2, "second", "第二段")]
    merged, count = merge_overlapping_srt(format_srt(cues), "both")
    assert count == 1
    assert merged.splitlines()[2:] == ["第一段，第二段", "first, second"]


def test_srt_postcheck_preserves_nonoverlapping_entries():
    cues = [Cue(0, 1, "Hello", "你好"), Cue(4, 5, "Bye", "再见")]
    original = format_srt(cues, "en")
    checked, count = merge_overlapping_srt(original, "en")
    assert count == 0
    assert checked == original


def test_translation_rejects_missing_items():
    with pytest.raises(ValueError, match="数量"):
        parse_translation('{"translations":["你好"]}', 2)


def test_translation_accepts_fenced_json():
    assert parse_translation('```json\n{"translations":["你好"]}\n```', 1) == ["你好"]


def test_translation_batch_splits_and_retries_malformed_response(tmp_path, monkeypatch):
    from video_zh_srt.cli import translate_with_retry

    calls = []

    def fake_translate(lines, agent, directory, model=None):
        calls.append(lines)
        if len(lines) > 1:
            raise ValueError("翻译条目数量与英文字幕数量不一致")
        return [f"译:{lines[0]}"]

    monkeypatch.setattr("video_zh_srt.cli.translate_with_agent", fake_translate)
    assert translate_with_retry(["one", "two", "three", "four"], "codex", tmp_path,
                                batch_label="2") == ["译:one", "译:two", "译:three", "译:four"]
    assert calls == [["one", "two", "three", "four"], ["one", "two"], ["one"],
                     ["two"], ["three", "four"], ["three"], ["four"]]


def test_translation_single_item_error_identifies_batch_and_source(tmp_path, monkeypatch):
    from video_zh_srt.cli import translate_with_retry

    def fake_translate(*args, **kwargs):
        raise ValueError("JSON 输出无效")

    monkeypatch.setattr("video_zh_srt.cli.translate_with_agent", fake_translate)
    with pytest.raises(ValueError, match=r"批次 3.*英文原文：hello"):
        translate_with_retry(["hello"], "codex", tmp_path, batch_label="3")


def test_transcription_checkpoint_resumes_at_next_window(tmp_path):
    import json
    import numpy as np
    from types import SimpleNamespace
    from video_zh_srt.cli import transcribe_chunks

    class Model:
        def __init__(self):
            self.calls = 0

        def transcribe(self, audio, **kwargs):
            self.calls += 1
            return iter([SimpleNamespace(start=0, end=1, text=" resumed", words=[
                SimpleNamespace(start=0, end=1, word=" resumed")])]), None

    checkpoint_file = tmp_path / "clip.video-to-srt.json"
    checkpoint = {"version": 1, "identity": {}, "cues": [
        {"start": 1.0, "end": 2.0, "english": "first", "chinese": ""}],
        "next_chunk": 1, "transcription_complete": False}
    model = Model()
    result = transcribe_chunks(model, np.zeros(12 * 16000, dtype=np.float32),
                               window_seconds=6, context_seconds=0, rescue_vad=False,
                               checkpoint=checkpoint, checkpoint_file=checkpoint_file)
    assert model.calls == 1
    assert [cue.english for cue in result] == ["first", "resumed"]
    saved = json.loads(checkpoint_file.read_text(encoding="utf-8"))
    assert saved["transcription_complete"] is True
    assert saved["next_chunk"] == 2


def test_checkpoint_rejects_changed_video_or_model(tmp_path):
    from video_zh_srt.cli import checkpoint_path, load_checkpoint

    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video")
    saved = load_checkpoint(checkpoint_path(video), video, "medium", "auto")
    checkpoint_path(video).write_text(__import__("json").dumps(saved), encoding="utf-8")
    with pytest.raises(ValueError, match="不匹配"):
        load_checkpoint(checkpoint_path(video), video, "large", "auto")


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


def test_codex_translation_accepts_model_override(tmp_path, monkeypatch):
    captured = []

    def fake_run(command, **kwargs):
        captured.extend(command)
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"translations":["你好"]}', encoding="utf-8")

    monkeypatch.setattr("video_zh_srt.cli.subprocess.run", fake_run)
    translate_with_agent(["Hello"], "codex", tmp_path, model="gpt-6-luna")
    assert captured[captured.index("--model") + 1] == "gpt-6-luna"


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
                             window_seconds=6, context_seconds=2, rescue_vad=False)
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
    assert model.sizes == [15 * 16000, 11 * 16000, 15 * 16000, 11 * 16000]


def test_dual_pass_keeps_non_vad_short_speech_without_duplicates():
    import numpy as np
    from types import SimpleNamespace

    class Model:
        def transcribe(self, audio, **kwargs):
            if kwargs["vad_filter"]:
                return iter(()), None
            return iter([SimpleNamespace(start=3, end=4, text=" yeah", words=[
                SimpleNamespace(start=3, end=3.5, word=" yeah")])]), None

    cues = transcribe_chunks(Model(), np.zeros(8 * 16000, dtype=np.float32),
                             window_seconds=10, context_seconds=5)
    assert len(cues) == 1
    assert cues[0].english == "yeah"


def test_cue_minimum_duration_is_long_enough_for_bilingual_reading():
    cue = Cue(0, 0.5, "Hello", "你好")
    assert subtitle_end(cue) - cue.start >= 2.5


def test_cues_with_nearby_timings_are_merged_without_overlap():
    cues = [Cue(1, 3, "hello", "你好"), Cue(2.7, 4, "hello there", "你好呀"),
            Cue(6, 7, "bye", "再见")]
    result = normalize_cues(cues)
    assert [(cue.start, cue.end, cue.english) for cue in result] == [
        (1, 2.7, "hello"), (2.7, 4, "hello there"), (6, 7, "bye")]


def test_different_overlapping_cue_is_kept():
    cues = [Cue(1, 3, "Jesus", "天啊"), Cue(2.5, 4, "Yeah", "对")]
    result = normalize_cues(cues)
    assert [cue.english for cue in result] == ["Jesus", "Yeah"]
    assert result[0].end == 2.5


def test_vad_rescue_only_scans_gaps_not_full_windows():
    import numpy as np
    from types import SimpleNamespace

    class Model:
        def transcribe(self, audio, **kwargs):
            if kwargs["vad_filter"]:
                return iter([SimpleNamespace(start=1, end=2, text="hello", words=[
                    SimpleNamespace(start=1, end=2, word=" hello")])]), None
            # rescue transcript in a 2-second gap after shifting its local origin
            return iter([SimpleNamespace(start=2, end=3, text="there", words=[
                SimpleNamespace(start=2, end=3, word=" there")])]), None

    cues = transcribe_chunks(Model(), np.zeros(10 * 16000, dtype=np.float32),
                             window_seconds=10, context_seconds=0)
    assert [cue.english for cue in cues] == ["hello", "there"]
