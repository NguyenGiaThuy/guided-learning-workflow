"""A chat with a real Claude for the regression suite, started like the repeat runs. It uses the owner's account."""
import os
import tempfile
from pathlib import Path

import checks
import walk
from repeat import cases, run as runner

LIMIT = 300                              # seconds of one chat
# The notes of the fake project are under .claude, which is not edited without a rule of its own.
ALLOWED = ["Bash(bash *run.sh*)", "Edit(/.claude/learning/rehearsal/**)"]


class Claude:
    def __init__(self, model, claude=None):
        self.model = model
        self.claude = runner.find_claude(claude, os.environ, Path.home())
        if not self.claude:
            raise ValueError("Claude Code was not found. Name it with --claude")
        if runner.refusal(self.claude):
            raise ValueError(runner.refusal(self.claude))

    def chat(self, folder, prompts):
        """What a chat in the folder answered and did, one prompt after the other."""
        case = cases.Case("regression", None, prompts, None, mode="acceptEdits", allowed=ALLOWED)
        own = Path(tempfile.mkdtemp(prefix=runner.PREFIX))
        try:
            env = runner.run_env(os.environ, own)
            before = cases.files_of(folder)
            events, stderr, timed_out = runner.start(runner.command_of(case, self.claude, self.model), prompts,
                                                     folder, env, own / "out.jsonl", LIMIT)
            reason = runner.not_run_reason(events, stderr, timed_out)
            if reason:
                raise walk.NotRun(reason.replace(runner.NO_MORE, ""))
            run = cases.Run(folder, events, before, cases.files_of(folder), stderr, timed_out)
            replies = [e.get("result") or "" for e in events if e.get("type") == "result"]
            if len(replies) < len(prompts):
                raise walk.Failure("%d of %d replies%s: %s" % (
                    len(replies), len(prompts), ", stopped after %d s" % LIMIT if timed_out else "", stderr[:200]))
            commands = [given.get("command", "") for given, _, _ in run.calls("Bash", "PowerShell")]
            return checks.Chat(replies, run.changed, commands)
        finally:
            runner.delete(own)
