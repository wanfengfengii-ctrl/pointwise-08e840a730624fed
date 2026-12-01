from tests.support import RehearsalCase
from tests.test_program import selection


class LiveTests(RehearsalCase):
    def test_same_clip_has_independent_playback(self):
        _, (a, another) = self.occurrences('A', 'A')
        receipt = self.command('start', 'start', a)
        self.assert_heard(self.tick(2), [(a, 1), (a, 2)])
        self.assertIsNone(self.floor_occurrence(another))
        self.assertEqual(self.command('start', 'start', a), receipt)
        self.assertEqual(len(self.events()), 2)

    def test_invalid_tick_does_not_move_output(self):
        _, (a,) = self.occurrences('A')
        self.command('start', 'start', a)
        before = self.output()
        for value in (None, True, False, 0, -1, 2.5, '2'):
            with self.subTest(value=value):
                self.tick(value, 422)
                self.assertEqual(self.output(), before)
                self.assertEqual(self.events(), [])
        self.assert_heard(self.tick(1), [(a, 1)])

    def test_illegal_occurrence_states_and_live_order(self):
        _, (a, b) = self.occurrences('A', 'B')
        self.command('no-top', 'interrupt', b, 409)
        self.command('queued-end', 'end', b, 409)
        self.command('unknown-target', 'start', 300, 409)
        self.command('start-a', 'start', a)
        self.command('already-playing', 'start', b, 409)
        self.command('same-target', 'interrupt', a, 409)
        self.assertEqual(self.order('already-playing', 409)['state'], 'confirmed')
        self.order('unknown-request', 404)
        self.assert_heard(self.tick(1), [(a, 1)])
        self.command('end-a', 'end', a)
        self.command('ended-again', 'end', a, 409)
        self.command('no-top', 'interrupt', b, 409)
        self.assertEqual(len(self.events()), 1)

    def test_single_interruption_resumes_next_unplayed_beat(self):
        _, (a, b) = self.occurrences('A', 'B')
        self.command('a', 'start', a)
        self.assert_heard(self.tick(4), [(a, 1), (a, 2), (a, 3), (a, 4)])
        self.command('b', 'interrupt', b)
        self.assert_heard(self.tick(1), [(b, 1)])
        receipt = self.command('end-b', 'end', b)
        self.assertEqual((receipt['ended'], receipt['resumed'], receipt['first_beat']), (b, a, 5))
        self.assertEqual(len(self.events()), 5)
        self.assert_heard(self.tick(2), [(a, 5), (a, 7)])

    def test_exhaustion_orders_cross_occurrence_step_by_actual_sequence(self):
        issue = self.publish([
            selection('A', 'a1', ('正段', 1, 2)),
            selection('B', 'b1', ('单拍', 3, 3)),
        ])['issue']
        a, b = (self.queue(issue, clip)['occurrence'] for clip in ('A', 'B'))
        self.command('a', 'start', a)
        self.assert_heard(self.tick(1), [(a, 1)])
        self.command('b', 'interrupt', b)
        update = self.tick(6)
        self.assert_heard(update, [(b, 3), (a, 2)])
        self.assertEqual([event['sequence'] for event in update['events']], [2, 3])
        self.assertEqual([(event.sequence, event.occurrence, event.source_beat) for event in self.events()],
                         [(1, a, 1), (2, b, 3), (3, a, 2)])
        self.assertTrue(update['output']['muted'])
        self.assertEqual(self.floor_occurrence(a).state, 'ended')
        self.assertEqual(self.floor_occurrence(b).state, 'ended')

    def test_retired_parent_is_skipped_and_top_keeps_playing(self):
        issue, a, b, c = self.nested(play_c=False)
        self.command('end-b', 'end', b)
        b2 = self.queue(issue, 'B')['occurrence']
        self.assert_heard(self.tick(1), [(c, 1)])
        finish = self.command('end-c', 'end', c)
        self.assertEqual((finish['ended'], finish['resumed'], finish['first_beat']), (c, a, 5))
        self.assert_heard(self.tick(1), [(a, 5)])
        self.assertEqual(self.floor_occurrence(b).state, 'ended')
        self.assertIsNone(self.floor_occurrence(b2))

    def test_eligible_direct_parent_then_original_ancestor(self):
        _, a, b, c = self.nested()
        finish = self.command('end-c', 'end', c)
        self.assertEqual((finish['resumed'], finish['first_beat']), (b, 2))
        self.assert_heard(self.tick(1), [(b, 2)])
        finish = self.command('end-b', 'end', b)
        self.assertEqual((finish['resumed'], finish['first_beat']), (a, 5))
        self.assert_heard(self.tick(1), [(a, 5)])

    def test_no_eligible_ancestor_leaves_silence(self):
        _, a, b, c = self.nested()
        self.command('end-a', 'end', a)
        self.command('end-b', 'end', b)
        finish = self.command('end-c', 'end', c)
        self.assertEqual((finish['resumed'], finish['first_position'], finish['first_beat']), (None, None, None))
        state = self.tick(2)
        self.assert_heard(state, [])
        self.assertTrue(state['output']['muted'])
        self.assertEqual(len(self.events()), 6)

    def test_natural_exit_also_skips_retired_parent(self):
        _, a, b, c = self.nested()
        self.command('end-b', 'end', b)
        self.assert_heard(self.tick(2), [(c, 2), (a, 5)])
        self.assertEqual(self.output().source_beat, 7)
        self.assertEqual(self.floor_occurrence(b).state, 'ended')
