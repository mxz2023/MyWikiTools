from pathlib import Path

import pytest

from video_to_srt_cli.cli import (
    VIDEO_EXTENSIONS, Cue, colorize, format_duration, format_srt, iter_videos,
    library_root, library_srt_path, merge_overlapping_srt, parse_translation,
    translate_with_agent, transcribe_chunks, segment_to_cues, subtitle_end,
    normalize_cues, video_fingerprint,
)


def test_duration_is_cyan_on_a_terminal(monkeypatch):
    import sys
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True)
    assert colorize("00:03:12") == "\033[1;36m00:03:12\033[0m"


def test_duration_stays_plain_without_a_terminal(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    assert colorize("00:03:12") == "00:03:12"


def test_format_duration_uses_hours_minutes_and_seconds():
    assert format_duration(0.4) == "00:00:00"
    assert format_duration(45) == "00:00:45"
    assert format_duration(192) == "00:03:12"
    assert format_duration(543) == "00:09:03"
    assert format_duration(3600) == "01:00:00"
    assert format_duration(3665) == "01:01:05"


def use_library(monkeypatch, tmp_path):
    library = tmp_path / "library"
    monkeypatch.setenv("VIDEO_TO_SRT_LIBRARY", str(library))
    monkeypatch.setenv("VIDEO_TO_SRT_CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr("video_to_srt_cli.cli.shutil.which", lambda name: "/usr/bin/true")
    return library


def test_library_output_paths_use_file_name_and_model(tmp_path):
    video = tmp_path / "偷情1.mp4"
    video.write_bytes(b"same-video")
    library = tmp_path / "library"
    assert library_srt_path(library, video, "medium", "zh") == (
        library / "字幕" / "偷情1.medium.src-en.zh.srt")
    assert library_srt_path(library, video, "medium", "en").name == "偷情1.medium.src-en.en.srt"
    assert library_srt_path(library, video, "medium", "both").name == "偷情1.medium.src-en.bilingual.srt"
    assert library_srt_path(library, video, "large", "both").name == "偷情1.large.src-en.bilingual.srt"
    assert library_srt_path(library, video, "large", "en").parent == library / "字幕"


def test_legacy_subtitle_without_source_mode_is_preserved(capsys, tmp_path, monkeypatch):
    import json
    from video_to_srt_cli.cli import main, output_names_path

    library = use_library(monkeypatch, tmp_path)
    video = tmp_path / "偷情1.mp4"
    video.write_bytes(b"video-bytes")
    folder = library / "偷情1" / "medium"
    folder.mkdir(parents=True)
    (folder / "bilingual.srt").write_text("old-subtitle", encoding="utf-8")
    fingerprint = video_fingerprint(video)
    output_names_path(fingerprint).parent.mkdir(parents=True, exist_ok=True)
    output_names_path(fingerprint).write_text(json.dumps({
        "version": 1, "dirs": {str(video.resolve()): "偷情1"},
    }), encoding="utf-8")

    untagged = library / "字幕" / "偷情1.medium.bilingual.srt"
    untagged.parent.mkdir()
    untagged.write_text("untagged-subtitle", encoding="utf-8")
    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe",
                        lambda *args, **kwargs: [Cue(0, 1, "heard again", "你好")])
    assert main([str(video), "--language", "both"]) == 0
    tagged = library / "字幕" / "偷情1.medium.src-en.bilingual.srt"
    assert "heard again" in tagged.read_text(encoding="utf-8")
    assert untagged.read_text(encoding="utf-8") == "untagged-subtitle"
    assert (folder / "bilingual.srt").read_text(encoding="utf-8") == "old-subtitle"


def test_duplicate_stem_appends_a_number(capsys, tmp_path, monkeypatch):
    import json
    from video_to_srt_cli.cli import main

    library = use_library(monkeypatch, tmp_path)
    first = tmp_path / "a" / "clip.mp4"
    second = tmp_path / "b" / "clip.mkv"
    first.parent.mkdir()
    second.parent.mkdir()
    first.write_bytes(b"first-video")
    second.write_bytes(b"second-video")
    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe",
                        lambda *args, **kwargs: [Cue(0, 1, "hello", "你好")])
    assert main([str(tmp_path), "--language", "en", "--workers", "1"]) == 0
    assert (library / "字幕" / "clip.medium.src-en.en.srt").is_file()
    assert (library / "字幕" / "clip-2.medium.src-en.en.srt").is_file()
    capsys.readouterr()
    assert main([str(second), "--language", "en", "--json-output"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "skipped"
    assert result["outputs"] == [str((library / "字幕" / "clip-2.medium.src-en.en.srt").resolve())]


def test_all_language_output_paths_are_distinct(tmp_path):
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"sample")
    library = tmp_path / "library"
    names = [library_srt_path(library, video, "medium", lang).name
             for lang in ("zh", "en", "both")]
    assert names == ["sample.medium.src-en.zh.srt", "sample.medium.src-en.en.srt", "sample.medium.src-en.bilingual.srt"]
    assert len(set(names)) == 3


def test_library_root_can_be_injected(tmp_path, monkeypatch):
    assert library_root(tmp_path / "explicit") == tmp_path / "explicit"
    monkeypatch.setenv("VIDEO_TO_SRT_LIBRARY", str(tmp_path / "from-env"))
    assert library_root() == tmp_path / "from-env"
    monkeypatch.delenv("VIDEO_TO_SRT_LIBRARY")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert library_root() == tmp_path / "MyResource"


def test_json_result_contains_output_paths_and_counts(capsys, tmp_path, monkeypatch):
    import json
    from video_to_srt_cli.cli import main

    library = use_library(monkeypatch, tmp_path)
    video = tmp_path / "clip.mp4"
    video.touch()
    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe", lambda *args, **kwargs: [Cue(0, 1, "hello", "你好")])
    code = main([str(video), "--language", "en", "--json-output"])
    assert code == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "success"
    assert result["outputs"] == [str(library_srt_path(library, video, "medium", "en").resolve())]
    assert result["cue_count"] == 1
    assert library_srt_path(library, video, "medium", "en").is_file()
    assert not list(library.rglob("*.json"))
    assert not (tmp_path / "clip.en.srt").exists()


def test_describe_emits_machine_readable_contract(capsys):
    import json
    from video_to_srt_cli.cli import main

    assert main(["--describe"]) == 0
    contract = json.loads(capsys.readouterr().out)
    assert contract["command"] == "video-to-srt"
    assert contract["aliases"] == ["vts"]
    assert contract["language_modes"]["zh"]["filename"] == "<stem>.<whisper-model>.src-<source-language>.zh.srt"
    assert contract["language_modes"]["both"]["filename"] == "<stem>.<whisper-model>.src-<source-language>.bilingual.srt"
    assert ".mkv" in contract["input"]["extensions"]
    assert contract["library"]["root"] == "~/MyResource"
    assert contract["cache"]["root"] == "~/.cache/video-to-srt"
    assert contract["checkpoint"]["identity"] == ["sha256", "size", "whisper_model", "source_language", "device"]
    assert contract["arguments"]["json_errors"]["flag"] == "--json-errors"
    assert contract["arguments"]["language"]["short_flag"] == "-l"
    assert contract["arguments"]["source_language"]["short_flag"] == "-L"
    assert contract["arguments"]["primary"]["short_flag"] == "-lp"
    assert contract["arguments"]["secondary"]["short_flag"] == "-ls"


def test_json_errors_reports_validation_error(capsys, tmp_path):
    import json
    from video_to_srt_cli.cli import main

    with pytest.raises(SystemExit) as exc:
        main([str(tmp_path / "missing.mp4"), "-e"])
    captured = capsys.readouterr()
    assert exc.value.code == 2
    assert json.loads(captured.err)["status"] == "error"
    assert captured.out == ""


def test_all_languages_rejects_single_output_override(capsys, tmp_path):
    import json
    from video_to_srt_cli.cli import main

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


def test_chinese_subtitle_can_be_simplified_or_traditional():
    cues = [Cue(0, 1, "hello", "當年被愛情沖昏了頭")]
    assert format_srt(cues, "zh").splitlines()[2] == "当年被爱情冲昏了头"
    assert format_srt(cues, "both").splitlines()[2] == "当年被爱情冲昏了头"
    assert format_srt(cues, "zht").splitlines()[2] == "當年被愛情沖昏了頭"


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
    from video_to_srt_cli.cli import translate_with_retry

    calls = []

    def fake_translate(lines, agent, directory, model=None):
        calls.append(lines)
        if len(lines) > 1:
            raise ValueError("翻译条目数量与英文字幕数量不一致")
        return [f"译:{lines[0]}"]

    monkeypatch.setattr("video_to_srt_cli.translate.translate_with_agent", fake_translate)
    assert translate_with_retry(["one", "two", "three", "four"], "codex", tmp_path,
                                batch_label="2") == ["译:one", "译:two", "译:three", "译:four"]
    assert calls == [["one", "two", "three", "four"], ["one", "two"], ["one"],
                     ["two"], ["three", "four"], ["three"], ["four"]]


def test_translation_single_item_error_identifies_batch_and_source(tmp_path, monkeypatch):
    from video_to_srt_cli.cli import translate_with_retry

    def fake_translate(*args, **kwargs):
        raise ValueError("JSON 输出无效")

    monkeypatch.setattr("video_to_srt_cli.translate.translate_with_agent", fake_translate)
    with pytest.raises(ValueError, match=r"批次 3.*英文原文：hello"):
        translate_with_retry(["hello"], "codex", tmp_path, batch_label="3")


def test_transcription_checkpoint_resumes_at_next_window(tmp_path):
    import json
    import numpy as np
    from types import SimpleNamespace
    from video_to_srt_cli.cli import transcribe_chunks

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


def test_word_alignment_failure_falls_back_to_sentence_times(capsys):
    import numpy as np
    from types import SimpleNamespace

    class Model:
        def __init__(self):
            self.word_timestamps = []

        def transcribe(self, audio, **kwargs):
            self.word_timestamps.append(kwargs["word_timestamps"])
            if kwargs["word_timestamps"]:
                def broken():
                    raise IndexError(
                        "boolean index did not match indexed array along axis 0")
                    yield
                return broken(), None
            return iter([SimpleNamespace(start=0.2, end=0.8, text=" hello", words=None)]), None

    model = Model()
    cues = transcribe_chunks(model, np.zeros(6 * 16000, dtype=np.float32),
                             window_seconds=6, context_seconds=0, rescue_vad=False)
    assert model.word_timestamps == [True, False]
    assert [cue.english for cue in cues] == ["hello"]
    assert "改为按整句时间继续" in capsys.readouterr().err


def test_codex_translation_uses_read_only_and_result_file(tmp_path, monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        result_file = Path(command[command.index("--output-last-message") + 1])
        result_file.write_text('{"translations":["你好"]}', encoding="utf-8")

    monkeypatch.setattr("video_to_srt_cli.translate.subprocess.run", fake_run)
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

    monkeypatch.setattr("video_to_srt_cli.translate.subprocess.run", fake_run)
    translate_with_agent(["Hello"], "codex", tmp_path, model="gpt-6-luna")
    assert captured[captured.index("--model") + 1] == "gpt-6-luna"


def test_cursor_translation_reads_final_result(tmp_path, monkeypatch):
    class Result:
        stdout = '{"type":"result","result":"{\\"translations\\":[\\"你好\\"]}"}'

    def fake_run(command, **kwargs):
        assert "--trust" in command
        assert "--mode=ask" in command
        return Result()

    monkeypatch.setattr("video_to_srt_cli.translate.subprocess.run", fake_run)
    assert translate_with_agent(["Hello"], "cursor", tmp_path) == ["你好"]


def test_stop_request_finishes_the_current_slice_only():
    from types import SimpleNamespace
    import numpy as np
    from video_to_srt_cli import cli
    from video_to_srt_cli.cli import StopRequested, transcribe_chunks

    class Model:
        calls = 0

        def transcribe(self, audio, **kwargs):
            self.calls += 1
            cli._STOP.set()
            return iter([SimpleNamespace(start=0, end=1, text="hello")]), None

    model = Model()
    try:
        transcribe_chunks(model, np.zeros(130 * 16000, dtype=np.float32),
                          window_seconds=60, context_seconds=0, rescue_vad=False)
    except StopRequested:
        stopped = True
    else:
        stopped = False
    finally:
        cli._STOP.clear()
    assert stopped
    assert model.calls == 1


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


def test_substring_text_within_point_six_seconds_stays_separate():
    cues = [Cue(1.0, 1.4, "no"), Cue(1.3, 1.8, "know")]
    result = normalize_cues(cues)
    assert [cue.english for cue in result] == ["no", "know"]


def test_same_text_ignoring_case_merges_within_point_six_seconds():
    cues = [Cue(1.0, 1.4, "Know"), Cue(1.3, 1.8, "know")]
    result = normalize_cues(cues)
    assert [cue.english for cue in result] == ["Know"]
    assert result[0].start == 1.0
    assert result[0].end == 1.8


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


def test_transcribe_uses_home_model_cache(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace

    from video_to_srt_cli import cli
    from video_to_srt_cli import transcribe as asr

    model_calls = []

    def load_model(*args, **kwargs):
        model_calls.append(kwargs)

    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=load_model))
    monkeypatch.setitem(sys.modules, "numpy", SimpleNamespace(fromfile=lambda *a, **kw: [], float32="float32"))
    monkeypatch.setattr(asr.subprocess, "run",
                        lambda *a, **kw: SimpleNamespace(check_returncode=lambda: None))
    monkeypatch.setattr(asr, "transcribe_chunks", lambda *a, **kw: [])

    cli.transcribe(tmp_path / "video.mp4", "medium", "cpu")

    assert model_calls[0].get("download_root") == str(tmp_path / "MyLLM" / "faster-whisper")


def test_iter_videos_includes_mkv_and_skips_non_video(tmp_path):
    (tmp_path / "movie.mkv").write_bytes(b"mkv")
    (tmp_path / "upper.MP4").write_bytes(b"mp4")
    (tmp_path / "notes.txt").write_text("not a video", encoding="utf-8")
    (tmp_path / "cover.jpg").write_bytes(b"jpg")
    nested = tmp_path / "season" / "disc"
    nested.mkdir(parents=True)
    (nested / "episode.m2ts").write_bytes(b"ts")
    (nested / "read.me").write_text("skip", encoding="utf-8")
    found = [path.relative_to(tmp_path).as_posix() for path in iter_videos(tmp_path)]
    assert found == ["movie.mkv", "season/disc/episode.m2ts", "upper.MP4"]
    assert VIDEO_EXTENSIONS == {
        ".mp4", ".mkv", ".mov", ".m4v", ".avi", ".webm",
        ".ts", ".m2ts", ".wmv", ".flv", ".mpg", ".mpeg",
    }


def test_identical_bytes_are_transcribed_once(capsys, tmp_path, monkeypatch):
    import json
    from video_to_srt_cli.cli import main

    library = use_library(monkeypatch, tmp_path)
    root = tmp_path / "videos"
    first = root / "a" / "one.mp4"
    second = root / "b" / "two.mkv"
    first.parent.mkdir(parents=True)
    second.parent.mkdir()
    payload = b"identical-video-bytes"
    first.write_bytes(payload)
    second.write_bytes(payload)
    (root / "b" / "ignore.txt").write_text("no", encoding="utf-8")
    calls = []

    def fake_transcribe(video, *args, **kwargs):
        calls.append(video)
        return [Cue(0, 1, "hello", "你好")]

    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe", fake_transcribe)
    assert main([str(root), "--language", "en", "--json-output"]) == 0
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    shared = library_srt_path(library, first, "medium", "en").resolve()
    assert [item["status"] for item in result["results"]] == ["success", "skipped"]
    assert result["results"][0]["outputs"] == [str(shared)]
    assert result["results"][1]["outputs"] == [str(shared)]
    assert "跳过识别" not in captured.err
    assert len(calls) == 1
    assert sorted(path.relative_to(library).as_posix() for path in library.rglob("*.srt")) == [
        "字幕/one.medium.src-en.en.srt"]
    assert not list(library.rglob("*.json"))
    assert not list(root.rglob("*.srt"))

    assert main([str(root), "--language", "en", "--json-output"]) == 0
    second_pass = capsys.readouterr()
    second_result = json.loads(second_pass.out)
    assert [item["status"] for item in second_result["results"]] == ["skipped", "skipped"]
    assert second_result["results"][1]["matched_source"] == str(first.resolve())
    assert "已转写，跳过" in second_pass.err
    assert "转写，开始" not in second_pass.err
    assert "转写完成，结束" not in second_pass.err
    assert calls == [first]


def test_renamed_video_keeps_one_subtitle(capsys, tmp_path, monkeypatch):
    from video_to_srt_cli.cli import main

    library = use_library(monkeypatch, tmp_path)
    video = tmp_path / "old.mp4"
    video.write_bytes(b"same-bytes")
    calls = []
    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe",
                        lambda *args, **kwargs: calls.append(1) or [Cue(0, 1, "hello", "你好")])
    assert main([str(video), "--language", "en"]) == 0
    renamed = tmp_path / "new.mp4"
    video.rename(renamed)
    assert main([str(renamed), "--language", "en"]) == 0
    assert (library / "字幕" / "old.medium.src-en.en.srt").is_file()
    assert not (library / "字幕" / "new.medium.src-en.en.srt").exists()
    assert calls == [1]
    assert "已转写，跳过" in capsys.readouterr().err


