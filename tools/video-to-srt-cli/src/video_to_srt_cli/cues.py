"""One spoken line.

english and chinese keep the original English-to-Chinese files readable.
Any further language is stored by its code and does not change those files.
"""
from dataclasses import dataclass, field

@dataclass
class Cue:
    start: float
    end: float
    english: str
    chinese: str = ""
    source_language: str = "en"
    extra: dict = field(default_factory=dict)

    def line(self, language: str) -> str:
        if language == "en":
            return self.english
        if language == "zh":
            return self.chinese
        return str(self.extra.get(language, ""))

    def set_line(self, language: str, text: str) -> None:
        if language == "en":
            self.english = text
        elif language == "zh":
            self.chinese = text
        else:
            self.extra[language] = text


class OutputExistsError(ValueError):
    """Raised when a single-file -o path already exists and --force was not given."""

def subtitle_end(cue: Cue, minimum: float = 2.5, maximum: float = 7.0) -> float:
    return cue.start + min(maximum, max(minimum, cue.end - cue.start))

def cue_to_dict(cue: Cue) -> dict:
    data = {"start": cue.start, "end": cue.end, "english": cue.english,
            "chinese": cue.chinese}
    if cue.source_language != "en":
        data["source_language"] = cue.source_language
    if cue.extra:
        data["lines"] = dict(cue.extra)
    return data


def cue_from_dict(value: dict) -> Cue:
    cue = Cue(float(value["start"]), float(value["end"]),
              str(value["english"]), str(value.get("chinese", "")))
    cue.source_language = str(value.get("source_language", "en"))
    for language, text in (value.get("lines") or {}).items():
        cue.set_line(str(language), str(text))
    return cue


def segment_to_cues(segment, offset: float, source_language: str = "en") -> list[Cue]:
    words = getattr(segment, "words", None)
    if not words:
        return [_cue_from_heard(offset + segment.start, offset + segment.end,
                                segment.text.strip(), source_language)]
    groups = []
    current = []
    for word in words:
        if current and (word.start - current[-1].end > 0.8
                        or word.end - current[0].start > 7):
            groups.append(current)
            current = []
        current.append(word)
    if current:
        groups.append(current)
    return [_cue_from_heard(offset + group[0].start, offset + group[-1].end + 0.4,
                            "".join(word.word for word in group).strip(), source_language)
            for group in groups]


def _cue_from_heard(start: float, end: float, text: str, source_language: str) -> Cue:
    cue = Cue(start, end, text if source_language == "en" else "")
    cue.source_language = source_language
    if source_language != "en":
        cue.set_line(source_language, text)
    return cue


def _heard(cue: Cue) -> str:
    return cue.line(cue.source_language)


def normalize_cues(cues: list[Cue]) -> list[Cue]:
    cues.sort(key=lambda cue: cue.start)
    merged = []
    for cue in cues:
        if merged and cue.start < subtitle_end(merged[-1]):
            previous = merged[-1]
            heard = _heard(cue)
            previous_heard = _heard(previous)
            same_text = (heard.casefold() in previous_heard.casefold()
                         or previous_heard.casefold() in heard.casefold())
            close_start = cue.start - previous.start <= 0.6
            if same_text and close_start:
                if len(heard) > len(previous_heard):
                    cue.start = previous.start
                    merged[-1] = cue
                else:
                    previous.end = max(previous.end, cue.end)
                continue
            previous.end = max(previous.start + 0.3, cue.start)
        merged.append(cue)
    return merged
