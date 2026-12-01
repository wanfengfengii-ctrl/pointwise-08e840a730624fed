from dataclasses import dataclass
import json

from storage import Problem


@dataclass(frozen=True)
class ClosingBook:
    handoff: str
    receipt: dict
    book: dict

    def response(self):
        return {'handoff': self.handoff, 'receipt': self.receipt, 'book': self.book}


def freeze_book(db, scene, request, body):
    number = db.execute('SELECT coalesce(max(number), 0) + 1 FROM closing_books').fetchone()[0]
    handoff = f'book-{number}'
    receipt = {'scene': scene, 'request': request, 'handoff': handoff, 'state': 'signed'}
    signed = ClosingBook(handoff, receipt, body)
    db.execute('INSERT INTO closing_books VALUES (?, ?, ?, ?, ?)',
               (number, handoff, scene, request, json.dumps(signed.response())))
    return signed


def find_scene_book(db, scene):
    row = db.execute('SELECT payload FROM closing_books WHERE scene = ?', (scene,)).fetchone()
    return ClosingBook(**json.loads(row['payload'])) if row is not None else None


def find_signed_book(db, handoff):
    row = db.execute('SELECT payload FROM closing_books WHERE handoff = ?', (handoff,)).fetchone()
    return ClosingBook(**json.loads(row['payload'])) if row is not None else None


def require_open_scene(db, scene):
    exists = db.execute('SELECT 1 FROM closing_books WHERE scene = ?', (scene,)).fetchone()
    if exists is not None:
        raise Problem(409, 'scene is signed')