def test_missing_language_does_not_transcribe_again(capsys, tmp_path, monkeypatch):
    from video_to_srt_cli.cli import main

    library = use_library(monkeypatch, tmp_path)
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video-bytes")
    calls = []

    def fake_transcribe(video, model_name, device, *args, **kwargs):
        calls.append(device)
        return [Cue(0, 1, "hello", "")]

    def fake_translate(cues, *args, **kwargs):
        for cue in cues:
            cue.chinese = "你好"

    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe", fake_transcribe)
    monkeypatch.setattr("video_to_srt_cli.capabilities.translate_cues", fake_translate)
    assert main([str(video), "--language", "en", "--device", "cpu"]) == 0
    assert main([str(video), "--language", "zh", "--device", "cuda"]) == 0
    assert calls == ["cpu"]
    chinese = library_srt_path(library, video, "medium", "zh").read_text(encoding="utf-8")
    assert "你好" in chinese
    english = library_srt_path(library, video, "medium", "en").read_text(encoding="utf-8")
    assert "hello" in english


def test_directory_rejects_output_flag(capsys, tmp_path):
    import json
    from video_to_srt_cli.cli import main

    folder = tmp_path / "videos"
    folder.mkdir()
    (folder / "clip.mp4").write_bytes(b"video")
    with pytest.raises(SystemExit) as exc:
        main([str(folder), "-o", str(tmp_path / "out.srt"), "-e"])
    assert exc.value.code == 2
    assert "不能使用 --output" in json.loads(capsys.readouterr().err)["error"]


