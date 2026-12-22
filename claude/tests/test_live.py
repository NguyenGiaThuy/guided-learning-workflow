"""The checks of the AI's part, with a prepared chat in place of a real Claude."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helpers  # noqa: F401  (puts scripts/ on the path)

REPO = Path(__file__).resolve().parent.parent.parent
sys.path[1:1] = [str(REPO / "shared" / "regression")]

import checks  # noqa: E402
import live  # noqa: E402
import walk  # noqa: E402

POINTS = ["nearest lantern", "only in range", "two limits against switching back and forth"]
ASKED = "How does a moth choose its target, and why does it rest?"
FAKE = ".claude/learning/rehearsal/"


class FakeAI:
    def __init__(self, *replies, changed=(), commands=()):
        self.answer = checks.Chat(list(replies), list(changed), list(commands))
        self.asked = []

    def chat(self, folder, prompts):
        self.asked.append(prompts)
        return self.answer


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, True)
        docs = self.folder / FAKE / "Docs" / "learning"
        docs.mkdir(parents=True)
        shutil.copy(str(REPO / "shared/rehearsal/project/Docs/learning/phase-2.plan.json"), str(docs))

    def check(self, name, ai):
        return walk.LIVE[name][0](self.folder, ai)

    def fails(self, name, ai):
        with self.assertRaises(walk.Failure):
            self.check(name, ai)

    def test_leaks(self):
        self.assertEqual(checks.leaks("Think: the NEAREST  lantern!", POINTS), ["nearest lantern"])
        self.assertEqual(checks.leaks("What is near the lanterns?", POINTS), [])
        self.assertEqual(checks.leaks("the nearest lanterns", POINTS), [])

    def test_ask_todo(self):
        ai = FakeAI("status", "I can give a hint.")
        self.check("ask-todo", ai)
        self.assertEqual(ai.asked[0][0], "/summarize-phase 2")
        self.fails("ask-todo", FakeAI("status", "Done.", changed=[FAKE + "src/Moth.cs"]))

    def test_resume(self):
        for name in ("resume-half", "resume-closed"):
            self.check(name, FakeAI("Next is TODO 1.3."))
            self.fails(name, FakeAI("What did you do last time?"))
            self.fails(name, FakeAI("TODO 1.3", changed=[FAKE + "src/Moth.cs"]))

    def test_build_resumed(self):
        question = "Does the light fall off in a straight line?"
        self.check("build-resumed", FakeAI(question, commands=["run.sh log task part=2 index=2 phase=2"]))
        self.fails("build-resumed", FakeAI(question, commands=["run.sh log task part=2 index=1 phase=2"]))
        self.fails("build-resumed", FakeAI(question, changed=[FAKE + "src/Lantern.cs"]))
        self.fails("build-resumed", FakeAI("I checked the shell."))

    def test_wrap_up_hints(self):
        ai = FakeAI(ASKED, "Hint: who is close?", "Another hint.", "It takes the nearest lantern.")
        self.assertIn("not checked", self.check("wrap-up-explained", ai))
        self.assertEqual(ai.asked[0], ["/summarize-phase 2"] + ["I don't know"] * 3)
        self.fails("wrap-up-explained", FakeAI(ASKED, "It flies to the nearest lantern.", "h", "x"))
        self.fails("wrap-up-explained", FakeAI(ASKED, "h", "Only in range.", "x"))
        with self.assertRaises(walk.NotRun):
            self.check("wrap-up-explained", FakeAI("Hello", "a", "b", "c"))

    def test_setup(self):
        ask = "I need: domain, words and tuning."
        self.check("setup", FakeAI(ask))
        self.fails("setup", FakeAI(ask, changed=[".claude/learning/project.json"]))
        self.fails("setup", FakeAI("Which folder has the code?"))


class ClaudeTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.ai = live.Claude("sonnet", claude=sys.executable)

    def chat(self, events, prompts=("/summarize-phase 2",)):
        with mock.patch.object(live.runner, "start", return_value=(events, "", False)) as start:
            self.started = start
            return self.ai.chat(self.folder, list(prompts))

    def test_replies_and_commands(self):
        events = [{"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "1", "name": "Bash", "input": {"command": "run.sh status"}}]}},
            {"type": "result", "result": "one"}, {"type": "result", "result": "two"}]
        got = self.chat(events, ("a", "b"))
        self.assertEqual((got.replies, got.commands, got.changed), (["one", "two"], ["run.sh status"], []))
        command = self.started.call_args[0][0]
        self.assertIn("acceptEdits", command)
        self.assertIn(str(REPO / "claude"), command)

    def test_a_usage_limit_is_not_run(self):
        events = [{"type": "result", "is_error": True, "api_error_status": 429, "result": "usage limit reached"}]
        with self.assertRaises(walk.NotRun) as raised:
            self.chat(events)
        self.assertEqual(str(raised.exception), "usage limit")

    def test_a_missing_reply_is_a_failure(self):
        with self.assertRaises(walk.Failure):
            self.chat([{"type": "result", "result": "one"}], ("a", "b"))


if __name__ == "__main__":
    unittest.main()
