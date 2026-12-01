from playout.cursor import advance_cursor, peek_next_beat, read_cursor
from playout.events import append_event
from playout.status import bound_occurrence, set_playout_status


def bind_output(db, scene, occurrence):
    if peek_next_beat(read_cursor(db, scene, occurrence)) is None:
        raise RuntimeError('cannot bind an exhausted output cursor')
    set_playout_status(db, scene, occurrence)


def pause_output(db, scene, occurrence):
    if bound_occurrence(db, scene) != occurrence:
        raise RuntimeError('cannot pause an occurrence that does not own output')
    cursor = read_cursor(db, scene, occurrence)
    silence_output(db, scene)
    return cursor.next_position


def silence_output(db, scene):
    set_playout_status(db, scene, None)


def emit_next_beat(db, scene):
    occurrence = bound_occurrence(db, scene)
    if occurrence is None:
        return None
    cursor = read_cursor(db, scene, occurrence)
    source = peek_next_beat(cursor)
    if source is None:
        raise RuntimeError('bound output has no next beat')
    event = append_event(db, cursor.queued, source)
    advanced = advance_cursor(db, cursor)
    return event, advanced.next_position > cursor.queued.layout.length