def test_custom_output_is_recorded_and_later_copy_skips(capsys, tmp_path, monkeypatch):
    from video_to_srt_cli.cli import main

    library = use_library(monkeypatch, tmp_path)
    video = tmp_path / "original.mp4"
    copy = tmp_path / "elsewhere" / "copy.mkv"
    video.write_bytes(b"same-bytes")
    copy.parent.mkdir()
    copy.write_bytes(b"same-bytes")
    custom = tmp_path / "out" / "custom.srt"
    calls = []

    def fake_transcribe(video, *args, **kwargs):
        calls.append(video)
        return [Cue(0, 1, "hello", "你好")]

    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe", fake_transcribe)
    assert main([str(video), "--language", "en", "-o", str(custom)]) == 0
    assert custom.is_file()
    assert library_srt_path(library, video, "medium", "en").is_file()
    assert main([str(copy), "--language", "en"]) == 0
    captured = capsys.readouterr()
    assert len(calls) == 1
    assert "已转写，跳过" in captured.err
    assert not (library / "copy").exists()
    assert library_srt_path(library, video, "medium", "en").is_file()
    assert not list(library.rglob("*.json"))


def test_skipped_video_copies_existing_subtitle_to_output(tmp_path, monkeypatch):
    from video_to_srt_cli.cli import main

    library = use_library(monkeypatch, tmp_path)
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"same-bytes")
    calls = []

    def fake_transcribe(video, *args, **kwargs):
        calls.append(video)
        return [Cue(0, 1, "hello", "你好")]

    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe", fake_transcribe)
    assert main([str(video), "--language", "en"]) == 0
    library_srt = library_srt_path(library, video, "medium", "en")
    custom = tmp_path / "out" / "custom.srt"
    assert main([str(video), "--language", "en", "-o", str(custom)]) == 0
    assert calls == [video]
    assert custom.read_text(encoding="utf-8") == library_srt.read_text(encoding="utf-8")


