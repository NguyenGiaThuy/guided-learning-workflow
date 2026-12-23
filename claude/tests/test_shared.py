"""The common code of shared/ and its copies in the tool folders."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "shared"))

import build  # noqa: E402


class BuildTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(build, "TOOLS", ("claude",))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        self.put("shared/scripts/a.py", b"x = 1\n")

    def put(self, rel, data):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def test_copies_and_then_has_no_difference(self):
        self.assertEqual(build.build(self.root), ["claude/scripts/a.py"])
        self.assertEqual(build.differences(self.root), [])

    def test_line_endings_and_pycache_are_no_difference(self):
        build.build(self.root)
        self.put("claude/scripts/a.py", b"x = 1\r\n")
        self.put("claude/scripts/__pycache__/a.pyc", b"junk")
        self.assertEqual(build.differences(self.root), [])

    def test_a_removed_source_file_is_removed_from_the_copy(self):
        self.put("shared/scripts/b.py", b"y = 2\n")
        build.build(self.root)
        (self.root / "shared/scripts/b.py").unlink()
        self.assertEqual(build.build(self.root), ["claude/scripts/b.py"])
        self.assertFalse((self.root / "claude/scripts/b.py").exists())

    def test_a_copy_edited_by_hand_is_not_overwritten(self):
        build.build(self.root)
        self.put("claude/scripts/a.py", b"x = 9\n")
        with self.assertRaises(build.EditedByHand) as raised:
            build.build(self.root)
        self.assertEqual(raised.exception.args[0], ["claude/scripts/a.py"])
        self.assertEqual((self.root / "claude/scripts/a.py").read_bytes(), b"x = 9\n")
        build.build(self.root, force=True)
        self.assertEqual(build.differences(self.root), [])


    def test_version_sync_and_mismatch_detection(self):
        self.put("VERSION", b"1.2.3\n")
        self.put("claude/.claude-plugin/plugin.json", b'{\n  "name": "guided-learning",\n  "version": "1.0.0"\n}\n')
        self.assertEqual(build.differences(self.root), ["claude/scripts/a.py", "claude/.claude-plugin/plugin.json"])
        self.assertEqual(build.build(self.root), ["claude/scripts/a.py", "claude/.claude-plugin/plugin.json"])
        self.assertEqual(build.differences(self.root), [])
        manifest = (self.root / "claude/.claude-plugin/plugin.json").read_text(encoding="utf-8")
        self.assertIn('"version": "1.2.3"', manifest)
        self.assertNotIn("\r", manifest)


class RepositoryTests(unittest.TestCase):
    def test_the_copies_are_up_to_date(self):
        self.assertEqual(build.differences(REPO), [])


if __name__ == "__main__":
    unittest.main()
