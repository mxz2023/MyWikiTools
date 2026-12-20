"""Titles are reserved when chosen, before any SRT file exists."""

from video_to_srt_cli.library import allocate_output_name


def test_different_videos_same_stem_get_different_titles(tmp_path, monkeypatch):
    monkeypatch.setenv("VIDEO_TO_SRT_CACHE", str(tmp_path / "cache"))
    library = tmp_path / "lib"
    first = tmp_path / "a" / "clip.mp4"
    second = tmp_path / "b" / "clip.mp4"
    first.parent.mkdir()
    second.parent.mkdir()
    first.write_bytes(b"aaa")
    second.write_bytes(b"bbb")

    first_title = allocate_output_name(library, first, {"sha256": "aaa", "size": 3})
    second_title = allocate_output_name(library, second, {"sha256": "bbb", "size": 3})

    assert first_title == "clip"
    assert second_title == "clip-2"


def test_same_content_reuses_the_first_title(tmp_path, monkeypatch):
    monkeypatch.setenv("VIDEO_TO_SRT_CACHE", str(tmp_path / "cache"))
    library = tmp_path / "lib"
    first = tmp_path / "a" / "clip.mp4"
    copy = tmp_path / "a" / "clip-copy.mp4"
    first.parent.mkdir()
    first.write_bytes(b"aaa")
    copy.write_bytes(b"aaa")
    fingerprint = {"sha256": "aaa", "size": 3}

    first_title = allocate_output_name(library, first, fingerprint)
    (library / "字幕").mkdir(parents=True, exist_ok=True)
    (library / "字幕" / f"{first_title}.medium.src-en.zh.srt").write_text(
        "1\n", encoding="utf-8"
    )
    second_title = allocate_output_name(library, copy, fingerprint)

    assert second_title == first_title