def test_skipped_video_refuses_existing_output_without_force(capsys, tmp_path, monkeypatch):
    import json
    from video_to_srt_cli.cli import main

    library = use_library(monkeypatch, tmp_path)
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"same-bytes")

    def fake_transcribe(video, *args, **kwargs):
        return [Cue(0, 1, "hello", "你好")]

    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe", fake_transcribe)
    assert main([str(video), "--language", "en"]) == 0
    capsys.readouterr()
    custom = tmp_path / "out" / "custom.srt"
    custom.parent.mkdir()
    custom.write_text("keep me", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        main([str(video), "--language", "en", "-o", str(custom), "-e"])
    assert exc.value.code == 2
    assert custom.read_text(encoding="utf-8") == "keep me"
    assert "输出已存在" in json.loads(capsys.readouterr().err)["error"]
    assert library_srt_path(library, video, "medium", "en").is_file()


def test_different_whisper_model_keeps_its_own_directory(tmp_path, monkeypatch):
    from video_to_srt_cli.cli import main

    library = use_library(monkeypatch, tmp_path)
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video-bytes")
    calls = []

    def fake_transcribe(video, model_name, *args, **kwargs):
        calls.append(model_name)
        return [Cue(0, 1, model_name, "你好")]

    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe", fake_transcribe)
    assert main([str(video), "--language", "en", "--whisper-model", "medium"]) == 0
    assert main([str(video), "--language", "en", "--whisper-model", "large"]) == 0
    assert calls == ["medium", "large"]
    assert "medium" in library_srt_path(library, video, "medium", "en").read_text(encoding="utf-8")
    assert "large" in library_srt_path(library, video, "large", "en").read_text(encoding="utf-8")


def test_completed_output_skips_when_device_changes(tmp_path, monkeypatch):
    import json
    from video_to_srt_cli.cli import cache_item_dir, checkpoint_path, main

    use_library(monkeypatch, tmp_path)
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video-bytes")
    calls = []

    def fake_transcribe(video, model_name, device, *args, **kwargs):
        calls.append(device)
        return [Cue(0, 1, "hello", "你好")]

    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe", fake_transcribe)
    assert main([str(video), "--language", "en", "--device", "cpu"]) == 0
    fingerprint = video_fingerprint(video)
    item = cache_item_dir(fingerprint, "medium")
    checkpoint_path(item).write_text(json.dumps({
        "version": 1,
        "identity": {"sha256": fingerprint["sha256"], "size": video.stat().st_size,
                     "whisper_model": "medium", "device": "cuda"},
        "cues": [], "next_chunk": 1, "transcription_complete": False,
    }), encoding="utf-8")
    assert main([str(video), "--language", "en", "--device", "auto"]) == 0
    assert calls == ["cpu"]


def test_in_progress_checkpoint_rejects_different_device(capsys, tmp_path, monkeypatch):
    import json
    from video_to_srt_cli.cli import cache_item_dir, checkpoint_path, load_checkpoint, main

    use_library(monkeypatch, tmp_path)
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video-bytes")
    fingerprint = video_fingerprint(video)
    item = cache_item_dir(fingerprint, "medium")
    item.mkdir(parents=True)
    saved = load_checkpoint(checkpoint_path(item), video, "medium", "cpu", fingerprint=fingerprint)
    saved["identity"]["device"] = "cpu"
    checkpoint_path(item).write_text(json.dumps(saved), encoding="utf-8")
    code = main([str(video), "--language", "en", "--device", "auto"])
    assert code == 1
    assert "不匹配" in capsys.readouterr().err


def test_directory_continues_after_one_failure(capsys, tmp_path, monkeypatch):
    import json
    from video_to_srt_cli.cli import main

    use_library(monkeypatch, tmp_path)
    root = tmp_path / "videos"
    bad = root / "a-bad.mkv"
    good = root / "z-good.mp4"
    bad.parent.mkdir()
    bad.write_bytes(b"bad")
    good.write_bytes(b"good")
    (root / "notes.txt").write_text("skip", encoding="utf-8")

    def fake_transcribe(video, *args, **kwargs):
        if video.name.startswith("a-bad"):
            raise ValueError("识别失败")
        return [Cue(0, 1, "hello", "你好")]

    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe", fake_transcribe)
    code = main([str(root), "--language", "en", "--json-output"])
    assert code == 1
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "error"
    statuses = {Path(item["video"]).name: item["status"] for item in result["results"]}
    assert statuses == {"a-bad.mkv": "error", "z-good.mp4": "success"}


def test_directory_transcribes_different_files_together(capsys, tmp_path, monkeypatch):
    import threading
    import time
    from video_to_srt_cli.cli import main

    use_library(monkeypatch, tmp_path)
    root = tmp_path / "videos"
    root.mkdir()
    for name in ("a.mp4", "b.mp4"):
        (root / name).write_bytes(name.encode())
    state = {"active": 0, "peak": 0}
    lock = threading.Lock()

    def fake_transcribe(video, *args, **kwargs):
        from video_to_srt_cli.cli import progress
        progress("已转写 60/120 秒")
        with lock:
            state["active"] += 1
            state["peak"] = max(state["peak"], state["active"])
        time.sleep(0.3)
        with lock:
            state["active"] -= 1
        return [Cue(0, 1, "hello", "你好")]

    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe", fake_transcribe)
    assert main([str(root), "--language", "en", "--workers", "2"]) == 0
    captured = capsys.readouterr()
    assert state["peak"] == 2
    assert "同时转写 2 个视频" in captured.err
    assert "a.mp4 已转写 60/120 秒" in captured.err
    assert "b.mp4 已转写 60/120 秒" in captured.err
    assert "a.mp4 转写，开始 " in captured.err
    assert "b.mp4 转写，开始 " in captured.err
    assert "a.mp4 转写完成，结束 " in captured.err
    assert "b.mp4 转写完成，结束 " in captured.err
    assert "，用时 00:00:" in captured.err


def test_immediate_stop_releases_the_semaphore(monkeypatch, capsys):
    import multiprocessing.util as mp_util
    from multiprocessing import RLock
    from video_to_srt_cli import interrupt

    RLock()

    def fake_exit(code):
        raise SystemExit(code)

    monkeypatch.setattr(interrupt.os, "_exit", fake_exit)
    interrupt._EXITING = False
    try:
        with pytest.raises(SystemExit) as caught:
            interrupt._finish_immediately(130)
        assert caught.value.code == 130
        captured = capsys.readouterr()
        assert "leaked semaphore" not in captured.err
        assert "已主动终止" in captured.err
        assert "Traceback" not in captured.err
    finally:
        mp_util._exiting = False
        interrupt._EXITING = False


def test_immediate_stop_leaves_running_threads_alone(monkeypatch):
    import threading
    import multiprocessing.util as mp_util
    from video_to_srt_cli import interrupt

    started = threading.Event()
    release = threading.Event()

    def worker():
        started.set()
        release.wait(2)

    thread = threading.Thread(target=worker)
    thread.start()
    assert started.wait(1)

    def fake_exit(code):
        raise SystemExit(code)

    monkeypatch.setattr(interrupt.os, "_exit", fake_exit)
    interrupt._EXITING = False
    try:
        with pytest.raises(SystemExit) as caught:
            interrupt._finish_immediately(130)
        assert caught.value.code == 130
        assert thread.is_alive()
    finally:
        release.set()
        thread.join()
        mp_util._exiting = False
        interrupt._EXITING = False


def test_parallel_ctrl_c_stops_without_traceback(capsys, tmp_path, monkeypatch):
    import json
    import signal
    import threading
    import time
    from video_to_srt_cli import cli
    from video_to_srt_cli.cli import main

    use_library(monkeypatch, tmp_path)
    root = tmp_path / "videos"
    root.mkdir()
    for name in ("a.mp4", "b.mp4", "c.mp4"):
        (root / name).write_bytes(name.encode())
    seen = []
    once = threading.Lock()
    asked = {"done": False}

    def fake_transcribe(video, *args, **kwargs):
        seen.append(video.name)
        with once:
            if not asked["done"]:
                asked["done"] = True
                cli._handle_sigint(signal.SIGINT, None)
        time.sleep(0.2)
        return [Cue(0, 1, "hello", "你好")]

    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe", fake_transcribe)
    code = main([str(root), "--language", "en", "--workers", "2", "--json-output", "--json-errors"])
    assert code == 130
    assert "c.mp4" not in seen
    captured = capsys.readouterr()
    assert "Traceback" not in captured.err
    assert "Exception ignored" not in captured.err
    payload = json.loads(captured.err.strip().splitlines()[-1])
    assert payload["status"] == "interrupted"
    assert "已主动终止" in payload["error"]
    assert [item["status"] for item in payload["results"]] == []


def test_ctrl_c_during_translation_is_not_a_failure(capsys, tmp_path, monkeypatch):
    import signal
    import subprocess
    from video_to_srt_cli.cli import main

    use_library(monkeypatch, tmp_path)
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video-bytes")
    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe",
                        lambda *args, **kwargs: [Cue(0, 1, "hello", "")])

    def stopped_translator(command, **kwargs):
        return subprocess.CompletedProcess(command, -signal.SIGINT)

    monkeypatch.setattr("video_to_srt_cli.translate.subprocess.run", stopped_translator)
    code = main([str(video), "--language", "zh", "--workers", "1"])
    assert code == 130
    captured = capsys.readouterr()
    assert "生成失败" not in captured.err
    assert "Traceback" not in captured.err
    assert "已主动终止" in captured.err
    assert str(video) in captured.err


