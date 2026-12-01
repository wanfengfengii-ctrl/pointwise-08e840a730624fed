from report.book import find_scene_book
from program.revisions import save_revision
from storage import connection, write
from tests.support import RehearsalCase
from tests.test_program import selection


class CloseTests(RehearsalCase):
    def test_silent_scene_cannot_close_with_pending_order(self):
        self.restart('end-a')
        _, (a,) = self.occurrences('A')
        self.command('start-a', 'start', a)
        self.tick(1)
        self.command('end-a', 'end', a, 202)
        self.assertTrue(self.output().muted)
        failed = self.close(status=409)
        self.assertIsNone(failed['handoff'])
        self.assertEqual(failed['state'], 'open')
        self.assertEqual(failed['blockers'], {'requests': ['end-a'], 'occurrences': [], 'output': None})
        with connection(self.database) as db:
            self.assertIsNone(find_scene_book(db, self.scene))
        self.restart()
        self.order('end-a')
        self.assertEqual(self.close()['receipt']['request'], 'sign')

    def test_active_and_paused_occurrences_block_close_without_pending(self):
        _, (a, b) = self.occurrences('A', 'B')
        self.command('start-a', 'start', a)
        self.command('insert-b', 'interrupt', b)
        failed = self.close(status=409)
        self.assertIsNone(failed['handoff'])
        self.assertEqual(failed['blockers'], {
            'requests': [], 'output': b,
            'occurrences': [{'occurrence': a, 'state': 'paused'}, {'occurrence': b, 'state': 'active'}],
        })
        self.command('end-a', 'end', a)
        self.command('end-b', 'end', b)
        self.assertIsNotNone(self.close()['handoff'])

    def test_frozen_book_survives_revisions_and_reopen(self):
        issue, (a, b) = self.occurrences('A', 'B')
        self.command('start-a', 'start', a)
        self.tick(4)
        self.command('insert-b', 'interrupt', b)
        self.tick(1)
        self.command('end-b', 'end', b)
        self.tick(1)
        end_a = self.command('end-a', 'end', a)
        original = self.close()
        heard = original['book']['events']
        self.assertEqual([(row['sequence'], row['occurrence'], row['revision'], row['source_beat']) for row in heard],
                         [(1, a, 'a1', 1), (2, a, 'a1', 2), (3, a, 'a1', 3), (4, a, 'a1', 4),
                          (5, b, 'b1', 1), (6, a, 'a1', 5)])
        self.assertTrue(all(row['issue'] == issue for row in heard))
        self.assertEqual(heard[4]['section'], '带班')
        with connection(self.database) as db, write(db):
            save_revision(db, 'A', 'a2', 12)
        self.restart()
        self.assertEqual(self.get('/book', handoff=original['handoff']), original)
        self.assertEqual(self.close(), original)
        self.close('new-sign', status=409)
        self.get('/book', 404, handoff='unknown')
        self.assertEqual(self.command('end-a', 'end', a), end_a)
        self.queue(issue, 'A', status=409)
        self.tick(1, 409)
        self.assertEqual(len(self.events()), 6)

    def test_early_end_and_queued_occurrence_have_unplayed_coverage(self):
        issue = self.publish([selection('A', 'a1', ('前句', 1, 2), ('回声', 2, 3))])['issue']
        a, next_a = (self.queue(issue, 'A')['occurrence'] for _ in range(2))
        self.command('start-a', 'start', a)
        self.assert_heard(self.tick(2), [(a, 1), (a, 2)])
        self.command('end-a', 'end', a)
        signed = self.close()
        self.assertEqual(self.get('/book', handoff=signed['handoff']), signed)
        body = signed['book']
        self.assertEqual(len(body['events']), 2)
        coverage = {item['occurrence']: item for item in body['coverage']}
        self.assertEqual(coverage[a]['played_positions'], [1, 2])
        self.assertEqual(coverage[a]['unplayed'], [
            {'section': '回声', 'first_position': 3, 'last_position': 4, 'first_beat': 2, 'last_beat': 3},
        ])
        self.assertEqual(coverage[next_a]['played_positions'], [])
        self.assertEqual(coverage[next_a]['unplayed'], [
            {'section': '前句', 'first_position': 1, 'last_position': 2, 'first_beat': 1, 'last_beat': 2},
            {'section': '回声', 'first_position': 3, 'last_position': 4, 'first_beat': 2, 'last_beat': 3},
        ])
