from dataclasses import dataclass

from report.book import require_open_scene
from storage import Problem


@dataclass(frozen=True)
class CommandRequest:
    scene: str
    request: str
    action: str
    occurrence: int
    state: str

    def identity(self):
        return {
            'scene': self.scene, 'request': self.request,
            'action': self.action, 'occurrence': self.occurrence,
        }


def _find(db, scene, request):
    row = db.execute('SELECT * FROM commands WHERE scene = ? AND request = ?', (scene, request)).fetchone()
    return CommandRequest(**dict(row)) if row is not None else None


def register_request(db, scene, request, action, occurrence):
    known = _find(db, scene, request)
    if known is not None:
        if (known.action, known.occurrence) != (action, occurrence):
            raise Problem(409, 'request parameters differ from the original')
        return known
    require_open_scene(db, scene)
    db.execute('INSERT INTO commands VALUES (?, ?, ?, ?, ?)', (scene, request, action, occurrence, 'registered'))
    return CommandRequest(scene, request, action, occurrence, 'registered')


def read_request(db, scene, request):
    known = _find(db, scene, request)
    if known is None:
        raise Problem(404, 'unknown request')
    return known


def mark_pending(db, request):
    db.execute('''
        UPDATE commands SET state = 'pending'
        WHERE scene = ? AND request = ? AND state = 'registered'
    ''', (request.scene, request.request))


def mark_confirmed(db, request):
    db.execute('UPDATE commands SET state = ? WHERE scene = ? AND request = ?',
               ('confirmed', request.scene, request.request))


def list_unconfirmed_requests(db, scene):
    rows = db.execute('''
        SELECT * FROM commands WHERE scene = ? AND state <> 'confirmed' ORDER BY request
    ''', (scene,))
    return [CommandRequest(**dict(row)) for row in rows]
