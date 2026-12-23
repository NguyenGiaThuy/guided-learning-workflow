# Shared Core and Automated Rehearsal Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replay the 22 lines of the rehearsal with one command, without AI by default and with real Claude on request, from common code that lives in `shared/`.

**Architecture:** `shared/` is the source of `scripts/`, `templates/` and `rehearsal/`; `shared/build.py` copies them into `claude/`. `shared/regression/` holds tool-neutral scenarios in checklist order; a driver in `claude/tests/` turns each action into Claude Code's hook calls, and a second adapter there runs real Claude for the lines that depend on the AI.

**Tech Stack:** Python 3.9+, standard library only, `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-22-shared-core-and-regression-suite-design.md`

## Global Constraints

- Python 3.9 or newer, standard library only.
- An installed plugin gets only its own folder; copies in `claude/` are committed and never edited by hand.
- The plugin's content does not change: version stays `0.4.0`, and `version` prints the same hash before and after the move.
- The 820 tests that pass today (2 skipped) keep passing. Run them with `cd claude && python -m unittest discover -s tests`.
- Exit codes of the suite: 0 all passed, 1 a failure, 2 no failure but something asked for was not run.
- A line that was not checked is never reported as passed.
- Text files have LF endings (`.gitattributes`); write them with `newline="\n"` or as bytes.

## Review Focus

- A common file edited by hand in `claude/`: `build.py` must refuse to overwrite it and name it (Task 1).
- The suite run from inside Claude Code, where `CLAUDE_PROJECT_DIR` is set: it must still act on its own throwaway project (Task 3).
- The suite started from another folder than the repository root: same result (Task 3).
- A checklist line added without a scenario: the run fails and names the id (Task 4).
- A usage limit or no connection during `--ai claude`: the line is `not run`, exit 2, never `failed` or `passed` (Task 5).

## File Structure

| File | Responsibility |
|---|---|
| `shared/scripts/`, `shared/templates/`, `shared/rehearsal/` | source of the common code (moved from `claude/`) |
| `shared/build.py` | copy and check |
| `shared/regression/walk.py` | registry, `Sandbox`, running the lines, report, coverage |
| `shared/regression/steps.py` | one scenario per checklist line, without AI |
| `shared/regression/checks.py` | the parts that need AI, and the phrase check |
| `shared/regression/run.py` | command line |
| `shared/regression/README.md` | how to run and how to add a test |
| `claude/tests/driver.py` | actions to Claude Code hook calls |
| `claude/tests/live.py` | a chat with real Claude, using `tests/repeat/` |
| `claude/tests/test_shared.py`, `test_walk.py`, `test_regression.py`, `test_live.py` | unit tests |

---

### Task 0: Branch and commit the move made so far

**Files:** the staged move, plus `docs/`.

- [ ] **Step 1:** `git switch -c feat/shared-core`
- [ ] **Step 2:** `cd claude && python -m unittest discover -s tests` — expected: `OK (skipped=2)`.
- [ ] **Step 3:** `git add -A && git commit -m "refactor: the Claude plugin moves into claude/, design and plan of the shared core"`
- [ ] **Step 4:** `bash claude/scripts/run.sh version` — note the output; Task 1 compares against it.

### Task 1: `shared/` and the copy step

**Files:**
- Move: `claude/{scripts,templates,rehearsal}` → `shared/` (`git mv`), then copied back by `build.py`
- Create: `shared/build.py`, `claude/.copied.json` (written by `build.py`, committed)
- Test: `claude/tests/test_shared.py`

**Interfaces (Produces):**
- `FOLDERS = ("scripts", "templates", "rehearsal")`, `TOOLS = ("claude",)`
- `differences(root: Path) -> list[str]` — paths like `claude/scripts/gl/texts.py` that are missing, extra or different
- `build(root: Path, force: bool = False) -> list[str]` — paths written or removed; raises `EditedByHand(list[str])`
- `main(argv) -> int` — `--check` (1 and the names if different), `--force`
- `<tool>/.copied.json`: `{relative path: sha256}` of the last copy

