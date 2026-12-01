from desk.queue import list_queued_occurrences
from paired.groups import LANES, find_group, lane_finished, read_credits
from paired.playout import read_scene_events
from report.coverage import build_paired_book_body
from report.settlement import SessionEvidence


def paired_blockers(db, scene):
    group = find_group(db, scene)
    if group is None:
        return None
    unfinished = [lane for lane in LANES if not lane_finished(db, group, lane)]
    return {'paired': unfinished}


def build_book(db, scene, request, freeze_book):
    evidence = SessionEvidence(
        scene=scene,
        occurrences=tuple(list_queued_occurrences(db, scene)),
        events=tuple(read_scene_events(db, scene)),
    )
    body = build_paired_book_body(evidence, lambda scope, sequence: read_credits(db, scope, sequence))
    return freeze_book(db, scene, request, body)
