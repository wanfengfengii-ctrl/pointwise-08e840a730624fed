from dataclasses import dataclass

from floor.interruptions import iter_ancestors
from floor.occurrences import read_occurrence, set_occurrence_state
from playout.cursor import peek_next_beat, read_cursor
from playout.device import bind_output, silence_output


@dataclass(frozen=True)
class Continuation:
    occurrence: int
    first_position: int
    first_beat: int


def select_continuation(db, scene, exiting):
    for relation in iter_ancestors(db, scene, exiting):
        ancestor = read_occurrence(db, scene, relation.parent)
        if ancestor.state != 'paused':
            continue
        cursor = read_cursor(db, scene, ancestor.occurrence)
        if cursor.next_position != relation.saved_position:
            raise RuntimeError('paused occurrence moved past its saved position')
        beat = peek_next_beat(cursor)
        if beat is not None:
            return Continuation(ancestor.occurrence, beat.position, beat.source_beat)
    return None


def apply_continuation(db, scene, continuation):
    if continuation is None:
        silence_output(db, scene)
        return
    set_occurrence_state(db, scene, continuation.occurrence, 'active')
    bind_output(db, scene, continuation.occurrence)
