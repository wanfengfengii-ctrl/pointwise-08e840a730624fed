from contextlib import contextmanager
import sqlite3


MAX_POSITION = (1 << 63) - 2


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def text(value, field):
    if isinstance(value, str) and value.strip():
        try:
            value.encode('utf-8')
        except UnicodeError:
            pass
        else:
            return value
    raise Problem(422, f'{field} must be nonempty Unicode text')


def identifier(value, field):
    if type(value) is not int or not 1 <= value <= MAX_POSITION:
        raise Problem(422, f'{field} must be a positive integer identifier')
    return value


@contextmanager
def connection(path):
    db = sqlite3.connect(path, isolation_level=None, timeout=10)
    try:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
        yield db
    finally:
        db.close()


@contextmanager
def write(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def create_schema(db):
    db.executescript('''
        CREATE TABLE IF NOT EXISTS seeded (
            id INTEGER PRIMARY KEY CHECK (id = 1)
        );
        CREATE TABLE IF NOT EXISTS clips (
            clip TEXT PRIMARY KEY, title TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS revisions (
            clip TEXT NOT NULL REFERENCES clips(clip), revision TEXT NOT NULL,
            beats INTEGER NOT NULL CHECK (beats >= 0), PRIMARY KEY (clip, revision)
        );
        CREATE TABLE IF NOT EXISTS issues (
            issue INTEGER PRIMARY KEY, title TEXT NOT NULL, layouts TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS queue_items (
            scene TEXT NOT NULL, occurrence INTEGER NOT NULL,
            issue INTEGER NOT NULL REFERENCES issues(issue), clip TEXT NOT NULL,
            PRIMARY KEY (scene, occurrence)
        );
        CREATE TABLE IF NOT EXISTS commands (
            scene TEXT NOT NULL, request TEXT NOT NULL, action TEXT NOT NULL,
            occurrence INTEGER NOT NULL, state TEXT NOT NULL
                CHECK (state IN ('registered', 'pending', 'confirmed')),
            PRIMARY KEY (scene, request)
        );
        CREATE TABLE IF NOT EXISTS floor_outcomes (
            scene TEXT NOT NULL, request TEXT NOT NULL, result TEXT NOT NULL,
            PRIMARY KEY (scene, request),
            FOREIGN KEY (scene, request) REFERENCES commands(scene, request)
        );
        CREATE TABLE IF NOT EXISTS desk_receipts (
            scene TEXT NOT NULL, request TEXT NOT NULL, result TEXT NOT NULL,
            PRIMARY KEY (scene, request),
            FOREIGN KEY (scene, request) REFERENCES commands(scene, request)
        );
        CREATE TABLE IF NOT EXISTS floor_occurrences (
            scene TEXT NOT NULL, occurrence INTEGER NOT NULL,
            state TEXT NOT NULL CHECK (state IN ('active', 'paused', 'ended')),
            PRIMARY KEY (scene, occurrence),
            FOREIGN KEY (scene, occurrence) REFERENCES queue_items(scene, occurrence)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS one_active_per_scene
            ON floor_occurrences(scene) WHERE state = 'active';
        CREATE TABLE IF NOT EXISTS interruptions (
            scene TEXT NOT NULL, child INTEGER NOT NULL, parent INTEGER NOT NULL,
            saved_position INTEGER NOT NULL CHECK (saved_position > 0),
            PRIMARY KEY (scene, child), CHECK (child <> parent),
            FOREIGN KEY (scene, child) REFERENCES floor_occurrences(scene, occurrence),
            FOREIGN KEY (scene, parent) REFERENCES floor_occurrences(scene, occurrence)
        );
        CREATE TABLE IF NOT EXISTS cursors (
            scene TEXT NOT NULL, occurrence INTEGER NOT NULL,
            next_position INTEGER NOT NULL CHECK (next_position > 0),
            PRIMARY KEY (scene, occurrence),
            FOREIGN KEY (scene, occurrence) REFERENCES floor_occurrences(scene, occurrence)
        );
        CREATE TABLE IF NOT EXISTS output_bindings (
            scene TEXT PRIMARY KEY, occurrence INTEGER NOT NULL,
            FOREIGN KEY (scene, occurrence) REFERENCES cursors(scene, occurrence)
        );
        CREATE TABLE IF NOT EXISTS audio_events (
            scene TEXT NOT NULL, sequence INTEGER NOT NULL, occurrence INTEGER NOT NULL,
            issue INTEGER NOT NULL REFERENCES issues(issue), clip TEXT NOT NULL,
            revision TEXT NOT NULL, section TEXT NOT NULL, position INTEGER NOT NULL,
            source_beat INTEGER NOT NULL,
            PRIMARY KEY (scene, sequence), UNIQUE (scene, occurrence, position),
            FOREIGN KEY (scene, occurrence) REFERENCES cursors(scene, occurrence),
            FOREIGN KEY (clip, revision) REFERENCES revisions(clip, revision)
        );
        CREATE TABLE IF NOT EXISTS closing_books (
            number INTEGER PRIMARY KEY, handoff TEXT NOT NULL UNIQUE,
            scene TEXT NOT NULL UNIQUE, request TEXT NOT NULL, payload TEXT NOT NULL
        );
    ''')
