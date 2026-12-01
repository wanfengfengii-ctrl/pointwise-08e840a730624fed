from dataclasses import dataclass

from floor.decisions import finish_active_occurrence
from playout.device import emit_next_beat
from playout.events import AudioEvent
from playout.status import PlayoutStatus, read_playout_status
from report.book import require_open_scene
from storage import Problem, write


@dataclass(frozen=True)
class TickResult:
    events: tuple[AudioEvent, ...]
    output: PlayoutStatus


def tick(db, scene, beats):
    if type(beats) is not int or beats <= 0:
        raise Problem(422, 'beats must be a positive integer')
    with write(db):
        require_open_scene(db, scene)
        emitted = []
        for _ in range(beats):
            result = emit_next_beat(db, scene)
            if result is None:
                break
            event, exhausted = result
            emitted.append(event)
            if exhausted:
                finish_active_occurrence(db, scene, event.occurrence)
        return TickResult(tuple(emitted), read_playout_status(db, scene))