def test_ctrl_c_while_hashing_has_no_traceback(capsys, tmp_path, monkeypatch):
    import json
    from video_to_srt_cli.cli import main

    use_library(monkeypatch, tmp_path)
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video-bytes")

    def interrupted_hash(path):
        raise KeyboardInterrupt

    monkeypatch.setattr("video_to_srt_cli.pipeline.video_fingerprint", interrupted_hash)
    code = main([str(video), "--language", "en", "--json-output", "--json-errors"])
    assert code == 130
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Traceback" not in captured.err
    payload = json.loads(captured.err.strip().splitlines()[-1])
    assert payload["status"] == "interrupted"
    assert payload["video"].endswith("clip.mp4")
    assert "已主动终止" in payload["error"]


def test_ctrl_c_stops_without_traceback(capsys, tmp_path, monkeypatch):
    import json
    from video_to_srt_cli.cli import main

    use_library(monkeypatch, tmp_path)
    root = tmp_path / "videos"
    root.mkdir()
    for name in ("a.mp4", "b.mp4", "c.mp4"):
        (root / name).write_bytes(name.encode())
    seen = []

    def fake_transcribe(video, *args, **kwargs):
        seen.append(video.name)
        if video.name == "b.mp4":
            raise KeyboardInterrupt
        return [Cue(0, 1, "hello", "你好")]

    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe", fake_transcribe)
    code = main([str(root), "--language", "en", "--workers", "1", "--json-output", "--json-errors"])
    assert code == 130
    assert seen == ["a.mp4", "b.mp4"]
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Traceback" not in captured.err
    payload = json.loads(captured.err.strip().splitlines()[-1])
    assert payload["status"] == "interrupted"
    assert payload["video"].endswith("b.mp4")
    assert "已主动终止" in payload["error"]
    assert [item["status"] for item in payload["results"]] == ["success"]


