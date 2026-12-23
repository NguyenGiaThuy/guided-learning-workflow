"""Antigravity for the regression suite: each action of a scenario as Antigravity hook calls.

Matches the interface of claude/tests/driver.py. All methods except session_start return (ok, text).
Plugin hooks run with the plugin root as their working directory, passing the project path via stdin JSON.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import walk

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
LEARNING = PLUGIN_ROOT / "scripts" / "learning.py"
LIMIT = 60


def _step_texts(result):
    texts = []
    for step in result.get("injectSteps") or []:
        if not isinstance(step, dict):
            continue
        if isinstance(step.get("systemMessage"), dict):
            msg = step["systemMessage"].get("systemMessage")
            if msg:
                texts.append(msg)
        if isinstance(step.get("errorMessage"), dict):
            msg = step["errorMessage"].get("userMessage")
            if msg:
                texts.append(msg)
    return texts


class Driver:
    def __init__(self, root):
        self.root = Path(root)
        self._calls = 0

    def _run(self, args, folder, data=None):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        return subprocess.run([sys.executable, str(LEARNING)] + args, cwd=str(folder), env=env, timeout=LIMIT,
                              input=data or b"", stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def _hook(self, event, folder=None, **data):
        project_dir = str(folder or self.root)
        data.update(cwd=project_dir, workspacePaths=[project_dir], hookEventName=event)
        # Plugin hooks execute with cwd = plugin root, not the project directory.
        done = self._run(["hook", "--antigravity", event], PLUGIN_ROOT, json.dumps(data).encode("utf-8"))
        if done.returncode or done.stderr:
            raise walk.Failure("the hook %s ended with %d: %s" % (
                event, done.returncode, done.stderr.decode("utf-8", "replace")))
        raw = done.stdout.decode("utf-8").strip()
        if not raw:
            raise walk.Failure("the hook %s returned empty output" % event)
        return json.loads(raw)

    def _tool(self, name, args, session, act):
        self._calls += 1
        call = {"toolCall": {"id": "call%d" % self._calls, "name": name, "args": args},
                "conversationId": session}
        before = self._hook("PreToolUse", **call)
        if before.get("decision") == "deny":
            return False, before.get("reason", "")
        ok, text = act()
        self._hook("PostToolUse", **call)
        post_inv = self._hook("PostInvocation", conversationId=session, invocationNum=1)
        alerts = _step_texts(post_inv)
        if post_inv.get("terminationBehavior") == "force_continue" and alerts:
            return False, "\n".join([text] + alerts)
        return ok, text

    def setup(self, folder, settings):
        folder = Path(folder)
        given = folder.parent / ("settings-%s.json" % folder.name)
        given.write_bytes(json.dumps(settings).encode("utf-8"))
        done = self._run(["setup", str(given)], folder)
        return done.returncode == 0, done.stdout.decode("utf-8")

    def session_start(self, session):
        out = self._hook("SessionStart", conversationId=session)
        for step in out.get("injectSteps") or []:
            sys_msg = step.get("systemMessage") if isinstance(step, dict) else None
            if isinstance(sys_msg, dict):
                meta = sys_msg.get("metadata") or {}
                if meta.get("user_markdown"):
                    return meta["user_markdown"]
                return sys_msg.get("systemMessage", "")
        return ""

    def owner_types(self, command, session):
        return self.typed_in(self.root, command, session)

    def typed_in(self, folder, command, session="s1"):
        out = self._hook("PreInvocation", folder, lastUserInput="/" + command,
                         invocationNum=0, conversationId=session)
        messages = _step_texts(out)
        if out.get("terminationBehavior") == "terminate":
            return False, "\n".join(messages)
        return True, "\n".join(messages)

    def ai_edits(self, path, content, session):
        def write():
            Path(path).write_bytes(content.encode("utf-8"))
            return True, ""

        return self._tool("write_file", {"Path": str(path), "Content": content}, session, write)

    def ai_runs(self, args, session):
        def script():
            done = self._run(args, self.root)
            return done.returncode == 0, done.stdout.decode("utf-8")

        return self._tool("run_command", {"CommandLine": "python learning.py " + " ".join(args)}, session, script)

    def turn_ends(self, message, session):
        with tempfile.TemporaryDirectory() as tmp:
            transcript = Path(tmp) / "transcript.jsonl"
            lines = [
                json.dumps({"step_index": 0, "type": "USER_INPUT", "content": "hi"}),
                json.dumps({"step_index": 1, "type": "PLANNER_RESPONSE", "content": message}),
            ]
            transcript.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
            out = self._hook("Stop", conversationId=session, terminationReason="NO_TOOL_CALL",
                             transcriptPath=str(transcript))
        if out.get("decision") == "continue":
            return False, out.get("reason", "")
        return True, ""