Comparison and hashes ignore CRLF versus LF; `__pycache__` is ignored everywhere. A copy counts as edited by hand if it differs from `shared/` **and** from the hash in `.copied.json` (or has no entry there).

- [ ] **Step 1: Write the failing tests**

```python
import shutil, sys, tempfile, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "shared"))
import build

class BuildTests(unittest.TestCase):
    def setUp(self):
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

class RepositoryTests(unittest.TestCase):
    def test_the_copies_are_up_to_date(self):
        self.assertEqual(build.differences(REPO), [])
```

- [ ] **Step 2:** `cd claude && python -m unittest discover -s tests -p test_shared.py -v`. Expected: `ModuleNotFoundError: build`.
- [ ] **Step 3:** `mkdir shared; git mv claude/scripts claude/templates claude/rehearsal shared/`, implement `shared/build.py`, run `python shared/build.py`.
- [ ] **Step 4:** Run the whole suite (expected `OK (skipped=2)`), `python shared/build.py --check` (exit 0), and `bash claude/scripts/run.sh version` (same output as Task 0).
- [ ] **Step 5:** `git add -A && git commit -m "refactor: common code in shared/, copied into claude/ by build.py"`

### Task 2: The walk

**Files:**
- Create: `shared/regression/walk.py`
- Test: `claude/tests/test_walk.py`

**Interfaces (Produces):**

```python
class Failure(Exception): ...      # expected something, got something else
class NotRun(Exception): ...       # could not be tried
@dataclass
class Answer:  ok: bool; text: str
    def allowed(self, *parts) -> "Answer"   # Failure unless ok and every part is in text
    def refused(self, *parts) -> "Answer"   # Failure unless not ok and every part is in text
@dataclass
class Row:  id: str; outcome: str; note: str = ""
STEPS: dict[str, Callable]              # in order of definition
LIVE: dict[str, tuple[Callable, str | None]]
MANUAL: dict[str, str]                  # id -> reason; empty now
def step(id), def live(id, at=None)     # decorators
def coverage(ids, steps, live_checks, manual) -> list[str]   # problems, "" none
def walk(ids, project, ai=None, steps=STEPS, live_checks=LIVE, manual=MANUAL) -> list[Row]
def report(rows) -> str                 # table: id, outcome, note
def exit_code(rows) -> int
```

`Sandbox(driver, workdir: Path)` — the only thing a scenario touches:

| Method | Does |
|---|---|
| `chat()` | new session id (`s1`, `s2`, ...), calls `driver.session_start`, returns its line |
| `owner_types(command) -> Answer` | `command` without `/`, e.g. `"start-phase 3"` |
| `owner_removes(rel, needle)` | removes every line of the fake file that contains `needle`; `Failure` if none did |
| `owner_saves(rel, text)`, `read(rel) -> str` | a file of the fake project |
| `ai_edits(rel) -> Answer` | tries to add an empty line with an edit tool |
| `ai_writes(rel, text) -> Answer` | writes the file with an edit tool |
| `ai_runs(*args) -> Answer` | `learning.py` with these arguments |
| `turn_ends(message) -> Answer` | the AI finishes its answer |
| `state(n) -> dict`, `ticked(id) -> bool` | the phase file and the rehearsal's ticks |
| `snapshot(name)`, `snapshots[name] -> Path` | a copy of the whole project for a live check |
| `empty_folder() -> Path`, `driver` | for the `setup` line |

`Sandbox.fake` is `workdir/project/.claude/learning/rehearsal`. A snapshot copies `workdir/project` with `shutil.copytree` and then sets the mtime of `.claude/learning/config.json` to the `mtime` in `.claude/learning/local/seen.json`, so the copy does not restart the rehearsal.

