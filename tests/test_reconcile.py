from floor.decisions import read_outcome
from storage import connection
from tests.support import RehearsalCase


class ReconcileTests(RehearsalCase):
    def test_lost_reply_read_back_by_original_order_after_restart(self):
        self.restart('end-b')
        _, (a, b) = self.occurrences('A', 'B')
        self.command('start-a', 'start', a)
        self.assert_heard(self.tick(4), [(a, 1), (a, 2), (a, 3), (a, 4)])
        self.command('insert-b', 'interrupt', b)
        pending = self.command('end-b', 'end', b, 202)
        self.assertEqual(pending['state'], 'pending')
        self.assertNotIn('resumed', pending)
        self.assertEqual(self.order('end-b', 202), pending)
        self.assert_heard(self.tick(1), [(a, 5)])
        before = self.events()
        self.restart()
        receipt = self.order('end-b')
        self.assertEqual((receipt['ended'], receipt['resumed'], receipt['first_beat']), (b, a, 5))
        self.assertEqual(self.command('end-b', 'end', b), receipt)
        self.command('end-b', 'end', a, 409)
        self.command('end-b', 'start', b, 409)
        self.assertEqual(self.order('end-b'), receipt)
        self.assertEqual(self.events(), before)

    def test_nested_receipt_after_restart(self):
        self.restart('end-c')
        issue, a, b, c = self.nested()
        self.command('end-b', 'end', b)
        b2 = self.queue(issue, 'B')['occurrence']
        pending = self.command('end-c', 'end', c, 202)
        self.assertEqual(self.order('end-c', 202), pending)
        self.command('end-c', 'end', b2, 409)
        with connection(self.database) as db:
            original = read_outcome(db, self.scene, 'end-c')
        self.assertEqual((original.ended, original.resumed, original.first_beat), (c, a, 5),
                         'nested_exit_floor_receipt')
        added = self.tick(1)['events']
        self.assertEqual([(row['sequence'], row['occurrence'], row['source_beat']) for row in added],
                         [(7, a, 5)], 'nested_exit_audio')
        self.assertEqual(self.floor_occurrence(b).state, 'ended')
        self.assertIsNone(self.floor_occurrence(b2))
        before = self.events()
        self.restart()
        recovered = self.command('end-c', 'end', c)
        self.assertEqual((recovered['ended'], recovered['resumed'], recovered['first_beat']), (c, a, 5),
                         'nested_exit_desk_receipt')
        self.command('end-c', 'end', b2, 409)
        self.assertEqual(self.order('end-c'), recovered)
        self.assertEqual(self.events(), before)
        self.assertIsNone(self.floor_occurrence(b2))

    def test_end_targets_original_even_if_same_clip_is_already_queued(self):
        issue, a, b, c = self.nested()
        b2 = self.queue(issue, 'B')['occurrence']
        receipt = self.command('end-b', 'end', b)
        self.assertEqual(receipt['ended'], b)
        self.assertEqual(self.floor_occurrence(b).state, 'ended')
        self.assertEqual(self.output().occurrence, c)
        self.assertIsNone(self.floor_occurrence(b2))
        self.command('end-c', 'end', c)
        self.assert_heard(self.tick(1), [(a, 5)])