def test_single_file_is_not_rejected_by_extension(tmp_path, monkeypatch):
    from video_to_srt_cli.cli import main

    use_library(monkeypatch, tmp_path)
    video = tmp_path / "clip.bin"
    video.write_bytes(b"not-a-known-extension")
    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe",
                        lambda *args, **kwargs: [Cue(0, 1, "hello", "你好")])
    assert main([str(video), "--language", "en"]) == 0


def test_subtitle_targets_follow_registered_formats():
    from video_to_srt_cli.capabilities import translation_targets
    assert translation_targets("en", ["en"]) == []
    assert translation_targets("en", ["zh", "both"]) == ["zh"]


def test_saved_english_cue_keeps_the_old_fields():
    from video_to_srt_cli.cues import cue_from_dict, cue_to_dict
    saved = cue_to_dict(Cue(0, 1, "hello", "你好"))
    assert saved == {"start": 0, "end": 1, "english": "hello", "chinese": "你好"}
    assert cue_from_dict(saved).line("zh") == "你好"


def test_a_named_language_is_heard_as_that_language_only(capsys, tmp_path):
    import json
    from video_to_srt_cli.cli import main

    with pytest.raises(SystemExit) as rejected:
        main([str(tmp_path / "clip.mp4"), "--source-language", "xx", "-e"])
    assert rejected.value.code == 2
    capsys.readouterr()
    with pytest.raises(SystemExit) as missing:
        main([str(tmp_path / "clip.mp4"), "--source-language", "ja", "-e"])
    assert missing.value.code == 2
    assert "路径不存在" in json.loads(capsys.readouterr().err)["error"]