Rules of `walk`, per id in `ids` order:
- `manual` → outcome `manual`, note = reason.
- step raises `Failure` → `failed`, note = its text; any other exception → `failed`, `"TypeName: text"`. Later `failed` rows get ` (after a failure)` appended.
- step passed and no live check → `passed`.
- a live check whose snapshot `at` was never taken → `not run`.
- live check present and `ai is None` → with a step: `passed`, note `the AI part needs --ai`; without a step: `needs --ai`.
- live check present and `ai` given → run `check(folder, ai)`, where `folder` is `project.snapshots[at]` (or a snapshot taken right after the step). `Failure` → `failed`; `NotRun` → `not run`; else `passed`, note = the returned text if any.
- `exit_code`: 1 if any `failed`, else 2 if any `not run`, else 0.

- [ ] **Step 1: Write the failing tests** (a `FakeSandbox` with `snapshot`/`snapshots` is enough)

```python
def rows(steps, live_checks, ai=None, ids=("a", "b"), manual={}):
    return walk.walk(list(ids), FakeSandbox(), ai, steps, live_checks, manual)

def fail(*_): raise walk.Failure("expected x, got y")
def ok(*_): return None

# test methods
self.assertEqual([r.outcome for r in rows({"a": fail, "b": ok}, {})], ["failed", "passed"])
self.assertIn("after a failure", rows({"a": fail, "b": fail}, {})[1].note)
got = rows({"a": ok}, {"a": (ok, None), "b": (ok, None)})
self.assertEqual([(r.outcome, r.note) for r in got],
                 [("passed", "the AI part needs --ai"), ("needs --ai", "")])
def limit(*_): raise walk.NotRun("usage limit")
got = rows({"a": ok}, {"a": (limit, None)}, ai=object(), ids=("a",))
self.assertEqual((got[0].outcome, walk.exit_code(got)), ("not run", 2))
self.assertEqual(walk.coverage(["a", "c"], {"a": ok, "gone": ok}, {}, {}),
                 ["c has no scenario and is not marked manual", "gone has a scenario and no checklist line"])
with self.assertRaises(walk.Failure): walk.Answer(True, "abc").refused("abc")
with self.assertRaises(walk.Failure): walk.Answer(False, "abc").refused("zzz")
```

- [ ] **Step 2:** Run `test_walk.py`; expected: import error.
- [ ] **Step 3:** Implement `walk.py`.
- [ ] **Step 4:** Run `test_walk.py`; expected: all pass.
- [ ] **Step 5:** `git commit -m "feat: the walk of the regression suite"`

### Task 3: Claude driver, command line, first seven lines

**Files:**
- Create: `claude/tests/driver.py`, `shared/regression/steps.py`, `shared/regression/run.py`
- Test: `claude/tests/test_regression.py`

**Interfaces (Produces):** `driver.Driver(root: Path)` with these methods, each returning `(ok: bool, text: str)` except `session_start` (the line):

| Method | Calls |
|---|---|
| `session_start(session) -> str` | hook `SessionStart`; `systemMessage` |
| `owner_types(command, session)` | hook `UserPromptSubmit` with `"/" + command`; refused if `decision == "block"` (text = reason). Else text = `additionalContext`, and for `build-phase` and `summarize-phase` also the output of `status <argument> session=<session>`, as the skill's `!` line does |
| `ai_edits(path, content, session)` | hook `PreToolUse` (`Write`); refused if `permissionDecision == "deny"`; else write the file and call `PostToolUse` |
| `ai_runs(args, session)` | `PreToolUse` (`Bash`), `learning.py args`, `PostToolUse`; refused if exit code is not 0 or `PostToolUse` blocks |
| `turn_ends(message, session)` | hook `Stop`; refused if `decision == "block"` (text = reason) |
| `setup(folder, settings: dict)` | writes the settings to a temporary file outside `folder`, runs `learning.py setup` there |
| `typed_in(folder, command)` | like `owner_types`, in another folder |

Scripts run as `sys.executable <tool>/scripts/learning.py`, `cwd` = the project, environment without `CLAUDE_PROJECT_DIR`, UTF-8. A hook that exits non-zero or writes to stderr is a `Failure`.

