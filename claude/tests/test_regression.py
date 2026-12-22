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


if __name__ == "__main__":
    unittest.main()
