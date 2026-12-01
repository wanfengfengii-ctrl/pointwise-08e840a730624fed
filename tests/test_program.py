from desk.service import initialize_rehearsal
from program.clips import register_clip
from program.issues import read_issue
from program.revisions import read_revision, save_revision
from storage import connection, write
from tests.support import RehearsalCase


def selection(clip, revision, *ranges):
    return {'clip': clip, 'revision': revision, 'ranges': [
        {'name': name, 'first': first, 'last': last} for name, first, last in ranges
    ]}


class ProgramTests(RehearsalCase):
    def add_revision(self, clip, revision, beats):
        with connection(self.database) as db, write(db):
            register_clip(db, clip, f'录段 {clip}')
            save_revision(db, clip, revision, beats)

    def test_published_revision_survives_new_revision(self):
        self.add_revision('D', 'd1', 4)
        issue = self.publish([selection('D', 'd1', ('旧区', 2, 4))])
        self.add_revision('D', 'd2', 2)
        with connection(self.database) as db:
            published = read_issue(db, issue['issue'])
        self.assertEqual((published.clips[0].revision, published.clips[0].length), ('d1', 3))
        queued = self.queue(issue['issue'], 'D')
        self.assertEqual(queued['layout'], issue['clips'][0])
        self.command('play', 'start', queued['occurrence'])
        emitted = self.tick(3)['events']
        self.assertEqual([(row['revision'], row['section'], row['position'], row['source_beat']) for row in emitted],
                         [('d1', '旧区', 1, 2), ('d1', '旧区', 2, 3), ('d1', '旧区', 3, 4)])

    def test_layout_keeps_gaps_and_repeated_source_beats(self):
        issue = self.publish()
        a = issue['clips'][0]
        self.assertEqual(a['length'], 7)
        self.assertEqual([(span['start_position'], span['end_position']) for span in a['spans']], [(1, 5), (6, 7)])
        target = self.queue(issue['issue'], 'A')['occurrence']
        self.command('play-a', 'start', target)
        self.assert_heard(self.tick(7), [(target, beat) for beat in (1, 2, 3, 4, 5, 7, 8)])

        repeated = self.publish([selection('B', 'b1', ('首选', 2, 3), ('重读', 2, 2))])
        target = self.queue(repeated['issue'], 'B')['occurrence']
        self.command('play-b', 'start', target)
        emitted = self.tick(3)['events']
        self.assertEqual([(event['position'], event['source_beat'], event['section']) for event in emitted],
                         [(1, 2, '首选'), (2, 3, '首选'), (3, 2, '重读')])

    def test_invalid_range_does_not_partly_publish(self):
        self.add_revision('D', 'd1', 4)
        self.add_revision('E', 'e1', 0)
        original = self.publish([selection('D', 'd1', ('有效', 2, 4))])
        valid = ('先行合法', 1, 2)
        for first, last in [(2, 5), (3, 2), (0, 2), (None, 2), (1, None), (True, 2), (1, 2.0), ('1', 2)]:
            with self.subTest(first=first, last=last):
                self.publish([selection('D', 'd1', valid, ('非法', first, last))], status=422)
        self.publish([selection('D', 'd1')], status=422)
        self.publish([selection('D', 'd1', valid), selection('E', 'e1', ('空片', 1, 1))], status=422)
        self.restart()
        self.queue(original['issue'] + 1, 'D', status=404)
        self.assertEqual(self.queue(original['issue'], 'D')['layout'], original['clips'][0])

    def test_independent_queue_uses_fixed_issue_layout(self):
        issue = self.publish()['issue']
        first = self.queue(issue, 'B')
        second = self.queue(issue, 'B')
        self.assertNotEqual(first['occurrence'], second['occurrence'])
        self.assertEqual(first['layout'], second['layout'])
        self.assertEqual(second['state'], 'queued')
        self.queue(issue + 1, 'B', status=404)
        self.queue(issue, 'missing', status=404)

    def test_seed_reopen_preserves_custom_revision(self):
        self.add_revision('D', 'user1', 5)
        published = self.publish([selection('D', 'user1', ('用户区', 3, 5))])
        initialize_rehearsal(self.database)
        self.restart()
        with connection(self.database) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM seeded').fetchone()[0], 1)
            self.assertEqual(db.execute('SELECT count(*) FROM revisions').fetchone()[0], 4)
            self.assertEqual(read_revision(db, 'A', 'a1').beats, 8)
            self.assertEqual(read_revision(db, 'D', 'user1').beats, 5)
        self.assertEqual(self.queue(published['issue'], 'D')['layout'], published['clips'][0])
        updated = self.publish([selection('D', 'user1', ('后续发行', 2, 2))])
        self.assertEqual(updated['clips'][0]['revision'], 'user1')