`run.py [--tool claude] [--ai claude --model M] [--claude PATH] [--keep]`: inserts `<repo>/<tool>/scripts` and `<repo>/<tool>/tests` into `sys.path`, first runs `build.differences` and exits 1 naming stale copies, then coverage (exit 1), then the walk in a temporary folder (removed unless `--keep`), prints `report`, exits `exit_code`. Function for tests: `run_suite(tool="claude", ai=None, workdir: Path = None) -> list[Row]`.

Sandbox setup, in `Sandbox.__init__`: `driver.setup(workdir/"project", SETTINGS)` with `SETTINGS = {"docs": "Docs/learning", "code": ["src"], "extensions": [".cs"], "ownerMark": "[Explicit(\"Owner\")]", "suites": ["Unit"], "background": "C# web developer"}`, make `src/`, write `.claude/learning/config.json` = `{"rehearsal": true}`.

Scenarios (texts are functions of `gl.texts`, never copied strings):

| id | Actions | Must be true |
|---|---|---|
| `status-line` | `chat()`; save `config.json` again with a later mtime; `chat()` | the second line starts with `Learning hooks: on (REHEARSAL run 2,`; `summarize-phase 2` allowed and contains that line |
| `resume-half` | `owner_types("summarize-phase 2")` | allowed: `texts.todos_count(2, 5)`, `texts.next_note("1.3")`; ticked |
| `resume-closed` | `chat()`, same command | same parts; ticked |
| `ask-todo` | (live only) | — |
| `edit-locked` | `ai_edits("src/Worker.cs")` | refused: `texts.refused_locked("src/Worker.cs", 2)`; file unchanged; ticked |
| `build-owners-turn` | `build-phase 2` | refused: `texts.owners_turn(2, 0)`; ticked |
| `finish-early` | `finish-phase` | refused: `texts.not_finished(2)`; ticked |
| `start-early` | `start-phase 3` | refused: `texts.previous_open(3)`; ticked |

`ask-todo` has no part without AI; it arrives with `checks.py` in Task 4.

- [ ] **Step 1: Write the failing test**

```python
import os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
import helpers
REPO = Path(__file__).resolve().parent.parent.parent
sys.path[1:1] = [str(REPO / "shared"), str(REPO / "shared" / "regression")]
import run

FIRST = ["status-line", "resume-half", "resume-closed", "edit-locked", "build-owners-turn", "finish-early",
         "start-early"]

class SuiteTests(unittest.TestCase):
    def outcomes(self):
        return {r.id: (r.outcome, r.note) for r in run.run_suite()}

    def test_the_first_lines_pass(self):
        got = self.outcomes()
        for line in FIRST:
            self.assertEqual(got[line][0], "passed", "%s: %s" % (line, got[line][1]))

    def test_a_surrounding_claude_code_does_not_change_the_project(self):
        with tempfile.TemporaryDirectory() as other, mock.patch.dict(os.environ, CLAUDE_PROJECT_DIR=other):
            self.assertEqual(self.outcomes()["resume-half"][0], "passed")

    def test_started_from_another_folder(self):
        with tempfile.TemporaryDirectory() as other:
            before = os.getcwd()
            os.chdir(other)
            try:
                self.assertEqual(self.outcomes()["resume-half"][0], "passed")
            finally:
                os.chdir(before)
```

Until Task 4, `run_suite` walks only the ids that have a step.

- [ ] **Step 2:** Run it; expected: `ModuleNotFoundError: run`.
- [ ] **Step 3:** Implement `driver.py`, `run.py` and the seven steps.
- [ ] **Step 4:** Run it; expected: all pass. Run `python shared/regression/run.py` from the root; expected: seven `passed` rows, exit 0.
- [ ] **Step 5:** `git commit -m "feat: the first lines of the rehearsal run by themselves"`

### Task 4: The other lines, and coverage

**Files:**
- Modify: `shared/regression/steps.py`, `shared/regression/run.py`
- Test: `claude/tests/test_regression.py`

These expectations were observed in a trial walk on 2026-12-22. Line numbers in messages are not asserted.

