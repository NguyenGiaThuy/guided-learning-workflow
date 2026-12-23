"""The rehearsal, replayed through the Antigravity hook adapter and command line."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path[1:1] = [str(REPO / "shared"), str(REPO / "shared" / "regression")]

import run  # noqa: E402
import walk  # noqa: E402
from gl import rehearsal  # noqa: E402


class AntigravityRegressionTests(unittest.TestCase):
    def test_every_line_without_ai_passes(self):
        got = run.run_suite("antigravity")
        self.assertEqual(len(got), 22)
        self.assertEqual([(r.id, r.note) for r in got if r.outcome == "failed"], [])
        self.assertEqual([r.id for r in got if r.outcome == "needs --ai"], ["ask-todo"])

    def test_started_from_another_folder(self):
        with tempfile.TemporaryDirectory() as other:
            before = os.getcwd()
            os.chdir(other)
            try:
                got = {r.id: r.outcome for r in run.run_suite("antigravity")}
                self.assertEqual(got["resume-half"], "passed")
            finally:
                os.chdir(before)

    def test_scenarios_and_checklist_fit(self):
        run._load("antigravity")
        ids = [c.id for c in rehearsal.checklist()]
        self.assertEqual(walk.coverage(ids, walk.STEPS, walk.LIVE, walk.MANUAL), [])


if __name__ == "__main__":
    unittest.main()
