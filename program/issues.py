from dataclasses import asdict, dataclass
import json

from program.layouts import ClipLayout, compile_layout, load_layout
from program.revisions import read_revision
from storage import MAX_POSITION, Problem, text


@dataclass(frozen=True)
class PublishedIssue:
    issue: int
    title: str
    clips: tuple[ClipLayout, ...]


def publish(db, title, clips):
    title = text(title, 'title')
    if not isinstance(clips, list) or not clips:
        raise Problem(422, 'an issue needs at least one clip')
    layouts = {}
    for entry in clips:
        if not isinstance(entry, dict):
            raise Problem(422, 'each clip selection must be an object')
        clip = text(entry.get('clip'), 'clip')
        revision = text(entry.get('revision'), 'revision')
        if clip in layouts:
            raise Problem(422, 'put all ranges for a clip in one selection')
        source = read_revision(db, clip, revision)
        ranges = entry.get('ranges')
        try:
            layout = compile_layout(clip, revision, source.beats, ranges)
        except ValueError as exc:
            raise Problem(422, str(exc)) from exc
        if layout.length > MAX_POSITION:
            raise Problem(422, 'layout exceeds the supported playback position range')
        for span in layout.spans:
            text(span.name, 'range name')
        layouts[clip] = layout
    result = tuple(layouts.values())
    encoded = json.dumps([asdict(layout) for layout in result])
    cursor = db.execute('INSERT INTO issues(title, layouts) VALUES (?, ?)', (title, encoded))
    return PublishedIssue(cursor.lastrowid, title, result)


def read_issue(db, issue):
    row = db.execute('SELECT title, layouts FROM issues WHERE issue = ?', (issue,)).fetchone()
    if row is None:
        raise Problem(404, 'unknown issue')
    layouts = tuple(load_layout(raw) for raw in json.loads(row['layouts']))
    return PublishedIssue(issue, row['title'], layouts)


def read_clip_layout(db, issue, clip):
    for layout in read_issue(db, issue).clips:
        if layout.clip == clip:
            return layout
    raise Problem(404, 'clip is not in the issue')
