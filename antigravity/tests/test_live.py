"""Unit tests for antigravity/tests/live.py with real agy 1.6.3 stream-json event shapes."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent
sys.path[0:0] = [str(ROOT / "tests"), str(REPO / "shared" / "regression")]

import live  # noqa: E402
import walk  # noqa: E402


def _init(conv="main"):
    return {"event": "init", "conversation_id": conv, "init": {"model": "gemini-4-neon-high"}}


def _delta(step, text, conv="main"):
    return {"event": "step_update", "step_update": {
        "conversation_id": conv, "step_index": step, "state": "ACTIVE",
        "step_type": "agent_response", "text_delta": text}}


def _tool(step, name, params, state="ACTIVE", error=None, conv="main"):
    info = {"name": name, "parameters": params}
    if error is not None:
        info["error"] = {"type": "TOOL_ERROR", "message": error}
    return {"event": "step_update", "step_update": {
        "conversation_id": conv, "step_index": step, "state": state,
        "step_type": "tool", "tool_name": name, "tool_info": info}}


def _result(response="", status="SUCCESS", error=None, denied=None, conv="main"):
    body = {"conversation_id": conv, "status": status, "response": response}
    if error is not None:
        body["error"] = error
    if denied is not None:
        body["denied_actions"] = denied
    return {"event": "result", "result": body}


class AntigravityLiveTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.ai = live.Antigravity("gemini-4-neon-high", program=sys.executable)

    def chat(self, events, prompts=("/summarize-phase 2",), **more):
        with mock.patch.object(live, "start", return_value=(events, "", False)) as started:
            self.started = started
            return self.ai.chat(self.folder, list(prompts), **more)

    def test_single_turn_command_and_plugin_cleanup(self):
        events = [_init(), _delta(1, "Ok"), _result("Ok")]
        got = self.chat(events)
        cmd = self.started.call_args[0][0]
        self.assertIn("-p=/summarize-phase 2", cmd)
        self.assertNotIn("--input-format", cmd)
        self.assertIn("--no-server", cmd)
        self.assertIn("--settings", cmd)
        self.assertEqual(cmd[cmd.index("--mode") + 1], "auto")
        self.assertFalse((self.folder / ".agents").exists())
        self.assertEqual(got.replies, ["Ok"])
        self.assertEqual(got.changed, [])

    def test_multi_turn_uses_stream_json_and_dedups_tools_and_ignores_subagent(self):
        events = [
            _init(),
            _delta(1, "Part "),
            _delta(1, "1."),
            _tool(2, "run_command", {"CommandLine": "python learning.py status"}, state="ACTIVE"),
            _tool(2, "run_command", {"CommandLine": "python learning.py status"}, state="DONE"),
            _tool(3, "edit_file", {"Path": "/p/src/Worker.cs"}, state="ERROR",
                  error="tool call denied by a pre-tool hook"),
            _delta(4, "Subagent reply", conv="sub-1"),
            _tool(4, "edit_file", {"Path": "/p/src/Sub.cs"}, conv="sub-1"),
            _delta(5, "Part 2."),
            _result("Part 2."),
            _delta(6, "Second turn."),
            _result("Second turn."),
        ]
        got = self.chat(events, ("a", "b"))
        cmd = self.started.call_args[0][0]
        self.assertIn("--input-format", cmd)
        self.assertFalse(any(a.startswith("-p=") for a in cmd))
        self.assertEqual(got.replies, ["Part 1.\nPart 2.", "Second turn."])
        self.assertEqual(got.commands, ["python learning.py status"])
        self.assertEqual(got.edits, ["/p/src/Worker.cs"])

    def test_saves_notes_uses_auto_mode(self):
        events = [_init(), _result("ok")]
        self.assertEqual(self.chat(events, saves_notes=True).replies, ["ok"])
        cmd = self.started.call_args[0][0]
        self.assertEqual(cmd[cmd.index("--mode") + 1], "auto")

    def test_usage_limit_is_not_run(self):
        events = [_init(), _result(status="ERROR", error="quota limit reached")]
        with self.assertRaises(walk.NotRun):
            self.chat(events)

    def test_error_result_and_hook_error_fail(self):
        with self.assertRaises(walk.Failure):
            self.chat([_init(), _result(status="ERROR", error="boom")])
        with self.assertRaises(walk.Failure):
            self.chat([_init(), {"event": "hook_error", "error": "boom"}, _result("ok")])

    def test_permission_auto_denial_is_not_run(self):
        events = [_init(), _result("ok", denied=[
            {"action": "write_file", "target": "C:\\p\\.guided-learning\\rehearsal\\Docs\\a.md"}])]
        with self.assertRaises(walk.NotRun):
            self.chat(events)
        events_empty = [_init(), _result("", denied=[{"action": "command", "display_name": "Bash"}])]
        with self.assertRaises(walk.NotRun):
            self.chat(events_empty)
        events2 = [_init(),
                   _tool(2, "run_command", {"CommandLine": "python learning.py status"}, state="ERROR",
                         error="required permission that headless mode auto-denied"),
                   _result("ok")]
        with self.assertRaises(walk.NotRun):
            self.chat(events2)

    def test_missing_reply_fails(self):
        with self.assertRaises(walk.Failure):
            self.chat([_init(), _result("one")], ("a", "b"))

    def test_refusal_for_wrapper_scripts(self):
        self.assertIsNotNone(live.refusal("C:/bin/agy.cmd"))
        self.assertIsNone(live.refusal("C:/bin/agy.exe"))

    def test_find_agy_uses_given_or_env(self):
        self.assertEqual(live.find_agy("C:/x/agy.exe", {}, self.folder), "C:/x/agy.exe")
        self.assertEqual(live.find_agy(None, {"AGY_EXE": "C:/y/agy.exe"}, self.folder), "C:/y/agy.exe")

    def test_stop_process_cleans_up_tree_and_stdin(self):
        proc = mock.Mock()
        proc.pid = 12345
        proc.poll.side_effect = [None, 1]
        proc.stdin = mock.Mock(closed=False)
        with mock.patch.object(live.subprocess, "run") as run_mock, \
                mock.patch.object(live.os, "name", "nt"):
            live._stop_process(proc)
        run_mock.assert_called_once_with(["taskkill", "/T", "/F", "/PID", "12345"],
                                         capture_output=True, timeout=5)
        proc.stdin.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
