"""双剪本合练的 HTTP 契约及样例。

POST /paired-rehearsal 使用 scene、left、right 和 anchor。left、right 是同场的两个不同候播任次号。anchor 是按左右排列的两个正整数布局拍位。两席都还未开播，且场内只有这两个候播任次时可申请。两个指定位置的录段、修订和源拍都须相同，发行号和具名区可以不同。每场开一组，成功返回 201 和组号 group。

GET /paired-rehearsal?scene=… 成功返回 200，字段为 group、policy、anchor、next_positions 和 shared_sequence。口径 policy 为 wait 或 assist。next_positions 按左右排列，已走完的一席为 null。shared_sequence 在尚未共听时为 null，办成后为实际出声序号。查询无步进效果。

POST /paired-step 使用 scene、lane、request、expected_position。lane 为 left 或 right。请求号在组内绑定发令席和预计布局拍位。200 回报 sequence、credits、next_positions。sequence 是实际声的原序号。credits 列每个获计认的 occurrence 和 position。next_positions 是办理时两席的续点。独听和代播各只计实际推进的一席，共听计两席。等候返回 202，needed 含欠拍席 lane 及其当前 position，现场进度不动。另一席凭自己的指定旧拍位领取已发生的共听时，原实播序号及计认照领，两席进度不动。待办同参可续，成功同参复领原响应，原号异参返回 409。其他过期拍位或业务失格返回 409，未知场、组或任次返回 404，字段或类型无效返回 422。

合练场禁止普通 /queue、/command 和 /tick。仍沿 /close 签场记及 /book 查原件。任意一席未走完时，/close 返回 409 且 handoff 为空。合练场记沿用 book.events 的 sequence 和 source_beat 及 book.coverage 的 played_positions，在唯一的共听事件上用 credits 列两个计认拍位。普通场和旧场记沿原格式。

样例在两份 A/a1 发行分别选源拍 [2,2,3] 和 [1,2,4]，以 anchor=[2,2] 开组。左席先走一拍。等候时由右席走一拍，代播时用左席的共听请求走右席那一拍。由任一席办理共听，对席取同一依据，再各走尾拍。应实际听到 [2,1,2,3,4]，第 3 声计认两个第 2 拍。

python3 -B paired_fixture.py control 走普通场的真实 HTTP 对照。python3 -B paired_fixture.py paired 核验合练版接口。两者的业务断言失败均为非零退出。原 check_project.py 和运行清单可照常使用。
"""
from json import dumps
import sys
import unittest

from program.revisions import save_revision
from storage import connection, write
from tests.support import RehearsalCase
from tests.test_program import selection


