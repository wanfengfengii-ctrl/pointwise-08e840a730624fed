from dataclasses import dataclass


@dataclass(frozen=True)
class BeatRange:
    name: str
    first: int
    last: int


def validate_range(value, total):
    if not isinstance(value, dict):
        raise ValueError('each range must be an object')
    name = value.get('name')
    if not isinstance(name, str) or not name.strip():
        raise ValueError('each range needs a name')
    first, last = value.get('first'), value.get('last')
    if type(first) is not int or type(last) is not int:
        raise ValueError('range endpoints must be integers')
    if not 1 <= first <= last <= total:
        raise ValueError('range must be nonempty and within the revision')
    return BeatRange(name, first, last)


def inclusive_length(beat_range):
    return beat_range.last - beat_range.first + 1