def _heard_lines():
    from video_to_srt_cli.cues import Cue
    first = Cue(0, 1, "", source_language="zh")
    first.set_line("zh", "你好")
    second = Cue(1, 2, "hello", source_language="en")
    third = Cue(2, 3, "", source_language="zh")
    third.set_line("zh", "谢谢")
    return [first, second, third]


def test_mixed_lines_fill_only_the_chosen_languages(monkeypatch):
    from types import SimpleNamespace
    from video_to_srt_cli.capabilities import run_translations
    from video_to_srt_cli.srt import format_srt

    def fake_to_chinese(cues, *args, **kwargs):
        for cue in cues:
            cue.chinese = {"hello": "你好"}.get(cue.english, cue.chinese)

    def fake_to_english(lines, *args, **kwargs):
        return [{"你好": "Hello", "谢谢": "Thank you"}[line] for line in lines]

    monkeypatch.setattr("video_to_srt_cli.capabilities.translate_cues", fake_to_chinese)
    monkeypatch.setattr("video_to_srt_cli.capabilities.translate_with_retry", fake_to_english)
    args = SimpleNamespace(translator="codex", batch_size=20, api_url=None,
                           api_model=None, codex_model=None)

    chinese = _heard_lines()
    run_translations("multi", ["zh"], chinese, args, None, None)
    assert [cue.line("zh") for cue in chinese] == ["你好", "你好", "谢谢"]
    assert chinese[0].line("en") == ""
    assert chinese[1].line("en") == "hello"

    english = _heard_lines()
    run_translations("multi", ["en"], english, args, None, None)
    assert [cue.line("en") for cue in english] == ["Hello", "hello", "Thank you"]
    assert english[0].line("zh") == "你好"

    both = _heard_lines()
    run_translations("multi", ["zh", "en"], both, args, None, None)
    assert format_srt(both, "both").splitlines()[2:4] == ["你好", "Hello"]


def test_bilingual_subtitles_need_one_primary_and_one_secondary():
    from video_to_srt_cli.capabilities import (
        SUBTITLES, SubtitleFormat, SubtitleLine, register_subtitle, resolve_outputs,
    )
    assert resolve_outputs("en", None, None, False) == ["en"]
    assert resolve_outputs("both", None, None, False) == ["both"]
    assert resolve_outputs("both", "zh", "en", False) == ["both"]
    try:
        assert resolve_outputs("both", "en", "zh", False) == ["en+zh"]
        with pytest.raises(ValueError, match="必须同时选择"):
            resolve_outputs("both", "zh", None, False)
        with pytest.raises(ValueError, match="不能一起选"):
            resolve_outputs("zh", "en", "zh", False)
        with pytest.raises(ValueError, match="只能显示"):
            register_subtitle(SubtitleFormat(
                "tri", "tri.srt", "three lines",
                (SubtitleLine("zh", True, 55), SubtitleLine("en", False, 90),
                 SubtitleLine("zh", True, 55)),
            ))
    finally:
        SUBTITLES.pop("en+zh", None)


def test_short_flags_select_source_and_bilingual_lines(capsys, tmp_path):
    import json
    from video_to_srt_cli.cli import main

    with pytest.raises(SystemExit) as exc:
        main([str(tmp_path / "clip.mp4"), "-L", "zh", "-lp", "zht", "-ls", "en", "-e"])
    assert exc.value.code == 2
    assert "路径不存在" in json.loads(capsys.readouterr().err)["error"]


