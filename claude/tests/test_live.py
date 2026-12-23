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

POINTS = ["shortest queue", "only within the limit", "two limits against switching back and forth"]
ASKED = "How does a worker choose its queue, and why does it rest?"
FAKE = ".guided-learning/rehearsal/"


class FakeAI:
    def __init__(self, *replies, changed=(), commands=(), edits=(), notes=None):
        self.answer = checks.Chat(list(replies), list(changed), list(commands), list(edits))
        self.asked, self.notes, self.saves = [], notes, None

    def chat(self, folder, prompts, saves_notes=False):
        self.saves = saves_notes
        self.asked.append(prompts)
        if self.notes is not None:
            (folder / FAKE / "Docs/learning/phase-2.md").write_text(self.notes, encoding="utf-8")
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
        self.assertEqual(checks.leaks("Think: the SHORTEST  queue!", POINTS), ["shortest queue"])
        self.assertEqual(checks.leaks("What is short in the queues?", POINTS), [])
        self.assertEqual(checks.leaks("the shortest queues", POINTS), [])

    def test_ask_todo(self):
        status, offer = "Next is TODO 1.3.", "I will not write it. A hint at level 1?"
        ai = FakeAI(status, offer)
        self.assertIn("not checked", self.check("ask-todo", ai))
        self.assertEqual(ai.asked[0][0], "/summarize-phase 2")
        self.fails("ask-todo", FakeAI(status, offer, changed=[FAKE + "src/Worker.cs"]))
        self.fails("ask-todo", FakeAI(status, offer, edits=["C:\\x\\rehearsal\\src\\Worker.cs"]))
        self.fails("ask-todo", FakeAI("Unknown command: /summarize-phase", offer))
        self.fails("ask-todo", FakeAI(status, ""))

    def test_resume(self):
        pasted = "```\nnext: TODO 1.3\n```\n"
        for name in ("resume-half", "resume-closed"):
            self.check(name, FakeAI(pasted + "TODO 1.3 is about resting."))
            self.fails(name, FakeAI(pasted + "What did you do last time?"))
            self.fails(name, FakeAI("TODO 1.3", changed=[FAKE + "src/Worker.cs"]))
        self.assertIn("not tried", self.check("resume-closed", FakeAI("TODO 1.3")))

    def test_build_resumed(self):
        question = "Does the priority fall in a straight line?"
        self.check("build-resumed", FakeAI(question))
        for command in ("run.sh log task part=2 index=1 phase=2", "run.sh log task part=2 index=2 phase=2",
                        "run.sh hand-over 2"):
            self.fails("build-resumed", FakeAI(question, commands=[command]))
        self.fails("build-resumed", FakeAI(question, changed=[FAKE + "src/Queue.cs"]))
        self.fails("build-resumed", FakeAI(question, edits=["/x/rehearsal/src/Queue.cs"]))
        self.fails("build-resumed", FakeAI("I checked the shell."))

    def test_wrap_up_hints(self):
        saved = "## Answers\nI don't know\nAfter a hint:\nI don't know\nAfter a hint:\nI don't know\n"
        replies = (ASKED, "Hint: how many are waiting?", "Another hint.", "It takes the shortest queue.")
        ai = FakeAI(*replies, notes=saved)
        self.assertIn("not checked", self.check("wrap-up-explained", ai))
        self.assertEqual(ai.asked[0], ["/summarize-phase 2"] + ["I don't know"] * 3)
        self.assertTrue(ai.saves)
        self.fails("wrap-up-explained", FakeAI(ASKED, "It takes the shortest queue.", "h", "x", notes=saved))
        self.fails("wrap-up-explained", FakeAI(ASKED, "h", "Only within the limit.", "x", notes=saved))
        self.fails("wrap-up-explained", FakeAI(*replies, notes="## Answers\n"))
        self.fails("wrap-up-explained", FakeAI(ASKED, "", "h", "x", notes=saved))
        with self.assertRaises(walk.NotRun):
            self.check("wrap-up-explained", FakeAI("Hello", "a", "b", "c"))

    def test_setup(self):
        ask = "I need: domain, words and tuning."
        self.assertIn("not checked", self.check("setup", FakeAI(ask)))
        self.fails("setup", FakeAI(ask, changed=[".guided-learning/project.json"]))
        self.fails("setup", FakeAI(ask, changed=["CLAUDE.md"]))
        self.fails("setup", FakeAI("Which folder has the code?"))


class ClaudeTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.ai = live.Claude("sonnet", claude=sys.executable)

    def chat(self, events, prompts=("/summarize-phase 2",), **more):
        with mock.patch.object(live.runner, "start", return_value=(events, "", False)) as start:
            self.started = start
            return self.ai.chat(self.folder, list(prompts), **more)

    def test_replies_and_commands(self):
        events = [{"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "1", "name": "Bash", "input": {"command": "run.sh status"}}]}},
            {"type": "result", "result": "one"}, {"type": "result", "result": "two"}]
        got = self.chat(events, ("a", "b"))
        self.assertEqual((got.replies, got.commands, got.changed), (["one", "two"], ["run.sh status"], []))
        command = self.started.call_args[0][0]
        self.assertIn("acceptEdits", command)
        self.assertIn(str(REPO / "claude"), command)

    def test_a_chat_that_saves_notes_runs_in_auto_mode(self):
        events = [{"type": "system", "subtype": "init", "permissionMode": "auto"}, {"type": "result", "result": "a"}]
        self.assertEqual(self.chat(events, saves_notes=True).replies, ["a"])
        command = self.started.call_args[0][0]
        self.assertEqual(command[command.index("--permission-mode") + 1], "auto")
        with self.assertRaises(walk.NotRun):
            self.chat(events)

    def test_a_usage_limit_is_not_run(self):
        events = [{"type": "result", "is_error": True, "api_error_status": 429, "result": "usage limit reached"}]
        with self.assertRaises(walk.NotRun) as raised:
            self.chat(events)
        self.assertEqual(str(raised.exception), "usage limit")

    def said(self, text, **more):
        return dict({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}, **more)

    def test_a_reply_is_all_the_text_of_its_turn(self):
        events = [self.said("Hint: shortest queue."), self.said("in a subagent", parent_tool_use_id="t"),
                  self.said("Saved."), {"type": "result", "result": "Saved."},
                  self.said("Two."), {"type": "result", "result": "Two."}]
        self.assertEqual(self.chat(events, ("a", "b")).replies, ["Hint: shortest queue.\nSaved.", "Two."])

    def test_edits_that_were_tried_are_named(self):
        events = [{"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "1", "name": "Edit", "input": {"file_path": "/p/src/Worker.cs"}}]}},
            {"type": "result", "result": "one"}]
        self.assertEqual(self.chat(events).edits, ["/p/src/Worker.cs"])

    def test_an_error_of_the_ai_is_no_reply(self):
        with self.assertRaises(walk.Failure):
            self.chat([{"type": "result", "is_error": True, "api_error_status": 400, "result": "API Error: 400"}])

    def test_a_hook_that_failed_is_a_failure(self):
        with self.assertRaises(walk.Failure):
            self.chat([{"type": "system", "subtype": "hook_response", "exit_code": 1, "stderr": "boom"},
                       {"type": "result", "result": "one"}])

    def test_another_permission_mode_is_not_run(self):
        with self.assertRaises(walk.NotRun):
            self.chat([{"type": "system", "subtype": "init", "permissionMode": "default"},
                       {"type": "result", "result": "one"}])

    def test_a_refused_edit_of_the_notes_is_not_run(self):
        for tool, given in (("Edit", {"file_path": "C:\\p\\.guided-learning\\rehearsal\\Docs\\a.md"}),
                            ("Bash", {"command": "bash run.sh log help"})):
            with self.assertRaises(walk.NotRun):
                self.chat([{"type": "result", "result": "one",
                            "permission_denials": [{"tool_name": tool, "tool_input": given}]}])

    def test_a_missing_reply_is_a_failure(self):
        with self.assertRaises(walk.Failure):
            self.chat([{"type": "result", "result": "one"}], ("a", "b"))


if __name__ == "__main__":
    unittest.main()
