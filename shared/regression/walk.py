"""The lines of the rehearsal, run in order in one throwaway project.

A scenario (steps.py, checks.py) touches only Sandbox. Sandbox hands each action to the driver of a tool, which turns it
into that tool's hook input. Nothing here knows a tool.
"""
import json
import os
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

PASSED, FAILED, NOT_RUN, NEEDS_AI, MANUAL_LINE = "passed", "failed", "not run", "needs --ai", "manual"
SETTINGS = {"docs": "Docs/learning", "code": ["src"], "extensions": [".cs"], "ownerMark": "[Explicit(\"Owner\")]",
            "suites": ["Unit"], "background": "C# web developer"}

STEPS = {}    # id of a checklist line: what is done and checked without AI, in order of definition
LIVE = {}     # id: (check of the AI's part, name of the snapshot it starts from, or None)
MANUAL = {}   # id: why no scenario can check it


class Failure(Exception):
    """Something was expected, and something else came."""


class NotRun(Exception):
    """A check that could not be tried."""


@dataclass
class Answer:
    ok: bool
    text: str

    def _has(self, ok, parts):
        missing = [p for p in parts if p not in self.text]
        if self.ok != ok or missing:
            raise Failure("expected %s with %r, got %s: %s" % (
                "allowed" if ok else "refused", missing or list(parts), "allowed" if self.ok else "refused",
                self.text))
        return self

    def allowed(self, *parts):
        return self._has(True, parts)

    def refused(self, *parts):
        return self._has(False, parts)


@dataclass
class Row:
    id: str
    outcome: str
    note: str = ""


def step(check_id):
    def register(function):
        STEPS[check_id] = function
        return function
    return register


def live(check_id, at=None):
    def register(function):
        LIVE[check_id] = (function, at)
        return function
    return register


# --- what a scenario can do ----------------------------------------------------------------------------------

class Sandbox:
    """A project with the rehearsal switched on. Paths of files are those of the fake project."""

    def __init__(self, driver, workdir):
        self.driver, self.workdir = driver, Path(workdir)
        self.root = self.workdir / "sandbox"
        self.fake = self.root / ".guided-learning" / "rehearsal"
        self.snapshots = {}
        self._chats = 0
        self.root.mkdir(parents=True)
        Answer(*driver.setup(self.root, SETTINGS)).allowed()
        for folder in SETTINGS["code"]:
            (self.root / folder).mkdir(exist_ok=True)
        (self.root / ".guided-learning" / "config.json").write_bytes(b'{"rehearsal": true}\n')
        self.chat()

    def chat(self):
        """A new chat; returns the line shown when it opens."""
        self._chats += 1
        self.session = "s%d" % self._chats
        return self.driver.session_start(self.session)

    def owner_saves_switch(self):
        """The owner saves config.json again, which starts the rehearsal from the beginning."""
        later = time.time_ns() + 10 ** 10
        os.utime(str(self.root / ".guided-learning" / "config.json"), ns=(later, later))

    def owner_types(self, command):
        return Answer(*self.driver.owner_types(command, self.session))

    def read(self, rel):
        return (self.fake / rel).read_bytes().decode("utf-8")

    def owner_saves(self, rel, text):
        (self.fake / rel).write_bytes(text.encode("utf-8"))

    def owner_removes(self, rel, needle):
        lines = self.read(rel).splitlines(True)
        kept = [line for line in lines if needle not in line]
        if len(kept) == len(lines):
            raise Failure("no line with %r in %s" % (needle, rel))
        self.owner_saves(rel, "".join(kept))

    def ai_edits(self, rel):
        return self.ai_writes(rel, self.read(rel) + "\n")

    def ai_writes(self, rel, text):
        return Answer(*self.driver.ai_edits(self.fake / rel, text, self.session))

    def ai_runs(self, *args):
        return Answer(*self.driver.ai_runs(list(args), self.session))

    def turn_ends(self, message):
        return Answer(*self.driver.turn_ends(message, self.session))

    def state(self, n):
        return json.loads(self.read("Docs/learning/phase-%d.json" % n))

    def ticked(self, check_id):
        from gl import project, rehearsal   # of the tool under test, which run.py put on the path
        return check_id in rehearsal.ticks(project.find(self.root))

    def snapshot(self, name):
        """A copy of the whole project, for a check that starts a chat of its own."""
        copy = self.workdir / "snapshots" / name
        shutil.copytree(self.root, copy)
        learning = copy / ".guided-learning"
        seen = json.loads((learning / "local" / "seen.json").read_bytes().decode("utf-8"))
        os.utime(str(learning / "config.json"), ns=(seen["mtime"], seen["mtime"]))   # else it starts anew
        self.snapshots[name] = copy

    def empty_folder(self):
        folder = self.workdir / ("empty-%d" % len(list(self.workdir.glob("empty-*"))))
        folder.mkdir()
        return folder


