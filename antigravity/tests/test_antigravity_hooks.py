"""Unit and end-to-end tests for the Antigravity hook adapter (gl.antigravity)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from gl import antigravity, commands, log, project, state, store, texts, version  # noqa: E402

WORKER = "class Worker {\n    // TODO(owner 1.1)\n    // TODO(owner 1.2)\n}\n"
SETTINGS = {
    "docs": "Docs/learning",
    "code": ["src"],
    "extensions": [".cs"],
    "ownerMark": '[Explicit("Owner")]',
    "suites": ["Unit"],
    "background": "C# web developer",
}


def full_plan(n=2):
    return {
        "phase": n,
        "concepts": [{"id": "states", "name": "Worker states"}],
        "parts": [{"name": "Workers", "tasks": ["Shells and tests"], "scripts": [1]}],
        "scripts": [{"id": 1, "name": "Worker", "path": "src/Worker.cs", "concept": "states",
                     "todos": ["1.1", "1.2"], "tests": ["WorkerTests.Picks"]}],
        "targets": [{"id": "jobs", "text": "Jobs done per minute", "measure": "20 runs",
                     "settings": ["Worker.speed"], "min": 40, "max": 60}],
        "questions": [{"id": "q1", "concept": "states", "text": "How does it choose a queue?",
                       "points": ["shortest", "within the limit"]}],
    }


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(data) + "\n").encode("utf-8"))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "project"
        for name, fn in (("current_branch", lambda p: "stage-2"), ("is_merged", lambda p, b: True)):
            patcher = mock.patch.object(state, name, side_effect=fn)
            patcher.start()
            self.addCleanup(patcher.stop)

    def make(self, stored=None, files=None, plan=None, n=2):
        st = {"status": "build", "turn": "owner", "part": 0, "locked": ["src/Worker.cs"]}
        st.update(stored or {})
        st = {k: v for k, v in st.items() if v is not None}
        write_json(self.root / ".guided-learning" / "project.json", SETTINGS)
        write_json(self.root / "Docs" / "learning" / ("phase-%d.json" % n), st)
        write_json(self.root / "Docs" / "learning" / ("phase-%d.plan.json" % n), plan or full_plan(n))
        md = self.root / "Docs" / "learning" / ("phase-%d.md" % n)
        md.parent.mkdir(parents=True, exist_ok=True)
        md.write_bytes(b"# Phase\n## Notes for later\n## Answers\n## Concept summary\n## Lessons\n"
                       b"## Process\nSurprised me:\nDifferently:\n")
        for rel, text in (files if files is not None else {"src/Worker.cs": WORKER, "src/Other.cs": "class O {}\n"}).items():
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(text.encode("utf-8"))
        return project.find(self.root)

    def call(self, event, cwd=None, **data):
        target = str(cwd or self.root)
        data.setdefault("cwd", target)
        data.setdefault("workspacePaths", [target])
        data.setdefault("conversationId", "conv-1")
        return antigravity.handle(event, data, target)


class SessionStartTests(Base):
    def test_injects_status_line_and_records_session(self):
        proj = self.make()
        out = self.call("SessionStart")
        steps = out["injectSteps"]
        self.assertEqual(len(steps), 1)
        sys_msg = steps[0]["systemMessage"]
        self.assertTrue(sys_msg["systemMessage"].startswith("Learning hooks: on (%s " % version.VERSION))
        self.assertEqual(sys_msg["metadata"]["user_markdown"], sys_msg["systemMessage"])
        self.assertTrue(proj.hooks_seen("conv-1"))

    def test_uses_workspace_paths_when_cwd_omitted(self):
        self.make()
        raw = json.dumps({"workspacePaths": [str(self.root)], "conversationId": "conv-ws"}).encode("utf-8")
        out = json.loads(antigravity.answer("SessionStart", raw))
        self.assertIn("injectSteps", out)

    def test_silent_outside_project(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        self.assertEqual(self.call("SessionStart", cwd=empty), {})


class PreInvocationTests(Base):
    def test_blocks_command_and_terminates(self):
        self.make()
        out = self.call("PreInvocation", lastUserInput="/finish-phase 2", invocationNum=0)
        self.assertEqual(out["terminationBehavior"], "terminate")
        self.assertIn(texts.not_finished(2), out["injectSteps"][0]["errorMessage"]["userMessage"])

    def test_strips_user_request_wrapper(self):
        self.make()
        out = self.call("PreInvocation", lastUserInput="<USER_REQUEST>\n/finish-phase 2\n</USER_REQUEST>",
                        invocationNum=0)
        self.assertEqual(out["terminationBehavior"], "terminate")
        self.assertIn(texts.not_finished(2), out["injectSteps"][0]["errorMessage"]["userMessage"])

    def test_only_runs_command_on_invocation_zero(self):
        self.make()
        self.call("SessionStart")
        first = self.call("PreInvocation", lastUserInput="/summarize-phase 2", invocationNum=0)
        self.assertIn("injectSteps", first)
        second = self.call("PreInvocation", lastUserInput="/summarize-phase 2", invocationNum=1)
        self.assertEqual(second, {})

    def test_summarize_phase_includes_status_line(self):
        self.make()
        self.call("SessionStart")
        out = self.call("PreInvocation", lastUserInput="/summarize-phase 2", invocationNum=0)
        msg = out["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("Learning hooks: on (", msg)
        self.assertIn("Phase 2 - build", msg)

    def test_build_phase_includes_status_line_and_tasks(self):
        self.make({"turn": "ai", "locked": []})
        self.call("SessionStart")
        out = self.call("PreInvocation", lastUserInput="/build-phase 2", invocationNum=0)
        msg = out["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("Learning hooks: on (", msg)
        self.assertIn("Shells and tests", msg)

    def test_leaves_setup_learning_alone(self):
        self.make()
        self.assertEqual(self.call("PreInvocation", lastUserInput="/setup-learning", invocationNum=0), {})

    def test_bad_project_json_terminates_with_error(self):
        bad = self.root / ".guided-learning" / "project.json"
        bad.parent.mkdir(parents=True, exist_ok=True)
        bad.write_bytes(b"{broken")
        out = self.call("PreInvocation", lastUserInput="/summarize-phase", invocationNum=0)
        self.assertEqual(out["terminationBehavior"], "terminate")
        self.assertIn("guided-learning error:", out["injectSteps"][0]["errorMessage"]["userMessage"])

    def test_silent_outside_project(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        self.assertEqual(self.call("PreInvocation", cwd=empty, lastUserInput="/finish-phase", invocationNum=0), {})


class PreToolUseTests(Base):
    def tool(self, name, args, tid="t1"):
        return self.call("PreToolUse", toolCall={"id": tid, "name": name, "args": args})

    def test_denies_write_and_edit_variants_on_locked_file(self):
        self.make()
        worker = str(self.root / "src" / "Worker.cs")
        for name, args in (
            ("write_file", {"Path": worker, "Content": "x"}),
            ("write_file", {"Path": worker, "Content": "x", "Append": True}),
            ("write_to_file", {"TargetFile": worker, "CodeContent": "x"}),
            ("edit_file", {"Path": worker, "Target": "class", "Replacement": "struct"}),
            ("edit_file", {"Path": worker, "Edits": [{"Target": "class", "Replacement": "struct"}]}),
            ("replace_file_content", {"TargetFile": worker, "TargetContent": "class", "ReplacementContent": "struct"}),
            ("multi_replace_file_content", {
                "TargetFile": worker,
                "ReplacementChunks": [{"TargetContent": "class", "ReplacementContent": "struct"}],
            }),
        ):
            with self.subTest(name=name, args=list(args)):
                out = self.tool(name, args)
                self.assertEqual(out["decision"], "deny")
                self.assertIn("locked", out["reason"])

    def test_denies_removing_todo_on_unlocked_file(self):
        self.make({"locked": []})
        worker = str(self.root / "src" / "Worker.cs")
        out = self.tool("edit_file", {"Path": worker, "Target": "    // TODO(owner 1.1)\n", "Replacement": ""})
        self.assertEqual(out["decision"], "deny")
        self.assertIn("TODO(owner 1.1)", out["reason"])

    def test_allows_append_on_unlocked_todo_file(self):
        self.make({"locked": []})
        worker = str(self.root / "src" / "Worker.cs")
        self.assertEqual(self.tool("write_file", {"Path": worker, "Content": "\n// note\n", "Append": True}), {})

    def test_allows_safe_edit_on_other_file(self):
        self.make()
        other = str(self.root / "src" / "Other.cs")
        self.assertEqual(self.tool("edit_file", {"Path": other, "Target": "class", "Replacement": "public class"}), {})

    def test_malformed_json_denies_inside_project_only(self):
        self.make()
        with mock.patch.object(os, "getcwd", return_value=str(self.root)):
            out = json.loads(antigravity.answer("PreToolUse", b"{bad"))
        self.assertEqual(out["decision"], "deny")
        self.assertIn("guided-learning error:", out["reason"])

        empty = self.tmp / "empty"
        empty.mkdir()
        with mock.patch.object(os, "getcwd", return_value=str(empty)):
            self.assertEqual(json.loads(antigravity.answer("PreToolUse", b"{bad")), {})

    def test_unexpected_exception_denies_inside_project(self):
        self.make()
        with mock.patch.object(antigravity.hooks, "handle", side_effect=RuntimeError("boom")):
            out = self.tool("write_file", {"Path": str(self.root / "src" / "Other.cs"), "Content": "x"})
        self.assertEqual(out["decision"], "deny")
        self.assertIn("boom", out["reason"])


class PostToolUseAndInvocationTests(Base):
    def test_detects_out_of_band_change_and_delivers_once_in_post_invocation(self):
        self.make()
        call = {"id": "cmd-1", "name": "run_command", "args": {"CommandLine": "echo x >> src/Worker.cs"}}
        self.assertEqual(self.call("PreToolUse", toolCall=call), {})
        (self.root / "src" / "Worker.cs").write_bytes((WORKER + "// hacked\n").encode("utf-8"))
        # PostToolUse must return {} so tool stdout is not overwritten.
        self.assertEqual(self.call("PostToolUse", toolCall=call), {})
        post_inv = self.call("PostInvocation", invocationNum=1)
        self.assertEqual(post_inv["terminationBehavior"], "force_continue")
        sys_msg = post_inv["injectSteps"][0]["systemMessage"]
        self.assertIn("src/Worker.cs", sys_msg["systemMessage"])
        self.assertIn("src/Worker.cs", sys_msg["metadata"]["user_markdown"])
        # Consumed once.
        self.assertEqual(self.call("PostInvocation", invocationNum=2), {})

    def test_pre_invocation_fallback_consumes_pending_alert(self):
        self.make()
        call = {"id": "cmd-2", "name": "run_command", "args": {"CommandLine": "echo x >> src/Worker.cs"}}
        self.call("PreToolUse", toolCall=call)
        (self.root / "src" / "Worker.cs").write_bytes((WORKER + "// hacked\n").encode("utf-8"))
        self.call("PostToolUse", toolCall=call)
        pre_inv = self.call("PreInvocation", lastUserInput="continue", invocationNum=0)
        self.assertIn("src/Worker.cs", pre_inv["injectSteps"][0]["systemMessage"]["systemMessage"])
        self.assertEqual(self.call("PostInvocation", invocationNum=1), {})

    def test_non_blocking_post_tool_use_error_injects_without_force_continue(self):
        self.make()
        call = {"id": "cmd-err", "name": "run_command", "args": {"CommandLine": "echo hi"}}
        err_result = {"systemMessage": "guided-learning error: lock timed out"}
        with mock.patch.object(antigravity.hooks, "handle", return_value=err_result):
            self.assertEqual(self.call("PostToolUse", toolCall=call), {})
        post_inv = self.call("PostInvocation", invocationNum=1)
        self.assertNotIn("terminationBehavior", post_inv)
        self.assertEqual(len(post_inv["injectSteps"]), 1)
        self.assertIn("lock timed out", post_inv["injectSteps"][0]["systemMessage"]["systemMessage"])

    def test_repeated_blocking_alerts_hit_retry_cap_and_reset_on_new_turn(self):
        self.make()
        self.call("PreInvocation", lastUserInput="go", invocationNum=0)
        for i in range(antigravity.MAX_FORCE_CONTINUES + 1):
            call = {"id": "cmd-%d" % i, "name": "run_command", "args": {"CommandLine": "echo %d" % i}}
            block_result = {
                "systemMessage": "owner alert %d" % i,
                "decision": "block",
                "reason": "blocking violation %d" % i,
            }
            with mock.patch.object(antigravity.hooks, "handle", return_value=block_result):
                self.call("PostToolUse", toolCall=call)
            post_inv = self.call("PostInvocation", invocationNum=i + 1)
            self.assertEqual(len(post_inv["injectSteps"]), 1)
            if i < antigravity.MAX_FORCE_CONTINUES:
                self.assertEqual(post_inv.get("terminationBehavior"), "force_continue")
            else:
                self.assertNotIn("terminationBehavior", post_inv)

        # Next user turn resets the retry counter.
        self.call("PreInvocation", lastUserInput="next turn", invocationNum=0)
        call = {"id": "cmd-reset", "name": "run_command", "args": {"CommandLine": "echo reset"}}
        block_result = {"systemMessage": "owner reset", "decision": "block", "reason": "blocking reset"}
        with mock.patch.object(antigravity.hooks, "handle", return_value=block_result):
            self.call("PostToolUse", toolCall=call)
        post_inv = self.call("PostInvocation", invocationNum=1)
        self.assertEqual(post_inv.get("terminationBehavior"), "force_continue")

    def test_deduplicates_repeated_alerts_in_same_batch_and_turn(self):
        self.make()
        self.call("PreInvocation", lastUserInput="go", invocationNum=0)
        block_result = {"systemMessage": "owner dup", "decision": "block", "reason": "duplicate alert"}
        with mock.patch.object(antigravity.hooks, "handle", return_value=block_result):
            self.call("PostToolUse", toolCall={"id": "d1", "name": "run_command", "args": {}})
            self.call("PostToolUse", toolCall={"id": "d2", "name": "run_command", "args": {}})
        first = self.call("PostInvocation", invocationNum=1)
        self.assertEqual(len(first["injectSteps"]), 1)
        self.assertEqual(first.get("terminationBehavior"), "force_continue")

        # Same alert recurring in the same turn is suppressed.
        with mock.patch.object(antigravity.hooks, "handle", return_value=block_result):
            self.call("PostToolUse", toolCall={"id": "d3", "name": "run_command", "args": {}})
        self.assertEqual(self.call("PostInvocation", invocationNum=2), {})

    def test_read_only_tool_concurrent_with_learning_py_does_not_trigger_files_changed(self):
        found = self.make()
        read_call = {"id": "ro-1", "name": "read_file", "args": {"Path": str(self.root / "src" / "Worker.cs")}}
        self.assertEqual(self.call("PreToolUse", toolCall=read_call), {})
        # Concurrent learning.py write and even an external edit to a watched file.
        log.add(found, 2, "note", text="concurrent note")
        (self.root / "src" / "Worker.cs").write_bytes((WORKER + "// concurrent\n").encode("utf-8"))
        self.assertEqual(self.call("PostToolUse", toolCall=read_call), {})
        self.assertEqual(self.call("PostInvocation", invocationNum=1), {})

    def test_concurrent_alert_saves_do_not_drop_alerts(self):
        self.make()
        data = {"cwd": str(self.root), "workspacePaths": [str(self.root)], "conversationId": "conv-race"}
        threads = [
            threading.Thread(
                target=antigravity._save_alert,
                args=(data, str(self.root), "owner-%d" % i, "ai-%d" % i, True),
            )
            for i in range(10)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        steps, any_blocking, _ = antigravity._consume_alerts(data, str(self.root))
        self.assertTrue(any_blocking)
        self.assertEqual(len(steps), 10)
        texts_seen = {s["systemMessage"]["systemMessage"] for s in steps}
        self.assertEqual(texts_seen, {"ai-%d" % i for i in range(10)})


class StopTests(Base):
    def setUp(self):
        super().setUp()
        self.proj = self.make({"status": "done", "locked": [], "closing": {"pending": True, "tries": 0}})
        self.closing = commands.closing_text(self.proj, 2)

    def _transcript(self, entries, full_entries=None):
        t = self.tmp / "transcript.jsonl"
        t.write_bytes(("\n".join(json.dumps(e) for e in entries) + "\n").encode("utf-8"))
        if full_entries is not None:
            f = self.tmp / "transcript_full.jsonl"
            f.write_bytes(("\n".join(json.dumps(e) for e in full_entries) + "\n").encode("utf-8"))
        return str(t)

    def test_continues_when_missing_and_allows_when_present(self):
        missing = self._transcript([
            {"step_index": 0, "type": "USER_INPUT", "content": self.closing},
            {"step_index": 1, "type": "PLANNER_RESPONSE", "content": "Hello"},
        ])
        out = self.call("Stop", terminationReason="NO_TOOL_CALL", transcriptPath=missing)
        self.assertEqual(out["decision"], "continue")
        self.assertIn(self.closing, out["reason"])

        present = self._transcript([
            {"step_index": 0, "type": "USER_INPUT", "content": "finish"},
            {"step_index": 1, "type": "PLANNER_RESPONSE", "content": "Done.\n\n" + self.closing},
        ])
        self.assertEqual(self.call("Stop", terminationReason="NO_TOOL_CALL", transcriptPath=present),
                         {"decision": "allow"})

    def test_reads_transcript_full_when_content_is_truncated(self):
        path = self._transcript(
            [
                {"step_index": 0, "type": "USER_INPUT", "content": "finish"},
                {"step_index": 1, "type": "PLANNER_RESPONSE", "content": "short...",
                 "truncated_fields": ["content"]},
            ],
            full_entries=[
                {"step_index": 1, "type": "PLANNER_RESPONSE", "content": self.closing},
            ],
        )
        self.assertEqual(self.call("Stop", terminationReason="NO_TOOL_CALL", transcriptPath=path),
                         {"decision": "allow"})

    def test_ignores_non_no_tool_call_termination_reason(self):
        self.assertEqual(self.call("Stop", terminationReason="USER_CANCELED"), {"decision": "allow"})

    def test_gives_up_after_three_retries(self):
        path = self._transcript([
            {"step_index": 0, "type": "USER_INPUT", "content": "finish"},
            {"step_index": 1, "type": "PLANNER_RESPONSE", "content": "no"},
        ])
        for _ in range(3):
            out = self.call("Stop", terminationReason="NO_TOOL_CALL", transcriptPath=path)
            self.assertEqual(out["decision"], "continue")
        self.assertEqual(self.call("Stop", terminationReason="NO_TOOL_CALL", transcriptPath=path),
                         {"decision": "allow"})


class HooksJsonEndToEndTests(Base):
    def _hooks(self):
        data = json.loads((ROOT / "hooks.json").read_text(encoding="utf-8"))["guided-learning"]
        cmds = {}
        for event, entries in data.items():
            if event in ("PreToolUse", "PostToolUse"):
                cmds[event] = entries[0]["hooks"][0]["command"]
            else:
                cmds[event] = entries[0]["command"]
        return cmds

    @unittest.skipUnless(os.name == "nt", "cmd.exe test on Windows")
    def test_hooks_json_commands_run_through_cmd_exe(self):
        self.make()
        cmds = self._hooks()
        payload = json.dumps({
            "cwd": str(self.root),
            "workspacePaths": [str(self.root)],
            "conversationId": "cmd-e2e",
            "toolCall": {"id": "1", "name": "write_file",
                         "args": {"Path": str(self.root / "src" / "Worker.cs"), "Content": "x"}},
        }).encode("utf-8")
        done = subprocess.run(["cmd", "/c", cmds["PreToolUse"]], cwd=str(ROOT),
                              input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace"))
        out = json.loads(done.stdout.decode("utf-8"))
        self.assertEqual(out["decision"], "deny")
        self.assertIn("locked", out["reason"])

    def test_hooks_json_commands_run_through_posix_sh(self):
        git = shutil.which("git")
        candidates = [shutil.which("sh")]
        if git:
            candidates.append(str(Path(git).parent.parent / "bin" / "sh.exe"))
        sh = next((p for p in candidates if p and os.path.isfile(p)), None)
        if not sh:
            self.skipTest("POSIX sh not available")
        self.make()
        cmds = self._hooks()
        payload = json.dumps({
            "cwd": str(self.root),
            "workspacePaths": [str(self.root)],
            "conversationId": "sh-e2e",
            "toolCall": {"id": "1", "name": "write_file",
                         "args": {"Path": str(self.root / "src" / "Worker.cs"), "Content": "x"}},
        }).encode("utf-8")
        done = subprocess.run([sh, "-c", cmds["PreToolUse"]], cwd=str(ROOT),
                              input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace"))
        out = json.loads(done.stdout.decode("utf-8"))
        self.assertEqual(out["decision"], "deny")
        self.assertIn("locked", out["reason"])


if __name__ == "__main__":
    unittest.main()
