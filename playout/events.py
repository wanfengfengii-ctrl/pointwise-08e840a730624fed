from dataclasses import dataclass


@dataclass(frozen=True)
class AudioEvent:
    scene: str
    sequence: int
    occurrence: int
    issue: int
    clip: str
    revision: str
    section: str
    position: int
    source_beat: int


def append_event(db, queued, source):
    sequence = db.execute('''
        SELECT coalesce(max(sequence), 0) + 1 FROM audio_events WHERE scene = ?
    ''', (queued.scene,)).fetchone()[0]
    event = AudioEvent(queued.scene, sequence, queued.occurrence, queued.issue, queued.clip,
                       queued.layout.revision, source.section, source.position, source.source_beat)
    db.execute('''
        INSERT INTO audio_events(scene, sequence, occurrence, issue, clip, revision, section, position, source_beat)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (event.scene, event.sequence, event.occurrence, event.issue, event.clip, event.revision,
          event.section, event.position, event.source_beat))
    return event


def read_scene_events(db, scene):
    rows = db.execute('SELECT * FROM audio_events WHERE scene = ? ORDER BY sequence', (scene,))
    return [AudioEvent(**dict(row)) for row in rows]
