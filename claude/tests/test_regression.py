"""The rehearsal, replayed through the real hooks and command line."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helpers  # noqa: F401  (puts scripts/ on the path)

REPO = Path(__file__).resolve().parent.parent.parent
sys.path[1:1] = [str(REPO / "shared"), str(REPO / "shared" / "regression")]

import run  # noqa: E402
import walk  # noqa: E402
from gl import rehearsal  # noqa: E402

FIRST = ["status-line", "resume-half", "resume-closed", "edit-locked", "build-owners-turn", "finish-early",
         "start-early"]


class SuiteTests(unittest.TestCase):
    def outcomes(self):
        return {r.id: (r.outcome, r.note) for r in run.run_suite()}

    def test_the_first_lines_pass(self):
        got = self.outcomes()
        for line in FIRST:
            self.assertEqual(got[line][0], "passed", "%s: %s" % (line, got[line][1]))

    def test_a_surrounding_claude_code_does_not_change_the_project(self):
        with tempfile.TemporaryDirectory() as other, mock.patch.dict(os.environ, CLAUDE_PROJECT_DIR=other):
            self.assertEqual(self.outcomes()["resume-half"][0], "passed")

    def test_started_from_another_folder(self):
        with tempfile.TemporaryDirectory() as other:
            before = os.getcwd()
            os.chdir(other)
            try:
                self.assertEqual(self.outcomes()["resume-half"][0], "passed")
            finally:
                os.chdir(before)

    def test_every_line_without_ai_passes(self):
        got = run.run_suite()
        self.assertEqual(len(got), 22)
        self.assertEqual([(r.id, r.note) for r in got if r.outcome == "failed"], [])
        self.assertEqual([r.id for r in got if r.outcome == "needs --ai"], ["ask-todo"])

    def test_the_scenarios_and_the_checklist_fit(self):
        run._load("claude")
        ids = [c.id for c in rehearsal.checklist()]
        self.assertEqual(walk.coverage(ids, walk.STEPS, walk.LIVE, walk.MANUAL), [])
        self.assertIn("new-feature has no scenario and is not marked manual",
                      walk.coverage(ids + ["new-feature"], walk.STEPS, walk.LIVE, walk.MANUAL))


if __name__ == "__main__":
    unittest.main()
