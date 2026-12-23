# Automated rehearsal

Replays the lines of [the checklist](../rehearsal/checklist.md) in a throwaway project. Run from the repository root.

| Command | Checks | Uses |
|---|---|---|
| `python shared/regression/run.py` | what the script and the hooks decide in the lines of the checklist | nothing; under a minute |
| `python shared/regression/run.py --ai claude --model <model>` | also what the AI does | your Claude account, about 6 chats |

The chats run with `--permission-mode acceptEdits`; the wrap-up chat runs in `auto`, so that it can save its notes.

`--keep` keeps the throwaway project and names its folder. `--program <program>` (`--claude` alias) names the CLI binary if it is not found. `--jobs <N>` runs up to `N` live `--ai` chats concurrently and prints live progress to stderr (a lighter model such as `gemini-4-hydrogen-high` or `gemini-4-neon-low` finishes much faster than `gemini-4-neon-high`).

## Outcomes

| Outcome | Meaning |
|---|---|
| `passed` | checked and as expected. The note `the AI part needs --ai` says what was not checked. |
| `failed` | not as expected. The note says what came. `(after a failure)`: an earlier failure may be the cause, since the lines share one project. |
| `needs --ai` | the line is only about the AI |
| `not run` | asked for, but not possible: no connection, a usage limit, or the AI never got that far |
| `manual` | no scenario can check it |

Exit code: 0 all passed, 1 something failed, 2 nothing failed but something was not run.

## What it does not see

- How Claude Code is wired to the plugin: the suite calls `learning.py` itself, not through `hooks.json`, `run.sh` or the skills. The unit tests check those, and `--ai` runs them for real.
- With `--ai`: code written in the chat instead of the file, the words suggested by `/setup-learning`, and a chat closed in the middle of an answer. The notes of the run say so.
- How things look in the VS Code panel.
- A hint that gives the answer away in other words. Only the exact phrases of the question's points are looked for.
- The wording of the plugin's texts: the scenarios take them from the plugin. The unit tests cover the wording.

## Adding a test

1. Add a row with a new id to the table in `shared/rehearsal/checklist.md`.
2. Add a scenario with that id to [steps.py](steps.py), at the same place in the order:

   ```python
   @step("finish-early")
   def finish_early(sandbox):
       sandbox.owner_types("finish-phase").refused(texts.not_finished(2))
   ```

   A part that depends on the AI goes to [checks.py](checks.py) with `@live("its-id")`. A line that nothing can check is named in `MANUAL` of [walk.py](walk.py), with the reason.
3. `python shared/build.py`
4. `python shared/regression/run.py`

A checklist line without a scenario fails the run.

## Another tool

A tool needs `<tool>/tests/driver.py` with the methods of [Claude's](../../claude/tests/driver.py), an adapter with `chat(folder, prompts, saves_notes=False)` like [live.py](../../claude/tests/live.py), and its name in `TOOLS` of [build.py](../build.py). The scenarios stay as they are.
