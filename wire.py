from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler
import json
from threading import Thread

from storage import Problem


class JsonHandler(BaseHTTPRequestHandler):
    def read_object(self):
        try:
            length = int(self.headers.get('Content-Length', ''))
            if length < 0:
                raise ValueError('negative length')
            data = json.loads(self.rfile.read(length))
        except (ValueError, UnicodeError) as exc:
            raise Problem(422, 'expected a JSON object') from exc
        if not isinstance(data, dict):
            raise Problem(422, 'expected a JSON object')
        return data

    def reply(self, status, value):
        content = json.dumps(value, ensure_ascii=True).encode('ascii')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_request(self, code='-', size='-'):
        # Keep normal replies out of the business output printed by clients.
        return None


def request_json(address, method, path, payload=None):
    headers = {}
    body = None
    if payload is not None:
        body = json.dumps(payload).encode('ascii')
        headers['Content-Type'] = 'application/json'
    client = HTTPConnection(*address, timeout=10)
    try:
        client.request(method, path, body, headers)
        response = client.getresponse()
        return response.status, json.loads(response.read())
    finally:
        client.close()


@contextmanager
def threaded_server(server):
    with server:
        worker = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05})
        worker.start()
        try:
            yield server.server_address
        finally:
            server.shutdown()
            worker.join()
