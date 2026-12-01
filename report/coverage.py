from collections import defaultdict
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class UnplayedRange:
    section: str
    first_position: int
    last_position: int
    first_beat: int
    last_beat: int


@dataclass(frozen=True)
class OccurrenceCoverage:
    occurrence: int
    clip: str
    issue: int
    revision: str
    length: int
    played_positions: list[int]
    unplayed: list[UnplayedRange]


def _gap(span, first, last):
    offset = span.first - span.start_position
    return UnplayedRange(span.name, first, last, first + offset, last + offset)


def _unplayed_ranges(layout, played):
    index = 0
    for span in layout.spans:
        position = span.start_position
        while index < len(played) and played[index] <= span.end_position:
            current = played[index]
            if position < current:
                yield _gap(span, position, current - 1)
            position = current + 1
            index += 1
        if position <= span.end_position:
            yield _gap(span, position, span.end_position)


def compute_coverage(evidence, extra_positions=None):
    played_by_occurrence = defaultdict(set)
    for event in evidence.events:
        played_by_occurrence[event.occurrence].add(event.position)
    for occurrence, position in extra_positions or ():
        played_by_occurrence[occurrence].add(position)
    coverage = []
    for occurrence in evidence.occurrences:
        layout = occurrence.layout
        played = sorted(played_by_occurrence[occurrence.occurrence])
        coverage.append(OccurrenceCoverage(
            occurrence.occurrence, occurrence.clip, occurrence.issue, layout.revision,
            layout.length, played, list(_unplayed_ranges(layout, played)),
        ))
    return coverage


def build_book_body(evidence):
    return {
        'scene': evidence.scene,
        'events': [asdict(event) for event in evidence.events],
        'coverage': [asdict(item) for item in compute_coverage(evidence)],
    }


def build_paired_book_body(evidence, read_credits):
    events = []
    extra_positions = []
    for event in evidence.events:
        row = asdict(event)
        credits = read_credits(evidence.scene, event.sequence)
        if credits:
            row['credits'] = credits
            extra_positions.extend(
                (entry['occurrence'], entry['position']) for entry in credits
            )
        events.append(row)
    return {
        'scene': evidence.scene,
        'events': events,
        'coverage': [asdict(item) for item in compute_coverage(evidence, extra_positions)],
    }
