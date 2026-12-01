from paired.book import build_book as build_paired_book
from paired.book import paired_blockers
from paired.groups import find_group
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

        if find_group(db, scene) is not None:
            paired = paired_blockers(db, scene)
            if paired['paired']:
                return 409, {
                    'error': 'paired rehearsal has unfinished lanes', 'state': 'open',
                    'handoff': None, 'blockers': paired,
                }
            signed = build_paired_book(db, scene, request, freeze_book)
            return 200, signed.response()
        blockers = read_blockers(db, scene)
        if blockers['requests'] or blockers['occurrences'] or blockers['output'] is not None:
            return 409, {
                'error': 'scene has unsettled work', 'state': 'open',
                'handoff': None, 'blockers': blockers,
            }
        evidence = capture_session_evidence(db, scene)
        return 200, freeze_book(db, scene, request, build_book_body(evidence)).response()
