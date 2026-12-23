"""The runner of the regression suite: order, outcomes, coverage, exit code."""
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(1, str(REPO / "shared" / "regression"))

import walk  # noqa: E402


class FakeSandbox:
    def __init__(self):
        self.snapshots = {}

    def snapshot(self, name):
        self.snapshots[name] = name


def fail(*_):
    raise walk.Failure("expected x, got y")


def ok(*_):
    return None


def rows(steps, live_checks, ai=None, ids=("a", "b"), manual={}):
    return walk.walk(list(ids), FakeSandbox(), ai, steps, live_checks, manual)


class WalkTests(unittest.TestCase):
    def test_a_failed_line_does_not_stop_the_run(self):
        self.assertEqual([r.outcome for r in rows({"a": fail, "b": ok}, {})], ["failed", "passed"])

    def test_later_failures_are_marked(self):
        got = rows({"a": fail, "b": fail}, {})
        self.assertEqual(got[0].note, "expected x, got y")
        self.assertIn("after a failure", got[1].note)

    def test_any_other_error_is_a_failure_with_its_type(self):
        def broken(sandbox):
            raise KeyError("k")
        self.assertEqual(rows({"a": broken}, {}, ids=("a",))[0].note, "KeyError: 'k'")

    def test_without_ai_the_ai_parts_are_never_passed_silently(self):
        got = rows({"a": ok}, {"a": (ok, None), "b": (ok, None)})
        self.assertEqual([(r.outcome, r.note) for r in got],
                         [("passed", "the AI part needs --ai"), ("needs --ai", "")])

    def test_a_line_without_a_scenario_is_never_passed(self):
        got = rows({}, {}, ids=("a",))
        self.assertEqual((got[0].outcome, got[0].note), ("failed", "no scenario and not marked manual"))

    def test_a_manual_line(self):
        got = rows({}, {}, ids=("a",), manual={"a": "look at the panel"})
        self.assertEqual((got[0].outcome, got[0].note), ("manual", "look at the panel"))

    def test_with_ai_the_check_runs_on_the_snapshot_and_its_note_is_kept(self):
        seen = []

        def check(folder, ai):
            seen.append(folder)
            return "not all is checked"

        def step_with_snapshot(sandbox):
            sandbox.snapshot("early")

        got = rows({"a": step_with_snapshot, "b": ok}, {"a": (check, "early"), "b": (check, None)}, ai=object())
        self.assertEqual(seen, ["early", "b"])
        self.assertEqual((got[0].outcome, got[0].note), ("passed", "not all is checked"))

    def test_a_check_that_could_not_be_tried_is_not_run(self):
        def limit(*_):
            raise walk.NotRun("usage limit")
        got = rows({"a": ok}, {"a": (limit, None)}, ai=object(), ids=("a",))
        self.assertEqual((got[0].outcome, got[0].note, walk.exit_code(got)), ("not run", "usage limit", 2))

    def test_a_snapshot_never_taken_is_not_run(self):
        got = rows({"a": ok}, {"a": (ok, "gone")}, ai=object(), ids=("a",))
        self.assertEqual(got[0].outcome, "not run")

    def test_exit_codes(self):
        self.assertEqual(walk.exit_code([walk.Row("a", "passed"), walk.Row("b", "needs --ai")]), 0)
        self.assertEqual(walk.exit_code([walk.Row("a", "not run"), walk.Row("b", "failed")]), 1)

    def test_coverage(self):
        self.assertEqual(walk.coverage(["a", "c"], {"a": ok, "gone": ok}, {}, {}),
                         ["c has no scenario and is not marked manual", "gone has a scenario and no checklist line"])
        self.assertEqual(walk.coverage(["a", "b"], {}, {"a": (ok, None)}, {"b": "eyes"}), [])

    def test_report_has_a_row_per_line(self):
        text = walk.report([walk.Row("a", "passed"), walk.Row("b", "failed", "x\ny | z")])
        self.assertIn("| a | passed |", text)
        self.assertIn("| b | failed | x y / z |", text)

    def test_parallel_live_checks_preserve_order_and_report_progress(self):
        import threading
        barrier = threading.Barrier(2, timeout=5)
        seen = []

        def parallel_ok(*_):
            barrier.wait()
            return "done"

        def parallel_fail(*_):
            barrier.wait()
            raise walk.Failure("boom")

        def progress(check_id, state, elapsed):
            seen.append((check_id, state))

        got = walk.walk(["a", "b", "c"], FakeSandbox(), ai=object(),
                        steps={}, live_checks={"a": (parallel_fail, None), "b": (parallel_ok, None),
                                               "c": (fail, None)},
                        manual={}, jobs=2, progress=progress)
        self.assertEqual([(r.id, r.outcome) for r in got], [("a", "failed"), ("b", "passed"), ("c", "failed")])
        self.assertEqual(got[0].note, "boom")
        self.assertIn("after a failure", got[2].note)
        self.assertEqual(len([s for s in seen if s[1] == "start"]), 3)
        self.assertEqual(len([s for s in seen if s[1] != "start"]), 3)


class AnswerTests(unittest.TestCase):
    def test_allowed_and_refused(self):
        self.assertEqual(walk.Answer(True, "abc").allowed("b").text, "abc")
        walk.Answer(False, "abc").refused("abc")
        for answer, check in ((walk.Answer(True, "abc"), "refused"), (walk.Answer(False, "abc"), "allowed")):
            with self.assertRaises(walk.Failure):
                getattr(answer, check)("abc")
        with self.assertRaises(walk.Failure):
            walk.Answer(False, "abc").refused("zzz")


if __name__ == "__main__":
    unittest.main()