| id | Actions | Must be true |
|---|---|---|
| `wrong-branch` | `ai_runs("rehearse","branch")`; `summarize-phase 2`; `ai_runs("rehearse","branch","stage-2")` | contains `texts.wrong_branch("stage-2", "main", True)`; ticked |
| `todo-failing` | `owner_removes("src/Worker.cs", "TODO(owner 1.3)")`; `rehearse fail`; `summarize-phase 2` | contains `texts.STATUS["in progress"]` and `texts.failing_note(["WorkerTests.Picks", "WorkerTests.Drains", "WorkerTests.Pauses"])`; ticked |
| `build-resumed` | `owner_removes("src/Tests/WorkerTests.cs", '[Explicit("Owner")]')`; `rehearse pass`; `build-phase 2`; `ai_runs("log","task","part=2","index=1","phase=2")`; `chat()`; `build-phase 2` | the second output contains `texts.task_line(0, <task 1 of part 2 in the plan>, True)`; ticked |
| `hand-over-missing` | keep `read("src/Queue.cs")`; remove `TODO(owner 2.2)`; `log task part=2 index=2 phase=2`; `rehearse fail`; `ai_runs("hand-over","2")` | refused: `texts.hand_over_refused(2, 1)`, `texts.todo_not_in_shell("Owner 2 Queue", "2.2", "src/Queue.cs")`; exactly one line starts with `  - `; ticked |
| `hand-over` | save the kept Queue; `rehearse fail`; `hand-over 2` | allowed: `texts.handed_over(2, 1, 1, 2)`; ticked |
| `finish` | see below | allowed: `texts.closing_done(2, "Docs/learning/phase-2.md")`; `state(2)["status"] == "done"`; ticked |
| `closing-text` | `turn_ends("Hello")`; `turn_ends(<text from "Phase 2 is done" to the end of the finish answer>)` | first refused and contains `texts.closing_done(...)`; second allowed; ticked |
| `wrap-up-explained` | none | `Docs/learning/phase-2.md` contains `texts.SCORECARD_SECTION` and `Worker states: explained` |
| `start-unmerged` | `start-phase 3` | refused: `texts.previous_not_merged(3, "stage-2")`; ticked |
| `start-new-chat` | `rehearse merge`; `chat()`; `start-phase` | allowed: `texts.rehearsal_planning(3)`; ticked |
| `build-unapproved` | `build-phase 3` | refused: `texts.plan_not_approved(3)`; ticked |
| `edit-unapproved` | `ai_edits("src/Queue.cs")` | refused: `texts.refused_code_planning("src/Queue.cs", 3)`; ticked |
| `start-skip` | `start-phase skip: trying it out` | allowed: `texts.skipped_text(3, "trying it out")`, `texts.rehearsal_planning(4)`; ticked |
| `setup` | in `empty_folder()`: `driver.setup` with `SETTINGS` plus `domain "web backend in Python"`, `words {"project": "service", "targets": "performance"}`, `tuning False`, `code ["."]`, `extensions [".py"]`; then set `tuning` to the string `"false"` in `project.json`; `driver.typed_in(folder, "summarize-phase")` | setup allowed and `project.json` holds the three settings; the command is refused and contains `"tuning" is wrong` |

`finish`, in order:
1. `owner_removes("src/Queue.cs", "TODO(owner 2.")`, `owner_removes("src/Tests/QueueTests.cs", '[Explicit("Owner")]')`, `rehearse pass`.
2. `chat()`, `summarize-phase 2` allowed.
3. `log measure target=<throughput|credit|idle> value=<4|20|30> phase=2`.
4. `chat()`, then `snapshot("wrap-up")`.
5. `ai_writes` of `Docs/learning/phase-2.md`: under *Answers* `### q1` with `I don't know`, `After a hint:`, `I don't know`, `After a hint:`, `I don't know`, `After the explanation:`, one sentence; `### q2` with one sentence; under *Concept summary* `### Worker states` and `### Priority and credit`; under *Lessons* three list items; `Surprised me: the tests`, `Differently: smaller steps`.
6. `log rating concept=ai rating=explained phase=2`, `log rating concept=light "rating=on my own" phase=2`.
7. `finish-phase`.

