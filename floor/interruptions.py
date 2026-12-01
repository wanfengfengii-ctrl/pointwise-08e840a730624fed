from dataclasses import dataclass


@dataclass(frozen=True)
class Interruption:
    scene: str
    child: int
    parent: int
    saved_position: int


def record_interruption(db, scene, child, parent, saved_position):
    relation = Interruption(scene, child, parent, saved_position)
    db.execute('INSERT INTO interruptions VALUES (?, ?, ?, ?)', (scene, child, parent, saved_position))
    return relation


def iter_ancestors(db, scene, occurrence):
    child = occurrence
    while True:
        row = db.execute('''
            SELECT scene, child, parent, saved_position FROM interruptions
            WHERE scene = ? AND child = ?
        ''', (scene, child)).fetchone()
        if row is None:
            return
        relation = Interruption(**dict(row))
        yield relation
        child = relation.parent