class PairFixture(RehearsalCase):
    def queue_pair(self, right_revision="a1"):
        queued = []
        for lane, revision, beats in (
            ("left", "a1", (2, 2, 3)), ("right", right_revision, (1, 2, 4)),
        ):
            ranges = [(f"{lane}-{position}", beat, beat) for position, beat in enumerate(beats, 1)]
            published = self.publish([selection("A", revision, *ranges)])
            queued.append(self.queue(published["issue"], "A"))
        return queued

    def open_pair(self, left, right, status=201):
        return self.post("/paired-rehearsal", dict(scene=self.scene, left=left["occurrence"],
                         right=right["occurrence"], anchor=[2, 2]), status)

    def group(self, status=200):
        return self.get("/paired-rehearsal", status, scene=self.scene)

    def step(self, lane, request, position, status=200):
        return self.post("/paired-step", dict(scene=self.scene, lane=lane, request=request,
                         expected_position=position), status)

    def assert_step(self, receipt, sequence, credits, next_positions):
        self.assertEqual(receipt["sequence"], sequence)
        actual = [(entry["occurrence"], entry["position"]) for entry in receipt["credits"]]
        self.assertCountEqual(actual, credits)
        self.assertEqual(receipt["next_positions"], next_positions)

    def test_control(self):
        left, right = self.queue_pair()
        for item in (left, right):
            occurrence = item["occurrence"]
            self.command(f"start-{occurrence}", "start", occurrence)
            self.tick(3)
        book = self.close()["book"]
        source_beats = [row["source_beat"] for row in book["events"]]
        coverage = [row["played_positions"] for row in book["coverage"]]
        self.assertEqual(source_beats, [2, 2, 3, 1, 2, 4])
        self.assertEqual(coverage, [[1, 2, 3], [1, 2, 3]])
        print(dumps(dict(source_beats=source_beats, coverage=coverage)))

    def exercise(self, winner):
        left, right = self.queue_pair()
        left_id, right_id = left["occurrence"], right["occurrence"]
        opened = self.open_pair(left, right)
        state = self.group()
        self.assertEqual(state["group"], opened["group"])
        self.assertEqual(state["anchor"], [2, 2])
        self.assertEqual(state["next_positions"], [1, 1])
        self.assertIsNone(state["shared_sequence"])
        policy = state["policy"]
        self.assertIn(policy, ("wait", "assist"))
        self.queue(left["issue"], "A", 409)
        self.command("ordinary-start", "start", left_id, 409)
        self.tick(1, 409)
        self.assert_step(self.step("left", "intro-left", 1), 1, [(left_id, 1)], [2, 1])
        if policy == "wait":
            waiting = self.step("left", "early", 2, 202)
            self.assertEqual(waiting["needed"], {"lane": "right", "position": 1})
            self.assertEqual(self.group()["next_positions"], [2, 1])
            self.step("right", "early", 1, 409)
            self.assert_step(self.step("right", "intro-right", 1), 2, [(right_id, 1)], [2, 2])
            left_request = "early"
            self.restart()
        else:
            assisted = self.step("left", "early", 2)
            self.assert_step(assisted, 2, [(right_id, 1)], [2, 2])
            self.restart()
            self.assertEqual(self.step("left", "early", 2), assisted)
            left_request = "share-left"

        self.assertEqual(self.group()["next_positions"], [2, 2])
        self.assertIsNone(self.group()["shared_sequence"])
        self.assertIsNone(self.close(status=409)["handoff"])
        requests = {"left": left_request, "right": "share-right"}
        other = "right" if winner == "left" else "left"
        credits = [(left_id, 2), (right_id, 2)]
        first = self.step(winner, requests[winner], 2)
        self.assert_step(first, 3, credits, [3, 3])
        self.restart()
        self.assertEqual(self.step(winner, requests[winner], 2), first)
        self.assert_step(self.step(other, requests[other], 2), 3, credits, [3, 3])
        self.step(other, requests[other], 3, 409)
        self.step("left", "old-intro", 1, 409)
        self.assertEqual(self.group()["shared_sequence"], 3)
        self.assertEqual(self.group()["next_positions"], [3, 3])
        self.assert_step(self.step("left", "tail-left", 3), 4, [(left_id, 3)], [None, 3])
        self.assertIsNone(self.close(status=409)["handoff"])
        self.assert_step(self.step("right", "tail-right", 3), 5, [(right_id, 3)], [None, None])
        signed = self.close()
        book = signed["book"]
        source_beats = [row["source_beat"] for row in book["events"]]
        coverage = [row["played_positions"] for row in book["coverage"]]
        self.assertEqual(source_beats, [2, 1, 2, 3, 4])
        self.assertEqual(coverage, [[1, 2, 3], [1, 2, 3]])
        shared = [row for row in book["events"] if len(row.get("credits", [])) == 2]
        self.assertEqual([row["sequence"] for row in shared], [3])
        self.assertCountEqual([(entry["occurrence"], entry["position"])
                               for entry in shared[0]["credits"]], credits)
        self.restart()
        self.assertEqual(self.get("/book", handoff=signed["handoff"]), signed)
        self.assertEqual(self.step(winner, requests[winner], 2), first)
        print(dumps(dict(policy=policy, winner=winner, source_beats=source_beats,
                         shared_sequence=shared[0]["sequence"], credits=credits, coverage=coverage)))

    def test_left_first(self):
        self.exercise("left")

    def test_right_first(self):
        self.exercise("right")

    def test_same_beat_different_revision(self):
        with connection(self.database) as db, write(db):
            save_revision(db, "A", "other-revision", 8)
        left, right = self.queue_pair("other-revision")
        self.open_pair(left, right, 409)
        self.group(404)


def main():
    cases = {"control": ["test_control"], "paired": ["test_left_first", "test_right_first",
             "test_same_beat_different_revision"]}
    if len(sys.argv) != 2 or sys.argv[1] not in cases:
        print("usage: python3 -B paired_fixture.py {control|paired}", file=sys.stderr)
        return 2
    suite = unittest.TestSuite(PairFixture(name) for name in cases[sys.argv[1]])
    return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
