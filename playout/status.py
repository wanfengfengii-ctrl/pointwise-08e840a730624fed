from dataclasses import dataclass

from playout.cursor import peek_next_beat, read_cursor


@dataclass(frozen=True)
class PlayoutStatus:
    scene: str
    occurrence: int | None
    next_position: int | None
    source_beat: int | None
    muted: bool


def bound_occurrence(db, scene):
    row = db.execute('SELECT occurrence FROM output_bindings WHERE scene = ?', (scene,)).fetchone()
    return row['occurrence'] if row is not None else None


def read_playout_status(db, scene):
    occurrence = bound_occurrence(db, scene)
    if occurrence is None:
        return PlayoutStatus(scene, None, None, None, True)
    beat = peek_next_beat(read_cursor(db, scene, occurrence))
    if beat is None:
        raise RuntimeError('exhausted cursor still owns output')
    return PlayoutStatus(scene, occurrence, beat.position, beat.source_beat, False)


def set_playout_status(db, scene, occurrence):
    if occurrence is None:
        db.execute('DELETE FROM output_bindings WHERE scene = ?', (scene,))
        return
    db.execute('''
        INSERT INTO output_bindings VALUES (?, ?)
        ON CONFLICT(scene) DO UPDATE SET occurrence = excluded.occurrence
    ''', (scene, occurrence))
