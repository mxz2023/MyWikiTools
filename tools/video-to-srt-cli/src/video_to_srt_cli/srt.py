"""SRT text: timing, bilingual layout, and overlapping-cue cleanup."""
import re
import tempfile
from pathlib import Path

from .capabilities import subtitle_format
from .chinese import render_chinese
from .cues import Cue, subtitle_end
from .progress import progress

def timestamp(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, remaining = divmod(milliseconds, 3600000)
    minutes, remaining = divmod(remaining, 60000)
    seconds, milliseconds = divmod(remaining, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}"


def format_srt(cues: list[Cue], language: str = "both") -> str:
    fmt = subtitle_format(language)
    blocks = []
    for number, cue in enumerate(cues, 1):
        body = "\n".join(
            render_chinese(cue.line(slot.language), slot.script) for slot in fmt.lines
        )
        if len(fmt.lines) == 1 and fmt.lines[0].chinese_join:
            body += "\n"
        blocks.append(
            f"{number}\n{timestamp(cue.start)} --> {timestamp(subtitle_end(cue))}\n{body}"
        )
    return "\n\n".join(blocks) + "\n"

def parse_timestamp(value: str) -> float:
    match = re.fullmatch(r"(\d{2}):(\d{2}):(\d{2}),(\d{3})", value)
    if match is None:
        raise ValueError(f"无效的 SRT 时间码：{value}")
    hours, minutes, seconds, milliseconds = map(int, match.groups())
    return hours * 3600 + minutes * 60 + seconds + milliseconds / 1000


def join_subtitle_fragments(fragments: list[str], chinese: bool) -> str:
    parts = [fragment.strip() for fragment in fragments if fragment.strip()]
    if not parts:
        return ""
    result = parts[0]
    for part in parts[1:]:
        if chinese:
            separator = "" if result.endswith(tuple("。！？!?；;，,、…：:")) else "，"
        else:
            separator = " " if result.endswith(tuple(".!?;,:…")) else ", "
        result += separator + part
    return result


def merge_overlapping_srt(content: str, language: str) -> tuple[str, int]:
    """Merge overlapping SRT entries into one display block per language."""
    fmt = subtitle_format(language)
    expected_lines = len(fmt.lines)
    max_duration = 7.0
    max_line_lengths = [slot.max_chars for slot in fmt.lines]
    chinese_lines = [slot.chinese_join for slot in fmt.lines]
    entries = []
    for block in re.split(r"\n\s*\n", content.strip()):
        lines = block.splitlines()
        if len(lines) != expected_lines + 2 or not lines[0].isdigit():
            raise ValueError("SRT 条目格式无效")
        times = lines[1].split(" --> ")
        if len(times) != 2:
            raise ValueError("SRT 时间段格式无效")
        start, end = (parse_timestamp(value) for value in times)
        if end <= start:
            raise ValueError("SRT 时间段结束时间必须晚于开始时间")
        entries.append((start, end, [line.strip() for line in lines[2:]]))
    entries.sort(key=lambda entry: entry[0])
    merged = []
    for start, end, lines in entries:
        if merged and start < merged[-1][1]:
            previous = merged[-1]
            combined = [group + ([] if line in group else [line])
                        for group, line in zip(previous[2], lines)]
            too_long = (max(previous[1], end) - previous[0] > max_duration
                        or any(len(join_subtitle_fragments(group, chinese)) > limit
                               for group, chinese, limit in zip(combined, chinese_lines,
                                                                max_line_lengths)))
            if too_long and start > previous[0] + 0.1:
                previous[1] = start
            else:
                previous[1] = max(previous[1], end)
                previous[2] = combined
                continue
        merged.append([start, end, [[line] for line in lines]])
    rendered = []
    for number, (start, end, line_groups) in enumerate(merged, 1):
        text_lines = [join_subtitle_fragments(group, chinese)
                      for group, chinese in zip(line_groups, chinese_lines)]
        rendered.append(f"{number}\n{timestamp(start)} --> {timestamp(end)}\n"
                        + "\n".join(text_lines))
    return "\n\n".join(rendered) + "\n", len(entries) - len(merged)

def write_srt_file(destination: Path, cues: list[Cue], language: str) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=destination.parent,
                                     suffix=".srt", delete=False) as temporary:
        temporary.write(format_srt(cues, language))
        temporary_path = Path(temporary.name)
    checked_srt, overlap_count = merge_overlapping_srt(
        temporary_path.read_text(encoding="utf-8"), language)
    if overlap_count:
        temporary_path.write_text(checked_srt, encoding="utf-8")
    progress(f"已检查 {language} 字幕时间段，合并 {overlap_count} 处重叠。")
    temporary_path.replace(destination)
