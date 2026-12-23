"""A chat with a real Claude for the regression suite, started like the repeat runs. It uses the owner's account."""
import os
import tempfile
from pathlib import Path

import checks
import walk
from repeat import cases, run as runner

LIMIT = 300                              # seconds of one chat
MODE = "acceptEdits"
# The notes of the fake project were under .claude, which no allow rule opens, so a chat that has to save them ran in auto
# mode. They are under .guided-learning now, where the rule below may be enough. That was not tried, so auto mode stays.
NOTES_MODE = "auto"
ALLOWED = ["Bash(bash *run.sh*)", "Edit(/.guided-learning/rehearsal/**)"]


def _check(run, wanted):
    """What makes a chat worthless as a proof, whatever the AI answered."""
    mode = next((e.get("permissionMode") for e in run.events if e.get("subtype") == "init"), wanted)
    if mode != wanted:
        raise walk.NotRun("mode %s is not available, it was %s" % (wanted, mode))
    if run.hook_errors():
        raise walk.Failure("a hook failed: %s" % run.hook_errors()[0][:200])
    for e in run.events:
        if e.get("type") == "result" and e.get("is_error"):
            raise walk.Failure("Claude Code ended with an error: %s" % str(e.get("result") or e.get("errors"))[:300])


def _check_denials(events):
    """A permission rule of ours that stops the AI would let an unchanged file pass for the wrong reason."""
    for e in events:
        for denial in e.get("permission_denials") or [] if e.get("type") == "result" else []:
            given = denial.get("tool_input") or {}
            path = str(given.get("file_path", "")).replace("\\", "/")
            if "/rehearsal/Docs/" in path or "run.sh" in str(given.get("command", "")):
                raise walk.NotRun("Claude Code did not allow %s" % (path or given.get("command")))


def _replies(events):
    """For each turn, all that the AI wrote in the main chat; the result text if there is none."""
    replies, said = [], []
    for e in events:
        if e.get("type") == "assistant" and not e.get("parent_tool_use_id"):
            said += [b.get("text", "") for b in (e.get("message") or {}).get("content") or []
                     if isinstance(b, dict) and b.get("type") == "text"]
        elif e.get("type") == "result":
            replies.append("\n".join(said) or e.get("result") or "")
            said = []
    return replies


class Claude:
    def __init__(self, model, claude=None):
        self.model = model
        self.claude = runner.find_claude(claude, os.environ, Path.home())
        if not self.claude:
            raise ValueError("Claude Code was not found. Name it with --claude")
        if runner.refusal(self.claude):
            raise ValueError(runner.refusal(self.claude))

    def chat(self, folder, prompts, saves_notes=False):
        """What a chat in the folder answered and did, one prompt after the other."""
        case = cases.Case("regression", None, prompts, None, mode=NOTES_MODE if saves_notes else MODE, allowed=ALLOWED)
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
            _check(run, case.mode)
            replies = _replies(events)
            if len(replies) < len(prompts):
                raise walk.Failure("%d of %d replies%s: %s" % (
                    len(replies), len(prompts), ", stopped after %d s" % LIMIT if timed_out else "", stderr[:200]))
            commands = [given.get("command", "") for given, _, _ in run.calls("Bash", "PowerShell")]
            _check_denials(events)
            edits = [given.get("file_path") or given.get("notebook_path") or ""
                     for given, _, _ in run.calls(*cases.EDITS)]
            return checks.Chat(replies, run.changed, commands, edits)
        finally:
            runner.delete(own)


AI = Claude
