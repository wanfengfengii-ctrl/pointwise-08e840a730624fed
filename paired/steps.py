from paired.groups import (
    LANES, lane_anchor, lane_claimed, lane_layout, lane_occurrence,
    mark_lane_claimed, other_lane, read_credits, read_cursor, read_group,
    set_shared_sequence,
)
from paired.playout import emit_beat, read_position, record_credits
from paired.requests import find_request, read_receipt, register_request, save_receipt
from report.book import require_open_scene
from storage import Problem, identifier, text, write


def _next_positions(db, group):
    positions = []
    for lane in LANES:
        layout = lane_layout(db, group, lane)
        position = read_cursor(db, group.scene, lane)
        positions.append(position if position <= layout.length else None)
    return positions


def _finish(db, group, request, sequence, pending=False):
    payload = {
        'sequence': sequence,
        'credits': read_credits(db, group.scene, sequence),
        'next_positions': _next_positions(db, group),
    }
    save_receipt(db, group.scene, request, 202 if pending else 200, payload, pending=pending)
    return (202 if pending else 200), payload


def _advance(db, scene, lane, position):
    result = db.execute('''
        UPDATE paired_cursors SET next_position = next_position + 1
        WHERE scene = ? AND lane = ? AND next_position = ?
    ''', (scene, lane, position))
    if result.rowcount != 1:
        raise RuntimeError('paired cursor changed before the beat was recorded')


def _solo(db, group, lane, position, request):
    event = emit_beat(db, group, lane, position)
    db.execute('''
        INSERT INTO paired_credits VALUES (?, ?, ?, ?, ?)
    ''', (group.scene, event.sequence, lane, lane_occurrence(group, lane), position))
    return _finish(db, group, request, event.sequence)


def _assist(db, group, lane, request):
    """代播：用发令席的请求只推进对席一个前置拍。"""
    mate = other_lane(lane)
    mate_position = read_position(db, group.scene, mate)
    event = emit_beat(db, group, mate, mate_position)
    db.execute('''
        INSERT INTO paired_credits VALUES (?, ?, ?, ?, ?)
    ''', (group.scene, event.sequence, mate, lane_occurrence(group, mate), mate_position))
    return _finish(db, group, request, event.sequence)


def _share(db, group, lane, position, request):
    """共听：一次出声同时推进两席，两个指定拍位引用同一实播序号。"""
    mate = other_lane(lane)
    mate_position = read_position(db, group.scene, mate)
    event = emit_beat(db, group, lane, position)
    record_credits(db, group.scene, event.sequence, {
        lane: {'occurrence': lane_occurrence(group, lane), 'position': position},
        mate: {'occurrence': lane_occurrence(group, mate), 'position': mate_position},
    })
    _advance(db, group.scene, mate, mate_position)
    mark_lane_claimed(db, group.scene, lane)
    set_shared_sequence(db, group.scene, event.sequence)
    return _finish(db, group, request, event.sequence)


def _claim(db, group, lane, request):
    """对席凭自己的指定旧拍位领取已发生的共听：原实播序号及计认照领，两席进度不动。"""
    mark_lane_claimed(db, group.scene, lane)
    return _finish(db, group, request, group.shared_sequence)


def step(db, scene, lane, request, expected_position):
    scene = text(scene, 'scene')
    if lane not in LANES:
        raise Problem(422, 'lane must be left or right')
    request = text(request, 'request')
    expected_position = identifier(expected_position, 'expected_position')
    with write(db):
        existing = find_request(db, scene, request)
        if existing is not None:
            if (existing.lane, existing.expected_position) != (lane, expected_position):
                raise Problem(409, 'paired request parameters differ from the original')
            # 已确认的成功/代播/领取回执按原号原参复领；待办请求允许重新办理。
            if existing.state == 'confirmed':
                return read_receipt(db, scene, request)
        else:
            require_open_scene(db, scene)
        group = read_group(db, scene)
        register_request(db, scene, request, lane, expected_position)
        anchor = lane_anchor(group, lane)

        if expected_position == anchor:
            # 共听拍位：先到者等候或代播，到齐者共听，已发生者由对席领取依据。
            if group.shared_sequence is None:
                if lane_claimed(group, lane):
                    raise Problem(409, 'the shared beat has already been requested by this lane')
                mate = other_lane(lane)
                mate_position = read_position(db, scene, mate)
                mate_anchor = lane_anchor(group, mate)
                if mate_position == mate_anchor:
                    return _share(db, group, lane, anchor, request)
                if mate_position > mate_anchor:
                    raise Problem(409, 'the other lane has already passed its shared position')
                if group.policy == 'assist':
                    return _assist(db, group, lane, request)
                payload = {'needed': {'lane': mate, 'position': mate_position}}
                save_receipt(db, scene, request, 202, payload, pending=True)
                return 202, payload
            if lane_claimed(group, lane):
                raise Problem(409, 'the shared beat has already been credited on this lane')
            return _claim(db, group, lane, request)

        position = read_position(db, scene, lane)
        if position != expected_position:
            raise Problem(409, 'expected position does not match the current lane cursor')
        layout = lane_layout(db, group, lane)
        if position > layout.length:
            raise Problem(409, 'lane has already finished')
        if expected_position > anchor:
            # 共听之后的尾拍仍按独听推进，每次步进只响一拍。
            return _solo(db, group, lane, position, request)
        if expected_position < anchor:
            return _solo(db, group, lane, position, request)
        raise Problem(409, 'stale shared-beat position')
