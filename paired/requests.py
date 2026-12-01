from dataclasses import dataclass
import json

from paired.groups import encode_payload
from storage import Problem


@dataclass(frozen=True)
class PairedRequest:
    scene: str
    request: str
    lane: str
    expected_position: int
    state: str


def find_request(db, scene, request):
    row = db.execute('''
        SELECT * FROM paired_requests WHERE scene = ? AND request = ?
    ''', (scene, request)).fetchone()
    return PairedRequest(**dict(row)) if row is not None else None


def register_request(db, scene, request, lane, expected_position):
    known = find_request(db, scene, request)
    if known is not None:
        if (known.lane, known.expected_position) != (lane, expected_position):
            raise Problem(409, 'paired request parameters differ from the original')
        return known
    db.execute('INSERT INTO paired_requests VALUES (?, ?, ?, ?, ?)',
               (scene, request, lane, expected_position, 'registered'))
    return PairedRequest(scene, request, lane, expected_position, 'registered')


def read_receipt(db, scene, request):
    row = db.execute('''
        SELECT http_status, payload FROM paired_receipts WHERE scene = ? AND request = ?
    ''', (scene, request)).fetchone()
    if row is None:
        return None
    return row['http_status'], json.loads(row['payload'])


def save_receipt(db, scene, request, http_status, payload, pending=False):
    db.execute('''
        INSERT INTO paired_receipts(scene, request, http_status, payload)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(scene, request) DO UPDATE SET
            http_status = excluded.http_status, payload = excluded.payload
    ''', (scene, request, http_status, encode_payload(payload)))
    db.execute('''
        UPDATE paired_requests SET state = ? WHERE scene = ? AND request = ?
    ''', ('pending' if pending else 'confirmed', scene, request))