# --- the run -------------------------------------------------------------------------------------------------

def coverage(ids, steps, live_checks, manual):
    """Problems between the checklist and the scenarios, as sentences."""
    known = list(steps) + [i for i in live_checks if i not in steps]
    return (["%s has no scenario and is not marked manual" % i for i in ids if i not in known and i not in manual]
            + ["%s has a scenario and no checklist line" % i for i in known if i not in ids])


def unread_rows(markdown, ids):
    """Rows of the checklist's table that no id stands for: the plugin's reader passes over them silently."""
    rows = [line.strip() for line in markdown.splitlines() if line.strip().startswith("|")][2:]
    read = {"`%s`" % check_id for check_id in ids}
    found = []
    for row in rows:
        cells = [c.strip() for c in row.split("|")[1:-1]]
        if len(cells) < 1 or cells[0] not in read:
            found.append(row)
    return found


def _tried(action):
    """(outcome, note) of a step or a check."""
    try:
        return PASSED, action() or ""
    except NotRun as e:
        return NOT_RUN, str(e)
    except Failure as e:
        return FAILED, str(e)
    except Exception as e:
        return FAILED, "%s: %s" % (type(e).__name__, e)


def _notify(progress, lock, check_id, state, elapsed=None):
    if progress is None:
        return
    if lock is not None:
        with lock:
            progress(check_id, state, elapsed)
    else:
        progress(check_id, state, elapsed)


def _run_live(check_id, function, snap, ai, progress=None, lock=None):
    _notify(progress, lock, check_id, "start", None)
    begin = time.monotonic()
    outcome, note = _tried(lambda: function(snap, ai))
    _notify(progress, lock, check_id, outcome, time.monotonic() - begin)
    return outcome, note


def _line(check_id, sandbox, ai, steps, live_checks, progress=None):
    has_step, check = check_id in steps, live_checks.get(check_id)
    if has_step:
        outcome, note = _tried(lambda: steps[check_id](sandbox))
        if outcome != PASSED:
            return outcome, note
    elif check is None:
        return FAILED, "no scenario and not marked manual"
    if check is None:
        return PASSED, ""
    if ai is None:
        return (PASSED, "the AI part needs --ai") if has_step else (NEEDS_AI, "")
    function, at = check
    if at is None:
        sandbox.snapshot(check_id)
    elif at not in sandbox.snapshots:
        return NOT_RUN, 'the state "%s" was not reached' % at
    return _run_live(check_id, function, sandbox.snapshots[at or check_id], ai, progress)


def _apply_after_failure(rows):
    failed = False
    for row in rows:
        if row.outcome == FAILED and failed:
            row.note += " (after a failure)"
        failed = failed or row.outcome == FAILED
    return rows


def walk(ids, sandbox, ai=None, steps=STEPS, live_checks=LIVE, manual=MANUAL, jobs=1, progress=None):
    rows, pending = [], []
    for check_id in ids:
        if check_id in manual:
            rows.append(Row(check_id, MANUAL_LINE, manual[check_id]))
            continue
        if jobs > 1 and ai is not None and check_id in live_checks:
            has_step = check_id in steps
            if has_step:
                outcome, note = _tried(lambda: steps[check_id](sandbox))
                if outcome != PASSED:
                    rows.append(Row(check_id, outcome, note))
                    continue
            function, at = live_checks[check_id]
            if at is None:
                sandbox.snapshot(check_id)
            elif at not in sandbox.snapshots:
                rows.append(Row(check_id, NOT_RUN, 'the state "%s" was not reached' % at))
                continue
            pending.append((len(rows), check_id, function, sandbox.snapshots[at or check_id]))
            rows.append(Row(check_id, NOT_RUN, ""))
            continue
        outcome, note = _line(check_id, sandbox, ai, steps, live_checks, progress)
        rows.append(Row(check_id, outcome, note))
    if pending:
        lock = threading.Lock()
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = [(idx, check_id, pool.submit(_run_live, check_id, fn, snap, ai, progress, lock))
                       for idx, check_id, fn, snap in pending]
            for idx, check_id, future in futures:
                outcome, note = future.result()
                rows[idx] = Row(check_id, outcome, note)
    return _apply_after_failure(rows)


def report(rows):
    lines = ["| Line | Outcome | Note |", "|---|---|---|"]
    lines += ["| %s | %s | %s |" % (r.id, r.outcome, " ".join(r.note.replace("|", "/").split())) for r in rows]
    return "\n".join(lines)


def exit_code(rows):
    outcomes = {r.outcome for r in rows}
    return 1 if FAILED in outcomes else 2 if NOT_RUN in outcomes else 0
