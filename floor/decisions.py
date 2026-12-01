from dataclasses import asdict, dataclass
import json

from floor.admission import admit_interruption, start_occurrence
from floor.continuations import apply_continuation, select_continuation
from floor.occurrences import read_occurrence, set_occurrence_state
from storage import Problem


@dataclass(frozen=True)
class FloorOutcome:
    scene: str
    request: str
    action: str
    occurrence: int
    http_status: int
    ended: int | None = None
    resumed: int | None = None
    first_position: int | None = None
    first_beat: int | None = None
    error: str | None = None

    def identity(self):
        return {
            'scene': self.scene, 'request': self.request,
            'action': self.action, 'occurrence': self.occurrence,
        }


def read_outcome(db, scene, request):
    row = db.execute('SELECT result FROM floor_outcomes WHERE scene = ? AND request = ?', (scene, request)).fetchone()
    if row is None:
        return None
    return FloorOutcome(**json.loads(row['result']))


def finish_active_occurrence(db, scene, occurrence):
    current = read_occurrence(db, scene, occurrence)
    if current is None or current.state != 'active':
        raise RuntimeError('only the active occurrence can finish output')
    continuation = select_continuation(db, scene, occurrence)
    set_occurrence_state(db, scene, occurrence, 'ended')
    apply_continuation(db, scene, continuation)
    return continuation


def _end(db, scene, target):
    occurrence = read_occurrence(db, scene, target)
    if occurrence is None or occurrence.state == 'ended':
        raise Problem(409, 'target is neither active nor paused')
    if occurrence.state == 'paused':
        set_occurrence_state(db, scene, target, 'ended')
        return None
    return finish_active_occurrence(db, scene, target)


def execute_command(db, scene, request, action, occurrence):
    identity = dict(scene=scene, request=request, action=action, occurrence=occurrence)
    saved = read_outcome(db, scene, request)
    if saved is not None:
        if saved.identity() != identity:
            raise Problem(409, 'floor request parameters differ from the original')
        return saved

    details = {}
    try:
        if action == 'start':
            start_occurrence(db, scene, occurrence)
        elif action == 'interrupt':
            admit_interruption(db, scene, occurrence)
        elif action == 'end':
            continuation = _end(db, scene, occurrence)
            details['ended'] = occurrence
            if continuation is not None:
                details['resumed'] = continuation.occurrence
                details['first_position'] = continuation.first_position
                details['first_beat'] = continuation.first_beat
        else:
            raise Problem(422, 'unknown floor action')
    except Problem as exc:
        if exc.status != 409:
            raise
        outcome = FloorOutcome(**identity, http_status=409, error=exc.message)
    else:
        outcome = FloorOutcome(**identity, http_status=200, **details)
    db.execute('INSERT INTO floor_outcomes VALUES (?, ?, ?)', (scene, request, json.dumps(asdict(outcome))))
    return outcome
