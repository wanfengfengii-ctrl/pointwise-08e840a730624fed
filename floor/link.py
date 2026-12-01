from contextlib import contextmanager
from dataclasses import asdict
from http.client import HTTPException
from http.server import ThreadingHTTPServer
import sqlite3
from threading import Lock

from desk.requests import read_request
from floor.decisions import FloorOutcome, execute_command, read_outcome
from storage import Problem, connection, text, write
from wire import JsonHandler, request_json, threaded_server


class LinkUnavailable(Exception):
    pass


class FloorLink:
    def __init__(self, address):
        self.address = address

    def _exchange(self, path, request):
        try:
            status, payload = request_json(self.address, 'POST', path, request.identity())
            if status != 200:
                raise LinkUnavailable(f'floor returned {status}')
            value = payload['outcome']
            return FloorOutcome(**value) if value is not None else None
        except (OSError, HTTPException, ValueError, KeyError, TypeError) as exc:
            raise LinkUnavailable('floor result unavailable') from exc

    def deliver(self, request):
        return self._exchange('/deliver', request)

    def lookup(self, request):
        return self._exchange('/lookup', request)


class ReplyChannel:
    def __init__(self, drop_replies):
        self._scheduled = set(drop_replies)
        self._disconnected = set()
        self._lock = Lock()

    def disconnected(self, key):
        with self._lock:
            return key in self._disconnected

    def after_commit(self, key):
        with self._lock:
            if key in self._scheduled:
                self._scheduled.remove(key)
                self._disconnected.add(key)
            return key in self._disconnected


class FloorHandler(JsonHandler):
    def do_POST(self):
        try:
            if self.path not in ('/deliver', '/lookup'):
                raise Problem(404, 'unknown floor route')
            payload = self.read_object()
            scene = text(payload.get('scene'), 'scene')
            request = text(payload.get('request'), 'request')
            key = scene, request
            channel = self.server.channel
            if channel.disconnected(key):
                self.close_connection = True
                return
            with connection(self.server.database) as db:
                registered = read_request(db, scene, request)
                if registered.identity() != payload:
                    raise Problem(409, 'floor identity differs from the registered request')
                if self.path == '/deliver':
                    with write(db):
                        outcome = execute_command(db, **registered.identity())
                else:
                    outcome = read_outcome(db, scene, request)
            if self.path == '/deliver' and channel.after_commit(key):
                self.close_connection = True
                return
        except Problem as exc:
            self.reply(exc.status, {'error': exc.message})
        except sqlite3.Error:
            self.reply(503, {'error': 'floor database unavailable'})
        else:
            self.reply(200, {'outcome': asdict(outcome) if outcome is not None else None})


class FloorServer(ThreadingHTTPServer):
    def __init__(self, database, drop_replies):
        self.database = database
        self.channel = ReplyChannel(drop_replies)
        super().__init__(('127.0.0.1', 0), FloorHandler)


@contextmanager
def running_floor(database, drop_replies):
    with threaded_server(FloorServer(database, drop_replies)) as address:
        yield FloorLink(address)
