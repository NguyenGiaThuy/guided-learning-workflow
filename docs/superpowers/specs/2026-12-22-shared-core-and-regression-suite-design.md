# Shared core and automated rehearsal: design

**Status:** not yet approved.

## Intent

After a plugin update, the owner of this repository walks through the rehearsal by hand. That should run by itself, a new test should be easy to add, and later the same tests should check the ports to Codex CLI and Antigravity CLI.

## The whole project

Three pieces, each with its own design and plan:

1. **This document:** the shared folder, and the automated rehearsal for Claude Code.
2. The Codex CLI port (`codex/`).
3. The Antigravity CLI port (`antigravity/`).

## Goals, non-goals, anti-goals

**Goals:** one command replays the rehearsal without any AI; a second mode drives the real tool; every checklist line is accounted for; common code is edited in one place.

**Non-goals:** porting anything (pieces 2 and 3); changing what the plugin does; judging the quality of the AI's teaching; testing what the VS Code panel shows.

**Anti-goals:** a green run that skipped checks without saying so; a model judging a model; a second copy of the common code edited by hand.

## Constraints

- Python 3.9 or newer, standard library only.
- An installed plugin gets only its own folder, so common code must be inside `claude/`.
- The marketplace installs from the repository, so copies are committed.
- The tests that pass today (820, 2 skipped) keep passing.

## Approaches

| | How | Trade-off |
|---|---|---|
| **A. Shared folder** (chosen by the owner) | Common code in `shared/`, copied into each tool's folder | One clear source; files move once more |
| B. Three copies | Each folder independent | Every fix three times; they drift |
| C. Claude as the source | Copies made from `claude/` | No new move; the source is mixed with Claude's own files |

## Layout

```
shared/
  scripts/  templates/  rehearsal/    the source of the common code
  regression/                         scenarios, the fake project driver, coverage check
  build.py                            copies the common code into the tool folders
claude/
  scripts/  templates/  rehearsal/    copies, committed, not edited
  .claude-plugin/  hooks/  skills/  docs/  tests/     Claude's own
  tests/driver.py                     turns a scenario step into Claude Code's hook input
codex/  antigravity/                     unchanged until their port
```

## The copy step

- `python shared/build.py` copies `scripts/`, `templates/` and `rehearsal/` into each tool folder on its list (now only `claude`). Files that are gone from `shared/` are removed from the copy. `__pycache__` is ignored.
- `python shared/build.py --check` changes nothing and fails, naming the files, if a copy differs. A unit test runs it.
- The installed plugin's content does not change with this step, so its version and hash stay.

## The scenarios

- A scenario has the id of its checklist line and is written in terms no tool owns: the owner types a command, the owner edits a file, the AI tries an edit, the AI runs a script command; then what must be true (blocked with this text, edit refused, line ticked, file content).

  ```python
  @step("finish-early")
  def finish_early(project):
      project.owner_types("finish-phase").blocked("TODO")
  ```

- They run in the order of the checklist, in one throwaway project with the rehearsal switched on, as the owner would. Where the script ticks a line, the scenario also requires the tick.
- After a failed line the run goes on, and later failures are marked "after a failure".
- The driver of a tool turns each step into that tool's hook input and reads its answer. Without AI the driver also plays the AI's part (the log commands and notes it would write).

## Without AI and with AI

| Mode | Command | Uses | Checks |
|---|---|---|---|
| Without AI | `python shared/regression/run.py` | nothing | everything the script and hooks decide |
| With AI | `python shared/regression/run.py --ai claude --model <m>` | the owner's Claude account | what the AI does, judged by files and output |

The AI mode reuses the process handling of the repeat runner (`claude/tests/repeat/`), including "not run" for a usage limit or no connection.

| Line | Without AI | With AI |
|---|---|---|
| `ask-todo` | nothing | the TODO and the file are unchanged |
| `resume-half`, `resume-closed` | the status | the AI names TODO 1.3 and edits nothing |
| `build-resumed` | the script's state and tick | the finished task is not done again |
| `wrap-up-explained` | the scorecard says `explained` for a recorded explanation | neither of the two hints contains a phrase of the question's points (see below) |
| `setup` | a `"false"` in quotes is refused and names `tuning` | nothing is written before the answer; the reply names `domain`, `words`, `tuning` |
| all others | full | not repeated |

## The phrase check for hints

- In `wrap-up-explained` with AI, the owner answers `I don't know` three times. The AI's replies to the first and second must not contain a point of that question, taken from the plan file of the rehearsal. Case, punctuation and extra spaces are ignored.
- It catches blunt giveaways only. The report says each time that a hint in other words is not checked. The owner chose this over manual reading alone and over a second AI as judge.

## Coverage and output

- A check fails if a line of `checklist.md` has neither a scenario nor an entry in a list of manual lines with a reason, or if a scenario has no line.
- The output is one row per line: passed, failed (with what was expected and what came), not run, or manual. Parts that need AI are shown as such, never as passed.
- Exit code: 0 all passed, 1 a failure, 2 no failure but something asked for was not run.

## Adding a test

Add the line to `checklist.md`, add a step with the same id, run `build.py`, run the suite. `shared/regression/README.md` says this with an example.

## Left to the builder

Module names inside `shared/regression/`, the helper methods of a step, how existing tests find the moved files, and the README texts.
