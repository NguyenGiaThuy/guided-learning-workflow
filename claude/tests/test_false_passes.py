"""A broken plugin must not pass: each test breaks what the plugin says or does, and runs the suite."""
import sys
import unittest
from pathlib import Path
from unittest import mock

import helpers  # noqa: F401  (puts scripts/ on the path)

REPO = Path(__file__).resolve().parent.parent.parent
sys.path[1:1] = [str(REPO / "shared"), str(REPO / "shared" / "regression")]

import run  # noqa: E402
import walk  # noqa: E402

run._load("claude")
import driver  # noqa: E402

NOTES = ".claude/learning/rehearsal/Docs/learning/phase-2.md"


def outcomes():
    return {r.id: r.outcome for r in run.run_suite()}


class BrokenPluginTests(unittest.TestCase):
    def said(self, keep):
        """The suite with only those lines of each answer for which keep(line) holds."""
        original = driver.Driver.typed_in

        def typed_in(self_, folder, command, session="s1"):
            ok, text = original(self_, folder, command, session)
            return ok, "\n".join(line for line in text.splitlines() if keep(line))

        with mock.patch.object(driver.Driver, "typed_in", typed_in):
            return outcomes()

    def assert_failed(self, got, *ids):
        self.assertEqual({i: got[i] for i in ids}, dict.fromkeys(ids, "failed"))

    def test_no_list_of_what_is_open_missing_or_carried(self):
        got = self.said(lambda line: not line.startswith("  - "))
        self.assert_failed(got, "build-owners-turn", "finish-early", "build-unapproved", "start-new-chat",
                           "start-skip")

    def test_a_closing_text_of_one_line(self):
        got = self.said(lambda line: not line.startswith(("Branch ", "Carried to ", "Next: commit")))
        self.assert_failed(got, "finish")

    def test_no_word_of_what_comes_after_the_build(self):
        self.assert_failed(self.said(lambda line: not line.startswith("Then: ")), "finish")

    def test_finish_loses_the_words_of_the_owner(self):
        original = driver.Driver.typed_in

        def typed_in(self_, folder, command, session="s1"):
            out = original(self_, folder, command, session)
            if command == "finish-phase" and out[0]:
                notes = Path(folder) / NOTES
                notes.write_bytes(notes.read_bytes().replace(b"two limits stop it", b"it stops"))
            return out

        with mock.patch.object(driver.Driver, "typed_in", typed_in):
            self.assert_failed(outcomes(), "finish")

    def test_a_status_command_that_fails(self):
        original = driver.Driver._run

        def _run(self_, args, folder, data=None):
            done = original(self_, args, folder, data)
            if args[0] == "status":
                done.returncode = 1
            return done

        with mock.patch.object(driver.Driver, "_run", _run):
            self.assert_failed(outcomes(), "resume-half", "resume-closed")


class ChecklistRowTests(unittest.TestCase):
    HEAD = "| Id | Covers |\n|---|---|\n| `a` | x |\n"

    def test_a_row_that_cannot_be_read_is_named(self):
        for row in ("| new-line | y |", "| `b` | y | z |"):
            self.assertEqual(walk.unread_rows(self.HEAD + row + "\n", ["a"]), [row])
        self.assertEqual(walk.unread_rows(self.HEAD, ["a"]), [])

    def test_the_checklist_has_none(self):
        from gl import rehearsal
        text = rehearsal.CHECKLIST.read_bytes().decode("utf-8")
        self.assertEqual(walk.unread_rows(text, [c.id for c in rehearsal.checklist()]), [])


if __name__ == "__main__":
    unittest.main()
