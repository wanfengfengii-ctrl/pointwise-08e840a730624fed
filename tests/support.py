from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
import unittest

from desk.service import load_sample, running_service
from floor.occurrences import read_occurrence
from playout.events import read_scene_events
from playout.status import read_playout_status
from storage import connection
from wire import request_json


class RehearsalCase(unittest.TestCase):
    scene = 'readthrough'

    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.database = Path(directory) / 'rehearsal.sqlite'
        self.servers = self.enterContext(ExitStack())
        self.restart()

    def restart(self, *drop_requests):
        self.servers.close()
        dropped = [(self.scene, request) for request in drop_requests]
        self.address = self.servers.enter_context(running_service(self.database, drop_replies=dropped))

    def post(self, path, value, status=200):
        actual, payload = request_json(self.address, 'POST', path, value)
        self.assertEqual(actual, status, payload)
        return payload

    def get(self, path, status=200, **query):
        actual, payload = request_json(self.address, 'GET', path + '?' + urlencode(query))
        self.assertEqual(actual, status, payload)
        return payload

    def publish(self, clips=None, status=201):
        sample = load_sample()['issue']
        if clips is not None:
            sample['clips'] = clips
        return self.post('/publish', sample, status)

    def queue(self, issue, clip, status=201):
        return self.post('/queue', dict(scene=self.scene, issue=issue, clip=clip), status)

    def command(self, request, action, occurrence, status=200):
        return self.post('/command', dict(scene=self.scene, request=request, action=action,
                                          occurrence=occurrence), status)

    def order(self, request, status=200):
        return self.get('/order', status, scene=self.scene, request=request)

    def tick(self, beats, status=200):
        return self.post('/tick', dict(scene=self.scene, beats=beats), status)

    def close(self, request='sign', status=200):
        return self.post('/close', dict(scene=self.scene, request=request), status)

    def events(self):
        with connection(self.database) as db:
            return read_scene_events(db, self.scene)

    def output(self):
        with connection(self.database) as db:
            return read_playout_status(db, self.scene)

    def floor_occurrence(self, occurrence):
        with connection(self.database) as db:
            return read_occurrence(db, self.scene, occurrence)

    def occurrences(self, *clips):
        issue = self.publish()['issue']
        return issue, [self.queue(issue, clip)['occurrence'] for clip in clips]

    def nested(self, play_c=True):
        issue, (a, b, c) = self.occurrences('A', 'B', 'C')
        self.command('start-a', 'start', a)
        self.assert_heard(self.tick(4), [(a, 1), (a, 2), (a, 3), (a, 4)])
        self.command('insert-b', 'interrupt', b)
        self.assert_heard(self.tick(1), [(b, 1)])
        self.command('insert-c', 'interrupt', c)
        if play_c:
            self.assert_heard(self.tick(1), [(c, 1)])
        return issue, a, b, c

    def assert_heard(self, result, expected):
        self.assertEqual([(event['occurrence'], event['source_beat']) for event in result['events']], expected)
