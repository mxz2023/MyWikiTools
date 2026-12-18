import pytest

from audio_cut.errors import ToolError
from audio_cut.span import format_seconds, parse_time, resolve_span


def test_parse_seconds_clock_and_words():
    assert parse_time("90") == 90
    assert parse_time("12.5s") == 12.5
    assert parse_time("1:30") == 90
    assert parse_time("1:02:03.5") == 3723.5
    assert parse_time("1:02:03,5") == 3723.5
    assert parse_time("1m30s") == 90
    assert parse_time("1h2m3s") == 3723


def test_parse_rejects_bad_clock():
    with pytest.raises(ToolError):
        parse_time("1:02:60")
    with pytest.raises(ToolError):
        parse_time("-1")
    with pytest.raises(ToolError):
        parse_time("later")


def test_resolve_end_or_duration():
    assert resolve_span("1:00", "2:30", None) == (60, 90)
    assert resolve_span("12.5", None, "8") == (12.5, 8)


def test_resolve_requires_one_end():
    with pytest.raises(ToolError, match="只能指定一个"):
        resolve_span("0", "10", "5")
    with pytest.raises(ToolError, match="请指定终点"):
        resolve_span("0", None, None)
    with pytest.raises(ToolError, match="晚于起点"):
        resolve_span("10", "10", None)


def test_format_seconds_trims_zeros():
    assert format_seconds(90) == "90"
    assert format_seconds(12.5) == "12.5"
    assert format_seconds(1.25) == "1.25"
