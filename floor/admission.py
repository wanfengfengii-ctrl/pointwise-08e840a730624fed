from desk.queue import read_queued_occurrence
from floor.interruptions import record_interruption
from floor.occurrences import read_active_occurrence, read_occurrence, register_admitted_occurrence, set_occurrence_state
from playout.cursor import open_cursor
from playout.device import bind_output, pause_output
from storage import Problem


def _candidate(db, scene, occurrence):
    if read_occurrence(db, scene, occurrence) is not None:
        raise Problem(409, 'target has already entered the floor')
    try:
        return read_queued_occurrence(db, scene, occurrence)
    except Problem as exc:
        if exc.status == 404:
            raise Problem(409, 'target is not queued in this scene') from exc
        raise


def _activate(db, queued):
    scene, occurrence = queued.scene, queued.occurrence
    register_admitted_occurrence(db, scene, occurrence)
    open_cursor(db, queued)
    bind_output(db, scene, occurrence)


def start_occurrence(db, scene, occurrence):
    if read_active_occurrence(db, scene) is not None:
        raise Problem(409, 'output is occupied')
    _activate(db, _candidate(db, scene, occurrence))


def admit_interruption(db, scene, occurrence):
    active = read_active_occurrence(db, scene)
    if active is None:
        raise Problem(409, 'nothing is playing to interrupt')
    queued = _candidate(db, scene, occurrence)
    saved = pause_output(db, scene, active.occurrence)
    set_occurrence_state(db, scene, active.occurrence, 'paused')
    _activate(db, queued)
    record_interruption(db, scene, occurrence, active.occurrence, saved)
