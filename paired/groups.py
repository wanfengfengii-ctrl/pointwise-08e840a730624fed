from dataclasses import dataclass
import json

from desk.queue import list_queued_occurrences, read_queued_occurrence
from paired.policy import POLICY
from program.layouts import source_at
from report.book import require_open_scene
from storage import Problem, identifier, text, write

LANES = ('left', 'right')


@dataclass(frozen=True)
class PairedGroup:
    scene: str
    group: int
    policy: str
    left_occurrence: int
    right_occurrence: int
    left_anchor: int
    right_anchor: int
    left_claimed: int
    right_claimed: int
    shared_sequence: int | None


def _anchor(value, field):
    return identifier(value, field)


def _read_group_row(db, scene):
    return db.execute('SELECT * FROM paired_groups WHERE scene = ?', (scene,)).fetchone()


def read_group(db, scene):
    row = _read_group_row(db, scene)
    if row is None:
        raise Problem(404, 'scene has no paired rehearsal group')
    return PairedGroup(**dict(row))


def find_group(db, scene):
    row = _read_group_row(db, scene)
    return PairedGroup(**dict(row)) if row is not None else None


def lane_occurrence(group, lane):
    return group.left_occurrence if lane == 'left' else group.right_occurrence


def lane_anchor(group, lane):
    return group.left_anchor if lane == 'left' else group.right_anchor


def lane_claimed(group, lane):
    return bool(group.left_claimed if lane == 'left' else group.right_claimed)


def mark_lane_claimed(db, scene, lane):
    column = 'left_claimed' if lane == 'left' else 'right_claimed'
    db.execute(f'UPDATE paired_groups SET {column} = 1 WHERE scene = ?', (scene,))


def other_lane(lane):
    return 'right' if lane == 'left' else 'left'


def lane_layout(db, group, lane):
    queued = read_queued_occurrence(db, group.scene, lane_occurrence(group, lane))
    return queued.layout


def _anchor_source(db, group, lane):
    layout = lane_layout(db, group, lane)
    anchor = lane_anchor(group, lane)
    if not 1 <= anchor <= layout.length:
        raise Problem(409, 'anchor position is outside the layout')
    source = source_at(layout, anchor)
    return layout, source


def open_paired_rehearsal(db, scene, left, right, anchor):
    scene = text(scene, 'scene')
    left = identifier(left, 'left')
    right = identifier(right, 'right')
    if not isinstance(anchor, list) or len(anchor) != 2:
        raise Problem(422, 'anchor must list two layout positions')
    left_anchor = _anchor(anchor[0], 'anchor')
    right_anchor = _anchor(anchor[1], 'anchor')
    if left == right:
        raise Problem(409, 'the two lanes must use different occurrences')
    with write(db):
        require_open_scene(db, scene)
        if _read_group_row(db, scene) is not None:
            raise Problem(409, 'scene already has a paired rehearsal group')
        queued = list_queued_occurrences(db, scene)
        ids = {item.occurrence for item in queued}
        if left not in ids or right not in ids:
            raise Problem(404, 'unknown occurrence')
        if len(queued) != 2:
            raise Problem(409, 'a paired rehearsal needs exactly two queued occurrences')
        for item in queued:
            row = db.execute('''
                SELECT 1 FROM floor_occurrences WHERE scene = ? AND occurrence = ?
            ''', (scene, item.occurrence)).fetchone()
            if row is not None:
                raise Problem(409, 'queued occurrence has already entered the floor')
        number = db.execute('SELECT coalesce(max("group"), 0) + 1 FROM paired_groups').fetchone()[0]
        group = PairedGroup(scene, number, POLICY, left, right, left_anchor, right_anchor, 0, 0, None)
        left_layout, left_source = _anchor_source(db, group, 'left')
        right_layout, right_source = _anchor_source(db, group, 'right')
        if (left_layout.clip, left_layout.revision, left_source.source_beat) != (
            right_layout.clip, right_layout.revision, right_source.source_beat
        ):
            raise Problem(409, 'anchor positions must share clip, revision and source beat')
        db.execute('''
            INSERT INTO paired_groups
                (scene, "group", policy, left_occurrence, right_occurrence,
                 left_anchor, right_anchor, left_claimed, right_claimed, shared_sequence)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (group.scene, group.group, group.policy, group.left_occurrence, group.right_occurrence,
              group.left_anchor, group.right_anchor, group.left_claimed, group.right_claimed,
              group.shared_sequence))
        db.execute('INSERT INTO paired_cursors VALUES (?, ?, ?, 1)',
                   (scene, 'left', group.left_occurrence))
        db.execute('INSERT INTO paired_cursors VALUES (?, ?, ?, 1)',
                   (scene, 'right', group.right_occurrence))
        return 201, {'group': group.group}


def read_cursor(db, scene, lane):
    row = db.execute('''
        SELECT next_position FROM paired_cursors WHERE scene = ? AND lane = ?
    ''', (scene, lane)).fetchone()
    if row is None:
        raise Problem(404, 'unknown paired lane')
    return row['next_position']


def next_positions(db, group):
    positions = []
    for lane in LANES:
        layout = lane_layout(db, group, lane)
        position = read_cursor(db, group.scene, lane)
        positions.append(position if position <= layout.length else None)
    return positions


def group_view(db, scene):
    group = read_group(db, scene)
    return {
        'group': group.group,
        'policy': group.policy,
        'anchor': [group.left_anchor, group.right_anchor],
        'next_positions': next_positions(db, group),
        'shared_sequence': group.shared_sequence,
    }


def is_paired_scene(db, scene):
    return _read_group_row(db, scene) is not None


def lane_finished(db, group, lane):
    layout = lane_layout(db, group, lane)
    return read_cursor(db, group.scene, lane) > layout.length


def read_credits(db, scene, sequence):
    rows = db.execute('''
        SELECT occurrence, position FROM paired_credits
        WHERE scene = ? AND sequence = ? ORDER BY lane
    ''', (scene, sequence)).fetchall()
    return [{'occurrence': row['occurrence'], 'position': row['position']} for row in rows]


def set_shared_sequence(db, scene, sequence):
    db.execute('UPDATE paired_groups SET shared_sequence = ? WHERE scene = ?', (sequence, scene))


def encode_payload(payload):
    return json.dumps(payload, ensure_ascii=True)