def test_primary_without_secondary_is_an_argument_error(capsys, tmp_path):
    import json
    from video_to_srt_cli.cli import main
    video = tmp_path / "clip.mp4"
    video.touch()
    with pytest.raises(SystemExit) as exc:
        main([str(video), "--primary", "zh", "-e"])
    assert exc.value.code == 2
    assert "必须同时选择" in json.loads(capsys.readouterr().err)["error"]


def test_mixed_hearing_never_picks_a_third_language():
    from video_to_srt_cli.transcribe import _mixed_language

    assert _mixed_language("fr", [("fr", 0.8), ("zh", 0.15), ("en", 0.05)]) == "zh"
    assert _mixed_language("ko", [("ko", 0.7), ("en", 0.2), ("zh", 0.1)]) == "en"
    assert _mixed_language("en", []) == "en"


def test_mixed_window_hears_each_span(monkeypatch):
    from types import SimpleNamespace
    import numpy as np
    from video_to_srt_cli.transcribe import _mixed_core_cues

    monkeypatch.setattr("video_to_srt_cli.transcribe._speech_spans",
                        lambda window, sample_rate: [
                            {"start": 0, "end": 8000},
                            {"start": 8000, "end": 16000},
                        ])
    seen = []

    class Model:
        def detect_language(self, piece):
            seen.append(len(piece))
            return ("zh" if len(seen) == 1 else "en", 0.9, {})

        def transcribe(self, audio, **kwargs):
            text = "你好" if kwargs["language"] == "zh" else "hello"
            segment = SimpleNamespace(start=0.0, end=0.4, text=text, words=None)
            return [segment], None

    cues = _mixed_core_cues(Model(), np.zeros(16000, dtype=np.float32), 0, 1, 16000)
    assert [cue.source_language for cue in cues] == ["zh", "en"]
    assert cues[0].line("zh") == "你好"
    assert cues[1].english == "hello"


def test_unregistered_heard_language_still_translates_into_chinese(monkeypatch):
    from types import SimpleNamespace
    from video_to_srt_cli.capabilities import run_translations
    from video_to_srt_cli.cues import Cue

    cue = Cue(0, 1, "", source_language="fr")
    cue.set_line("fr", "Bonjour")
    seen = {}

    def fake(lines, translator, directory, **kwargs):
        seen.update(kwargs)
        return ["你好"]

    monkeypatch.setattr("video_to_srt_cli.capabilities.translate_with_retry", fake)
    args = SimpleNamespace(translator="codex", batch_size=20, api_url=None,
                           api_model=None, codex_model=None)
    run_translations("multi", ["zh"], [cue], args, None, None)
    assert cue.line("zh") == "你好"
    assert seen["source_label"] == "法语"
    assert seen["target_label"] == "简体中文"


def test_a_new_output_language_still_needs_registration():
    from types import SimpleNamespace
    from video_to_srt_cli.capabilities import run_translations
    from video_to_srt_cli.cues import Cue

    args = SimpleNamespace(translator="codex", batch_size=20, api_url=None,
                           api_model=None, codex_model=None)
    with pytest.raises(ValueError, match="还没有从 en 译成 ja"):
        run_translations("multi", ["ja"], [Cue(0, 1, "hello")], args, None, None)


def test_switching_source_mode_retranscribes_without_overwriting(capsys, tmp_path, monkeypatch):
    import json
    from video_to_srt_cli.cli import main

    use_library(monkeypatch, tmp_path)
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"identical-video-bytes")
    calls = []

    def fake_transcribe(*args, language, **kwargs):
        calls.append(language)
        return [Cue(0, 1, f"heard-{language}", "你好")]

    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe", fake_transcribe)

    def run(mode):
        assert main([str(video), "--source-language", mode, "--language", "both", "--json-output"]) == 0
        return json.loads(capsys.readouterr().out)

    first = run("en")
    second = run("multi")
    assert [first["status"], second["status"]] == ["success", "success"]
    en_path, multi_path = (Path(result["outputs"][0]) for result in (first, second))
    assert en_path != multi_path
    assert "heard-en" in en_path.read_text(encoding="utf-8")
    assert "heard-multi" in multi_path.read_text(encoding="utf-8")
    assert run("multi")["status"] == "skipped"
    assert run("en")["status"] == "skipped"
    assert calls == ["en", "multi"]


def test_different_source_mode_does_not_consume_or_remove_checkpoint(tmp_path, monkeypatch):
    from video_to_srt_cli.cli import cache_item_dir, checkpoint_path, load_checkpoint, main
    from video_to_srt_cli.store import atomic_write_json

    use_library(monkeypatch, tmp_path)
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"video-bytes")
    fingerprint = video_fingerprint(video)
    english_checkpoint = checkpoint_path(cache_item_dir(fingerprint, "medium", "en"))
    saved = load_checkpoint(english_checkpoint, video, "medium", "cpu", fingerprint=fingerprint)
    saved["next_chunk"] = 1
    atomic_write_json(english_checkpoint, saved)
    calls = []

    def fake_transcribe(*args, language, checkpoint, **kwargs):
        calls.append((language, checkpoint["next_chunk"]))
        return [Cue(0, 1, "hello", "你好")]

    monkeypatch.setattr("video_to_srt_cli.pipeline.transcribe", fake_transcribe)
    assert main([str(video), "--source-language", "multi", "--language", "both", "--device", "cpu"]) == 0
    assert english_checkpoint.is_file()
    assert main([str(video), "--source-language", "en", "--language", "both", "--device", "cpu"]) == 0
    assert calls == [("multi", 0), ("en", 1)]
