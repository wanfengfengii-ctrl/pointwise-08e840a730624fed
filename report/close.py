from report.book import find_scene_book, freeze_book
from report.coverage import build_book_body
from report.settlement import capture_session_evidence, read_blockers
from storage import Problem, write


def close(db, scene, request):
    with write(db):
        original = find_scene_book(db, scene)
        if original is not None:
            if original.receipt['request'] != request:
                raise Problem(409, 'scene already signed under a different request')
            return 200, original.response()

        blockers = read_blockers(db, scene)
        if blockers['requests'] or blockers['occurrences'] or blockers['output'] is not None:
            return 409, {
                'error': 'scene has unsettled work', 'state': 'open',
                'handoff': None, 'blockers': blockers,
            }
        evidence = capture_session_evidence(db, scene)
        return 200, freeze_book(db, scene, request, build_book_body(evidence)).response()
