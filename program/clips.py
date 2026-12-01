from dataclasses import dataclass

from storage import Problem, text


@dataclass(frozen=True)
class Clip:
    clip: str
    title: str


def register_clip(db, clip, title):
    clip = text(clip, 'clip')
    title = text(title, 'title')
    db.execute('INSERT INTO clips VALUES (?, ?) ON CONFLICT(clip) DO NOTHING', (clip, title))
    saved = read_clip(db, clip)
    if saved.title != title:
        raise Problem(409, 'clip already registered with a different title')
    return saved


def read_clip(db, clip):
    row = db.execute('SELECT clip, title FROM clips WHERE clip = ?', (clip,)).fetchone()
    if row is None:
        raise Problem(404, 'unknown clip')
    return Clip(**dict(row))
