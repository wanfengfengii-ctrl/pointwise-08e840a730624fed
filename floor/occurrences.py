from dataclasses import dataclass


@dataclass(frozen=True)
class FloorOccurrence:
    scene: str
    occurrence: int
    state: str


def register_admitted_occurrence(db, scene, occurrence):
    db.execute('INSERT INTO floor_occurrences VALUES (?, ?, ?)', (scene, occurrence, 'active'))
    return FloorOccurrence(scene, occurrence, 'active')


def read_occurrence(db, scene, occurrence):
    row = db.execute('''
        SELECT * FROM floor_occurrences WHERE scene = ? AND occurrence = ?
    ''', (scene, occurrence)).fetchone()
    return FloorOccurrence(**dict(row)) if row is not None else None


def read_active_occurrence(db, scene):
    row = db.execute('''
        SELECT * FROM floor_occurrences WHERE scene = ? AND state = 'active'
    ''', (scene,)).fetchone()
    return FloorOccurrence(**dict(row)) if row is not None else None


def set_occurrence_state(db, scene, occurrence, state):
    cursor = db.execute('UPDATE floor_occurrences SET state = ? WHERE scene = ? AND occurrence = ?',
                        (state, scene, occurrence))
    if cursor.rowcount != 1:
        raise RuntimeError('unknown floor occurrence')


def list_unsettled_occurrences(db, scene):
    rows = db.execute('''
        SELECT * FROM floor_occurrences WHERE scene = ? AND state <> 'ended' ORDER BY occurrence
    ''', (scene,))
    return [FloorOccurrence(**dict(row)) for row in rows]
