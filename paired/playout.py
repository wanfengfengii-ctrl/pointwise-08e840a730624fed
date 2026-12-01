from dataclasses import dataclass

from desk.queue import read_queued_occurrence
from paired.groups import LANES, lane_occurrence
from program.layouts import source_at
from storage import Problem


@dataclass(frozen=True)
class PairedAudioEvent:
    scene: str
    sequence: int
    occurrence: int
    issue: int
    clip: str
    revision: str
    section: str
    position: int
    source_beat: int


def read_position(db, scene, lane):
    row = db.execute('''
        SELECT next_position FROM paired_cursors WHERE scene = ? AND lane = ?
    ''', (scene, lane)).fetchone()
    if row is None:
        raise Problem(404, 'unknown paired lane')
    return row['next_position']


def _advance(db, scene, lane, occurrence, position):
    result = db.execute('''
        UPDATE paired_cursors SET next_position = next_position + 1
        WHERE scene = ? AND lane = ? AND next_position = ?
    ''', (scene, lane, position))
    if result.rowcount != 1:
        raise RuntimeError('paired cursor changed before the beat was recorded')


def append_paired_event(db, queued, source):
    sequence = db.execute('''
        SELECT coalesce(max(sequence), 0) + 1 FROM paired_audio_events WHERE scene = ?
    ''', (queued.scene,)).fetchone()[0]
    event = PairedAudioEvent(queued.scene, sequence, queued.occurrence, queued.issue, queued.clip,
                             queued.layout.revision, source.section, source.position, source.source_beat)
    db.execute('''
        INSERT INTO paired_audio_events
            (scene, sequence, occurrence, issue, clip, revision, section, position, source_beat)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (event.scene, event.sequence, event.occurrence, event.issue, event.clip, event.revision,
          event.section, event.position, event.source_beat))
    return event


def emit_beat(db, group, lane, position):
    """出声一拍：按指定布局拍位取源拍，落一条合练实播事件并推进该席游标。"""
    occurrence = lane_occurrence(group, lane)
    queued = read_queued_occurrence(db, group.scene, occurrence)
    source = source_at(queued.layout, position)
    if source is None:
        raise Problem(409, 'playback position is outside the layout')
    event = append_paired_event(db, queued, source)
    _advance(db, group.scene, lane, occurrence, position)
    return event


def record_credits(db, scene, sequence, positions):
    """positions 为按 lane 索引的 {occurrence, position} 字典。"""
    for lane in LANES:
        entry = positions[lane]
        db.execute('''
            INSERT INTO paired_credits VALUES (?, ?, ?, ?, ?)
        ''', (scene, sequence, lane, entry['occurrence'], entry['position']))


def read_scene_events(db, scene):
    rows = db.execute('''
        SELECT * FROM paired_audio_events WHERE scene = ? ORDER BY sequence
    ''', (scene,))
    return [PairedAudioEvent(**dict(row)) for row in rows]
