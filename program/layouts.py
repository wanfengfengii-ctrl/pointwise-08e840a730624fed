from bisect import bisect_left
from dataclasses import dataclass

from program.beats import inclusive_length, validate_range


@dataclass(frozen=True)
class CueSpan:
    name: str
    first: int
    last: int
    start_position: int
    end_position: int


@dataclass(frozen=True)
class ClipLayout:
    clip: str
    revision: str
    length: int
    spans: tuple[CueSpan, ...]


@dataclass(frozen=True)
class BeatSource:
    position: int
    section: str
    source_beat: int


def compile_layout(clip, revision, total, ranges):
    if not isinstance(ranges, list) or not ranges:
        raise ValueError('the clip must have at least one range')
    spans = []
    position = 1
    for raw in ranges:
        beat_range = validate_range(raw, total)
        end = position + inclusive_length(beat_range) - 1
        spans.append(CueSpan(beat_range.name, beat_range.first, beat_range.last, position, end))
        position = end + 1
    return ClipLayout(clip, revision, position - 1, tuple(spans))


def source_at(layout, position):
    if not 1 <= position <= layout.length:
        return None
    index = bisect_left(layout.spans, position, key=lambda span: span.end_position)
    span = layout.spans[index]
    return BeatSource(position, span.name, span.first + position - span.start_position)


def load_layout(raw):
    spans = tuple(CueSpan(**span) for span in raw['spans'])
    return ClipLayout(raw['clip'], raw['revision'], raw['length'], spans)
