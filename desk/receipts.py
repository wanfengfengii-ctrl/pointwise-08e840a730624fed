from dataclasses import asdict, dataclass
import json

from floor.decisions import FloorOutcome


@dataclass(frozen=True)
class OrderReceipt:
    outcome: FloorOutcome

    def response(self):
        payload = asdict(self.outcome)
        status = payload.pop('http_status')
        payload['state'] = 'confirmed'
        return status, payload


def save_confirmation(db, outcome):
    db.execute('INSERT INTO desk_receipts VALUES (?, ?, ?)',
               (outcome.scene, outcome.request, json.dumps(asdict(outcome))))
    return OrderReceipt(outcome)


def read_confirmation(db, scene, request):
    row = db.execute('''
        SELECT result FROM desk_receipts WHERE scene = ? AND request = ?
    ''', (scene, request)).fetchone()
    if row is None:
        return None
    return OrderReceipt(FloorOutcome(**json.loads(row['result'])))
