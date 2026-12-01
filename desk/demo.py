import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

from desk.service import load_sample, running_service
from wire import request_json


def run(database):
    scene = 'demo'
    sample = load_sample()['issue']
    actions = []

    def call(method, path, value, expected_status=200):
        if method == 'GET':
            path += '?' + urlencode(value)
            status, result = request_json(address, method, path)
        else:
            status, result = request_json(address, method, path, value)
        if status != expected_status:
            raise RuntimeError(f'{method} {path}: expected {expected_status}, got {status}: {result}')
        return result

    def command(request, action, occurrence, status=200):
        value = dict(scene=scene, request=request, action=action, occurrence=occurrence)
        actions.append(value)
        return call('POST', '/command', value, status)

    def tick(beats):
        value = dict(scene=scene, beats=beats)
        actions.append(value)
        return call('POST', '/tick', value)

    with running_service(database, drop_replies=[(scene, 'end-c')]) as address:
        issue = call('POST', '/publish', sample, 201)
        assert [row['length'] for row in issue['clips']] == [7, 3, 2]

        def queue(clip):
            value = dict(scene=scene, issue=issue['issue'], clip=clip)
            actions.append(value)
            return call('POST', '/queue', value, 201)['occurrence']

        a, b, c = (queue(clip) for clip in ('A', 'B', 'C'))
        command('start-a', 'start', a)
        tick(4)
        command('insert-b', 'interrupt', b)
        tick(1)
        command('insert-c', 'interrupt', c)
        tick(1)
        command('end-b', 'end', b)
        b2 = queue('B')
        pending = command('end-c', 'end', c, 202)
        shot = tick(1)['events']
        command('end-a', 'end', a)
        blocked = call('POST', '/close', dict(scene=scene, request='sign'), 409)
        assert blocked['handoff'] is None and blocked['blockers']['requests'] == ['end-c']

    with running_service(database) as address:
        recovered = command('end-c', 'end', c)
        assert call('GET', '/order', dict(scene=scene, request='end-c')) == recovered
        command('end-c', 'end', b2, 409)
        closing = call('POST', '/close', dict(scene=scene, request='sign'))
        signed = call('GET', '/book', {'handoff': closing['handoff']})
        assert signed == closing

    actual = {
        'state_before_lookup': pending['state'],
        'first_output': [[row['sequence'], row['occurrence'], row['source_beat']] for row in shot],
        'recovered': [recovered['ended'], recovered['resumed'], recovered['first_beat']],
    }
    expected = {'state_before_lookup': 'pending', 'first_output': [[7, a, 5]], 'recovered': [c, a, 5]}
    assert actual == expected, (actual, expected)
    coverage = {row['occurrence']: row for row in signed['book']['coverage']}
    downstream = {
        'heard': [[row['occurrence'], row['source_beat']] for row in signed['book']['events']],
        'a_unplayed': [[row['first_beat'], row['last_beat']] for row in coverage[a]['unplayed']],
        'b2_played': coverage[b2]['played_positions'],
    }
    expected_book = {
        'heard': [[a, 1], [a, 2], [a, 3], [a, 4], [b, 1], [c, 1], [a, 5]],
        'a_unplayed': [[7, 8]], 'b2_played': [],
    }
    assert downstream == expected_book, (downstream, expected_book)
    evidence = {
        'case_id': 'v_lost_reply.nested_occurrence',
        'input': {'issue': sample, 'actions': actions, 'reply_dropped_after_commit': 'end-c'},
        'expected': expected, 'actual': actual,
        'downstream_expected': expected_book, 'downstream_actual': downstream,
        'code_paths': ['floor/continuations.py', 'floor/decisions.py', 'desk/reconcile.py',
                       'playout/clock.py', 'report/coverage.py'],
        'oracle': '逐条手算四拍 A、一拍 B、一拍 C 后的下一拍，以及七次实播对各任次拍位的覆盖。',
    }
    print('POINTWISE_SCENARIO ' + json.dumps(evidence, ensure_ascii=False))
    print(json.dumps(signed, ensure_ascii=False, indent=2))


def main():
    with TemporaryDirectory() as directory:
        run(Path(directory) / 'rehearsal.sqlite')


if __name__ == '__main__':
    main()