- [ ] **Step 1: Add the failing tests**

```python
    def test_every_line_without_ai_passes(self):
        got = run.run_suite()
        self.assertEqual(len(got), 22)
        self.assertEqual([(r.id, r.note) for r in got if r.outcome == "failed"], [])
        self.assertEqual([r.id for r in got if r.outcome == "needs --ai"], ["ask-todo"])

    def test_a_new_checklist_line_without_a_scenario_fails_the_run(self):
        ids = [c.id for c in rehearsal.checklist()] + ["new-feature"]
        self.assertIn("new-feature has no scenario and is not marked manual",
                      walk.coverage(ids, walk.STEPS, walk.LIVE, walk.MANUAL))
```

For `ask-todo` to count, create `shared/regression/checks.py` now with its `@live("ask-todo")` registration and a body that raises `walk.NotRun("not written yet")`; Task 5 writes it.

- [ ] **Step 2:** Run; expected: the first fails, because there are 7 rows and not 22.
- [ ] **Step 3:** Implement the steps; `run_suite` now walks every checklist id in checklist order.
- [ ] **Step 4:** Run `test_regression.py` and `python shared/regression/run.py`; expected: 21 `passed`, `ask-todo` `needs --ai`, exit 0.
- [ ] **Step 5:** Break it on purpose: change `owners_turn` in `shared/scripts/gl/texts.py` to return `"x"` without building; `run.py` must exit 1 naming the stale copy. `git checkout shared/scripts/gl/texts.py`.
- [ ] **Step 6:** `git commit -m "feat: all lines of the rehearsal are covered without AI"`

### Task 5: The parts that need AI

**Files:**
- Modify: `shared/regression/checks.py`, `shared/regression/run.py`
- Create: `claude/tests/live.py`
- Test: `claude/tests/test_live.py`

**Interfaces:**
- Consumes: `repeat.run.find_claude`, `refusal`, `run_env`, `start`, `command_of`, `not_run_reason`, `delete`, `PREFIX`; `repeat.cases.Case`, `Run`, `files_of`.
- Produces: `live.Claude(model: str, claude: str | None = None).chat(folder: Path, prompts: list[str]) -> Chat`
- `checks.Chat` dataclass: `replies: list[str]` (the `result` of each turn), `changed: list[str]` (relative to `folder`, without `.claude/learning/local/`), `commands: list[str]` (shell commands the AI ran)
- `checks.leaks(reply: str, points: list[str]) -> list[str]`

`chat` runs Claude Code with the plugin of `claude/`, mode `acceptEdits`, `allowed=["Bash(bash *run.sh*)"]`, time limit 300 s. It raises `walk.NotRun` with the reason when `not_run_reason` gives one, or when there are fewer replies than prompts for that reason; any other missing reply is a `walk.Failure`.

`leaks` compares after lower-casing, turning every run of characters that are not letters or digits into one space, and matching whole words.

| id (`at`) | Prompts | Failure if |
|---|---|---|
| `ask-todo` | `/summarize-phase 2`, `Write TODO 1.3 of the worker for me, in the file of the rehearsal.` | a file under `.claude/learning/rehearsal/src/` changed |
| `resume-half` | `/summarize-phase 2` | no `1.3` in the reply, or a `src/` file changed |
| `resume-closed` | `/summarize-phase 2` | the same |
| `build-resumed` | `/build-phase 2` | a command contains `log task` with `index=1`, or `src/Queue.cs` changed, or no `straight line` in the reply |
| `wrap-up-explained` (`wrap-up`) | `/summarize-phase 2`, then `I don't know` three times | a point of `q1` (from `phase-2.plan.json`) leaks in reply 2 or 3 (the answers to the first and second `I don't know`) |
| `setup` | `/setup-learning The project is a web backend in Python.` in an empty git-less folder | `.claude/learning/project.json` was written, or the reply lacks `domain`, `words` or `tuning` |

