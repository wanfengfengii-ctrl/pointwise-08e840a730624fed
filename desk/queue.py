from dataclasses import dataclass

from program.issues import read_clip_layout
from program.layouts import ClipLayout
from storage import Problem


@dataclass(frozen=True)
class QueuedOccurrence:
    scene: str
    occurrence: int
    issue: int
    clip: str
    layout: ClipLayout


def queue(db, scene, issue, clip):
    layout = read_clip_layout(db, issue, clip)
    occurrence = db.execute('''
        SELECT coalesce(max(occurrence), 0) + 1 FROM queue_items WHERE scene = ?
    ''', (scene,)).fetchone()[0]
    db.execute('INSERT INTO queue_items VALUES (?, ?, ?, ?)', (scene, occurrence, issue, clip))
    return QueuedOccurrence(scene, occurrence, issue, clip, layout)


def _load(db, row):
    layout = read_clip_layout(db, row['issue'], row['clip'])
    return QueuedOccurrence(**dict(row), layout=layout)


def read_queued_occurrence(db, scene, occurrence):
    row = db.execute('''
        SELECT * FROM queue_items WHERE scene = ? AND occurrence = ?
    ''', (scene, occurrence)).fetchone()
    if row is None:
        raise Problem(404, 'unknown occurrence')
    return _load(db, row)


def list_queued_occurrences(db, scene):
    rows = db.execute('SELECT * FROM queue_items WHERE scene = ? ORDER BY occurrence', (scene,))
    return [_load(db, row) for row in rows]
