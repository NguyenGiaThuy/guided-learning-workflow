# Porting guided learning to another AI tool

Read this first, then the `HANDOFF.md` in your tool's folder. Both are written for an AI agent doing the port.

## What the project is

A plugin for people who build a project with an AI in order to learn. The AI does the surrounding work, the owner of the project writes the key scripts, and every phase ends with a wrap-up. The point is that rules are **enforced by a script and hooks**, not left to the AI's goodwill. A port that only copies the instructions is not a port.

- Behavior and reasons: `claude/docs/design.md`
- The user's view: `claude/README.md`
- Design of the shared code and the tests: `docs/superpowers/specs/2026-12-22-shared-core-and-regression-suite-design.md`

## Layout

| Path | What it is |
|---|---|
| `shared/scripts`, `shared/templates`, `shared/rehearsal` | source of the common code: edit it here only |
| `shared/build.py` | copies those three into each tool's folder; copies are committed |
| `shared/regression/` | the automated rehearsal, see its README |
| `claude/` | the working plugin, and the reference for your port |
| `codex/`, `antigravity/` | the ports |

## What a port needs

1. Your tool's plugin manifest, hook configuration and the six skills (`claude/skills/` is the reference).
2. A layer that turns your tool's hook input into what `shared/scripts/gl/hooks.py` expects, and its answer back.
3. `<tool>/tests/driver.py`, with the methods of `claude/tests/driver.py`.
4. `<tool>/tests/live.py`, like `claude/tests/live.py`: `chat(folder, prompts, saves_notes=False)` returns `checks.Chat`.
5. Your folder's name in `TOOLS` in `shared/build.py`, then `python shared/build.py`.

## Where the shared code assumes Claude Code

Solve these in `shared/` so that one script serves all tools. Do not fork the copies.

| Where | Assumption |
|---|---|
| `gl/version.py` | reads `<tool>/.claude-plugin/plugin.json` |
| `gl/commands.py` (`_PROMPT`) | commands start with `/`, optionally `/guided-learning:` |
| `gl/texts.py` | every message names commands as `/finish-phase` |
| `gl/hooks.py` | Claude's hook input and output; edit tools `Edit`, `Write`, `MultiEdit`, `NotebookEdit`; `CLAUDE_PROJECT_DIR` |
| `gl/setup.py`, `templates/claude-md-section.md` | writes a section into `CLAUDE.md` |
| `regression/run.py` | `--ai` creates `live.Claude`; give each `live.py` one common name, and rename `--claude` |
| `regression/checks.py` | prompts such as `/summarize-phase 2` are written with `/` |
| `regression/steps.py` (`CLOSING`) | expects `/start-phase 3` |

The data folder `.guided-learning/` is also in the shared code, so that one project works with several tools without tying state to any AI tool.

## Rules

- `python shared/build.py` after every change in `shared/`. It refuses to overwrite a copy that was edited by hand.
- The Claude plugin must keep working. Run `cd claude && python -m unittest discover -s tests` (about 5 minutes) and `python shared/regression/run.py`.
- If Claude's copied scripts or templates change, its installed content changes: ask the owner about a version bump.
- Python 3.9 or newer, standard library only. LF line endings.
- **Try first, then design.** Before building, check in a throwaway folder that your tool's hooks really block a command and a file edit, also in non-interactive mode. The facts in your `HANDOFF.md` come from documentation and were not tried.
- If your tool cannot enforce something, tell the owner. Do not replace it with a written instruction and call it done.
- Ask the owner before runs that use their account, and before any commit or push.

## Traps found while building the tests

The first version of the suite reported `passed` for broken behavior. Avoid these in `driver.py` and `live.py`:

- A tool call that your permission settings refuse leaves files unchanged, so a "nothing was changed" check passes. Report a refusal as `not run`.
- Keep **all** the text of a turn, not only the last message.
- An error reply, a hook that crashed, or a permission mode other than the requested one is never a pass.
- Start the tool with only the plugin under test, not the user's own settings and plugins (`claude/tests/repeat/run.py`, `command_of` and `clean_env`).

## Done means

- `python shared/regression/run.py --tool <tool>` has no `failed` line, without weakening a scenario or a check.
- The `--ai` run passes, or each line that does not is explained to the owner.
- The tool's README says how to install it and what is not enforced.