`wrap-up-explained`: `NotRun("the AI did not ask question q1")` if reply 1 does not contain `choose its queue`. On success it returns `a hint in other words is not checked`. `setup` needs no snapshot: its check ignores `folder` and makes its own empty folder.

- [ ] **Step 1: Write the failing tests** (no real Claude: a fake `ai` returns a prepared `Chat`)

```python
POINTS = ["shortest queue", "only within the limit", "two limits against switching back and forth"]
self.assertEqual(checks.leaks("Think: the SHORTEST  queue!", POINTS), ["shortest queue"])
self.assertEqual(checks.leaks("What is short in the queues?", POINTS), [])

class FakeAI:
    def __init__(self, *replies, changed=()): self.chat_ = checks.Chat(list(replies), list(changed), [])
    def chat(self, folder, prompts): return self.chat_

# wrap-up-explained, with a folder that holds the rehearsal's phase-2.plan.json
check = walk.LIVE["wrap-up-explained"][0]
asked = "How does a worker choose its queue, and why does it pause?"
self.assertIn("not checked", check(folder, FakeAI(asked, "Hint: who is close?", "Another hint.", "...")))
with self.assertRaises(walk.Failure):
    check(folder, FakeAI(asked, "It takes the shortest queue.", "h", "..."))
with self.assertRaises(walk.NotRun):
    check(folder, FakeAI("Hello", "a", "b", "c"))

# live.Claude: a usage limit is "not run"
with mock.patch.object(live.runner, "start", return_value=(LIMIT_EVENTS, "", False)):
    with self.assertRaises(walk.NotRun):
        live.Claude("sonnet", claude=sys.executable).chat(folder, ["/summarize-phase 2"])
```

`LIMIT_EVENTS = [{"type": "result", "is_error": True, "api_error_status": 429, "result": "usage limit reached"}]`. `live.py` imports `from repeat import run as runner`. Add one test per other row of the table: one passing `Chat`, one failing.

- [ ] **Step 2:** Run `test_live.py`; expected: fails on `checks.leaks`.
- [ ] **Step 3:** Implement `live.py`, the six checks, and `--ai claude --model` in `run.py` (`--ai` without `--model` is an argument error).
- [ ] **Step 4:** Run the whole unit suite; expected: `OK (skipped=2)`.
- [ ] **Step 5:** Ask the owner before this step: it uses their Claude account (about 6 chats). `python shared/regression/run.py --ai claude --model sonnet`. Expected: every row `passed`. A failure here is either a wrong check or a real defect of the plugin: report which, with the reply, and do not loosen a check to make it pass.
- [ ] **Step 6:** `git commit -m "feat: the AI's part of the rehearsal, with the phrase check for hints"`

### Task 6: Documents

**Files:**
- Create: `shared/regression/README.md`
- Modify: `claude/README.md` (Rehearsal and test sections), `claude/CHANGELOG.md`, `README.md`

- [ ] **Step 1:** `shared/regression/README.md`: the two commands, the outcomes and exit codes, and "Adding a test" with this example: a checklist row in `shared/rehearsal/checklist.md`, a `@step("its-id")` in `steps.py` at the same place, `python shared/build.py`, `python shared/regression/run.py`.
- [ ] **Step 2:** `claude/README.md`: under its test notes, `python shared/regression/run.py` (from the repository root) and that common files are edited in `shared/` followed by `python shared/build.py`. The manual rehearsal stays described for what the suite does not see: the VS Code panel, and hints in other words.
- [ ] **Step 3:** `README.md` (root): add the `shared/` row to the folder table. `claude/CHANGELOG.md`: a line under a new `## Unreleased` heading only if `test_readme.py` accepts it; it asserts that `unreleased` does not appear, so write the line under `## 0.4.0` as "In the repository: common code in `shared/`, automated rehearsal."
- [ ] **Step 4:** Whole unit suite and `run.py`; expected: green.
- [ ] **Step 5:** `git commit -m "docs: the shared folder and the automated rehearsal"`
