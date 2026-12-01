from dataclasses import dataclass

from program.clips import read_clip
from storage import MAX_POSITION, Problem, text


@dataclass(frozen=True)
class ClipRevision:
    clip: str
    revision: str
    beats: int


def save_revision(db, clip, revision, beats):
    read_clip(db, clip)
    revision = text(revision, 'revision')
    if type(beats) is not int or not 0 <= beats <= MAX_POSITION:
        raise Problem(422, 'revision length must be a supported nonnegative integer')
    db.execute('''
        INSERT INTO revisions VALUES (?, ?, ?)
        ON CONFLICT(clip, revision) DO NOTHING
    ''', (clip, revision, beats))
    saved = read_revision(db, clip, revision)
    if saved.beats != beats:
        raise Problem(409, 'revision already registered with a different length')
    return saved


def read_revision(db, clip, revision):
    row = db.execute('''
        SELECT clip, revision, beats FROM revisions WHERE clip = ? AND revision = ?
    ''', (clip, revision)).fetchone()
    if row is None:
        raise Problem(404, 'unknown clip or revision')
    return ClipRevision(**dict(row))
