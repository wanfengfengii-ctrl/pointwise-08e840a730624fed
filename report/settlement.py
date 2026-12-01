from dataclasses import dataclass

from desk.queue import QueuedOccurrence, list_queued_occurrences
from desk.requests import list_unconfirmed_requests
from floor.occurrences import list_unsettled_occurrences
from playout.events import AudioEvent, read_scene_events
from playout.status import read_playout_status


@dataclass(frozen=True)
class SessionEvidence:
    scene: str
    occurrences: tuple[QueuedOccurrence, ...]
    events: tuple[AudioEvent, ...]


def read_blockers(db, scene):
    requests = list_unconfirmed_requests(db, scene)
    occurrences = list_unsettled_occurrences(db, scene)
    output = read_playout_status(db, scene)
    return {
        'requests': [request.request for request in requests],
        'occurrences': [
            {'occurrence': occurrence.occurrence, 'state': occurrence.state}
            for occurrence in occurrences
        ],
        'output': output.occurrence,
    }


def capture_session_evidence(db, scene):
    return SessionEvidence(scene, tuple(list_queued_occurrences(db, scene)), tuple(read_scene_events(db, scene)))
