from dataclasses import dataclass, replace

from desk.queue import QueuedOccurrence, read_queued_occurrence
from program.layouts import source_at


@dataclass(frozen=True)
class PlaybackCursor:
    queued: QueuedOccurrence
    next_position: int


def open_cursor(db, queued):
    db.execute('INSERT INTO cursors VALUES (?, ?, 1)', (queued.scene, queued.occurrence))
    return PlaybackCursor(queued, 1)


def read_cursor(db, scene, occurrence):
    row = db.execute('SELECT next_position FROM cursors WHERE scene = ? AND occurrence = ?',
                     (scene, occurrence)).fetchone()
    if row is None:
        raise RuntimeError('floor occurrence has no playback cursor')
    queued = read_queued_occurrence(db, scene, occurrence)
    return PlaybackCursor(queued, row['next_position'])


def peek_next_beat(cursor):
    return source_at(cursor.queued.layout, cursor.next_position)


def advance_cursor(db, cursor):
    scene, occurrence = cursor.queued.scene, cursor.queued.occurrence
    result = db.execute('''
        UPDATE cursors SET next_position = next_position + 1
        WHERE scene = ? AND occurrence = ? AND next_position = ?
    ''', (scene, occurrence, cursor.next_position))
    if result.rowcount != 1:
        raise RuntimeError('playback cursor changed before output was recorded')
    return replace(cursor, next_position=cursor.next_position + 1)
