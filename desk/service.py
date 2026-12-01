import argparse
from contextlib import contextmanager
from dataclasses import asdict
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from threading import Event
from urllib.parse import parse_qsl, urlsplit

from desk.queue import queue
from desk.reconcile import command, order
from floor.link import running_floor
from paired.groups import group_view, is_paired_scene, open_paired_rehearsal
from paired.steps import step as paired_step
from playout.clock import tick
from program.clips import register_clip
from program.issues import publish
from program.revisions import save_revision
from report.book import require_open_scene
from report.close import close
from report.readback import book
from storage import Problem, connection, create_schema, identifier, text, write
from wire import JsonHandler, threaded_server


SAMPLE_PATH = Path(__file__).resolve().parents[1] / 'samples' / 'rehearsal.json'


def load_sample():
    return json.loads(SAMPLE_PATH.read_text(encoding='utf-8'))


def initialize_rehearsal(path):
    with connection(path) as db:
        create_schema(db)
        with write(db):
            if db.execute('SELECT id FROM seeded WHERE id = 1').fetchone() is not None:
                return
            for source in load_sample()['sources']:
                clip = source['clip']
                register_clip(db, clip, source['title'])
                save_revision(db, clip, source['revision'], source['beats'])
            db.execute('INSERT INTO seeded VALUES (1)')


POST_ROUTES = {'/publish', '/queue', '/command', '/tick', '/close',
               '/paired-rehearsal', '/paired-step'}
GET_ROUTES = {'/order', '/book', '/paired-rehearsal'}


def dispatch(db, link, method, route, value):
    routes = POST_ROUTES if method == 'POST' else GET_ROUTES
    if route not in routes:
        code = 405 if route in POST_ROUTES | GET_ROUTES else 404
        raise Problem(code, 'route does not accept this request')
    if route == '/publish':
        with write(db):
            return 201, asdict(publish(db, value.get('title'), value.get('clips')))
    if route == '/book':
        return 200, book(db, text(value.get('handoff'), 'handoff'))
    if route == '/paired-rehearsal':
        if method == 'GET':
            return 200, group_view(db, text(value.get('scene'), 'scene'))
        return open_paired_rehearsal(
            db, value.get('scene'), value.get('left'), value.get('right'), value.get('anchor'))
    if route == '/paired-step':
        return paired_step(db, value.get('scene'), value.get('lane'),
                           value.get('request'), value.get('expected_position'))

    scene = text(value.get('scene'), 'scene')
    if route in ('/queue', '/command', '/tick') and is_paired_scene(db, scene):
        raise Problem(409, 'paired rehearsal scenes reject ordinary queue, command and tick requests')
    if route == '/queue':
        issue = identifier(value.get('issue'), 'issue')
        clip = text(value.get('clip'), 'clip')
        with write(db):
            require_open_scene(db, scene)
            queued = queue(db, scene, issue, clip)
            return 201, {**asdict(queued), 'state': 'queued'}
    if route == '/tick':
        return 200, asdict(tick(db, scene, value.get('beats')))

    request = text(value.get('request'), 'request')
    if route == '/order':
        return order(db, link, scene, request)
    if route == '/close':
        return close(db, scene, request)
    action = text(value.get('action'), 'action')
    if action not in ('start', 'interrupt', 'end'):
        raise Problem(422, 'action must be start, interrupt or end')
    occurrence = identifier(value.get('occurrence'), 'occurrence')
    return command(db, link, scene, request, action, occurrence)


class RehearsalHandler(JsonHandler):
    def _handle(self, method):
        try:
            url = urlsplit(self.path)
            if method == 'POST':
                value = self.read_object()
            else:
                query = parse_qsl(url.query, keep_blank_values=True)
                value = dict(query)
                if len(value) != len(query):
                    raise Problem(422, 'query arguments must appear once')
            with connection(self.server.database) as db:
                status, payload = dispatch(db, self.server.link, method, url.path, value)
        except Problem as exc:
            status, payload = exc.status, {'error': exc.message}
        except ValueError:
            status, payload = 422, {'error': 'invalid request URL'}
        except sqlite3.Error:
            status, payload = 503, {'error': 'database unavailable'}
        self.reply(status, payload)

    def do_POST(self):
        self._handle('POST')

    def do_GET(self):
        self._handle('GET')


class RehearsalServer(ThreadingHTTPServer):
    def __init__(self, database, port, link):
        self.database = database
        self.link = link
        super().__init__(('127.0.0.1', port), RehearsalHandler)


@contextmanager
def running_service(database, port=0, drop_replies=()):
    initialize_rehearsal(database)
    with running_floor(database, drop_replies) as link:
        with threaded_server(RehearsalServer(database, port, link)) as address:
            yield address


def serve(database, port=8765):
    try:
        with running_service(database, port) as (host, actual_port):
            print(f'http://{host}:{actual_port}', flush=True)
            Event().wait()
    except KeyboardInterrupt:
        return


def main():
    parser = argparse.ArgumentParser(description='Run the rehearsal playout service.')
    parser.add_argument('--database', default='rehearsal.sqlite')
    parser.add_argument('--port', type=int, default=8765)
    options = parser.parse_args()
    serve(options.database, options.port)


if __name__ == '__main__':
    main()
