"""Claude Code for the regression suite: each action of a scenario as the hook calls Claude Code would make.

A driver of another tool has the same methods. All but session_start return (ok, text).
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import walk

LEARNING = Path(__file__).resolve().parent.parent / "scripts" / "learning.py"
SHOWS_STATUS = ("build-phase", "summarize-phase")   # their skills insert the output of `status`
LIMIT = 60                                          # seconds of one script


class Driver:
    def __init__(self, root):
        self.root = Path(root)
        self._calls = 0

    # --- the script ---

    def _run(self, args, folder, data=None):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        return subprocess.run([sys.executable, str(LEARNING)] + args, cwd=str(folder), env=env, timeout=LIMIT,
                              input=data or b"", stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def _hook(self, event, folder=None, **data):
        folder = folder or self.root
        data.update(cwd=str(folder), hook_event_name=event)
        done = self._run(["hook", event], folder, json.dumps(data).encode("utf-8"))
        if done.returncode or done.stderr:
            raise walk.Failure("the hook %s ended with %d: %s" % (
                event, done.returncode, done.stderr.decode("utf-8", "replace")))
        return json.loads(done.stdout.decode("utf-8")) if done.stdout.strip() else {}

    def _tool(self, name, tool_input, session, act):
        """One tool call: ask before, do it, look after. (False, why) if refused or reported."""
        self._calls += 1
        call = {"tool_name": name, "tool_input": tool_input, "tool_use_id": "call%d" % self._calls,
                "session_id": session}
        before = self._hook("PreToolUse", **call).get("hookSpecificOutput", {})
        if before.get("permissionDecision") == "deny":
            return False, before.get("permissionDecisionReason", "")
        ok, text = act()
        after = self._hook("PostToolUse", **call)
        if after.get("decision") == "block":
            return False, "\n".join([text, after.get("reason", "")])
        return ok, text

    # --- what a scenario does ---

    def setup(self, folder, settings):
        folder = Path(folder)
        given = folder.parent / ("settings-%s.json" % folder.name)
        given.write_bytes(json.dumps(settings).encode("utf-8"))
        done = self._run(["setup", str(given)], folder)
        return done.returncode == 0, done.stdout.decode("utf-8")

    def session_start(self, session):
        return self._hook("SessionStart", session_id=session).get("systemMessage", "")

    def owner_types(self, command, session):
        return self.typed_in(self.root, command, session)

    def typed_in(self, folder, command, session="s1"):
        out = self._hook("UserPromptSubmit", folder, prompt="/" + command, session_id=session)
        if out.get("decision") == "block":
            return False, out.get("reason", "")
        text = out.get("hookSpecificOutput", {}).get("additionalContext", "")
        name, _, argument = command.partition(" ")
        if name in SHOWS_STATUS:   # the `!` line of the skill
            done = self._run(["status"] + argument.split() + ["session=" + session], folder)
            if done.returncode:
                return False, "status failed: " + (done.stdout + done.stderr).decode("utf-8", "replace")
            text = "\n".join([text, done.stdout.decode("utf-8")])
        return True, text

    def ai_edits(self, path, content, session):
        def write():
            Path(path).write_bytes(content.encode("utf-8"))
            return True, ""

        return self._tool("Write", {"file_path": str(path), "content": content}, session, write)

    def ai_runs(self, args, session):
        def script():
            done = self._run(args, self.root)
            return done.returncode == 0, done.stdout.decode("utf-8")

        return self._tool("Bash", {"command": "run.sh " + " ".join(args)}, session, script)

    def turn_ends(self, message, session):
        out = self._hook("Stop", session_id=session, last_assistant_message=message)
        if out.get("decision") == "block":
            return False, out.get("reason", "")
        return True, out.get("systemMessage", "")
