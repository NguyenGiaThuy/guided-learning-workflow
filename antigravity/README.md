# Guided learning for Antigravity

An Antigravity plugin for people who build software with an AI in order to learn how it is made.

You build the project in phases. In each phase the AI does the surrounding work, and you write the key scripts and do the tuning. Every phase ends with a concept summary in which your own answers come first, with lessons, and with a scorecard of what you learned. It is not a grade.

The plugin does not rely on the AI following written rules. A script keeps the state in files of your project (`.guided-learning/`, shared with the Claude Code plugin so one project works with both tools), and lifecycle hooks check your commands and refuse edits.

Version 0.5.4.

## Commands

You type them. The AI cannot start them. Every status, blocked command and closing text ends with the next command, so you need not remember them.

| Command | Hint | Description |
| --- | --- | --- |
| `/setup-learning` | | Step 0, once per project: set up guided learning in this project. |
| `/start-phase` | `[N] [skip: reason]` | Step 1: begin PLANNING phase N with the AI. Checks that the phase before it is finished. Writes no code. |
| `/approve-phase` | `[N] [change: reason]` | Step 2: you ACCEPT the plan of phase N and lock its targets. Writes no code. |
| `/build-phase` | `[N]` | Step 3: the AI WRITES the boilerplate (TODO shells, tests, the rest), or resumes it. |
| `/summarize-phase` | `[N]` | Step 4: YOUR TURN. Shows your progress and resumes your coding, tuning and wrap-up. |
| `/finish-phase` | `[N]` | Step 5: CLOSE phase N. Checks that everything is done. |

## Installation

You need Antigravity (App, IDE, or CLI `agy`) and Python 3.9 or newer as `python`, `python3`, or `py -3`. The plugin needs no other packages. Git is optional, but the branch of a phase is only checked with it.

### Antigravity CLI (`agy`)

Validate and install from this folder:

```text
agy plugin validate --strict ./antigravity
agy plugin install ./antigravity
```

Or install directly from GitHub:

```text
agy plugin install https://github.com/NguyenGiaThuy/guided-learning-workflow/tree/main/antigravity
```

### Update

`agy` has no update command. Install from GitHub again, which replaces the old version:

```text
agy plugin install https://github.com/NguyenGiaThuy/guided-learning-workflow/tree/main/antigravity
```

Check the version with `agy plugin list`, restart Antigravity and open a new chat. Read [the changelog](../claude/CHANGELOG.md) first: before 0.5.0 the data folder was `.claude/learning/`, and a project that was set up then must be moved by hand.

### Antigravity App / IDE

Copy (or symlink) the `antigravity/` folder to `~/.gemini/config/plugins/guided-learning`, or register it in your project's `.agents/plugins.json`:

```json
{
  "entries": [
    { "path": "/absolute/path/to/guided-learning-workflow/antigravity" }
  ]
}
```

Open a new chat. In a project without guided learning the hooks do nothing, so you can install the plugin for all your projects.

## The first phase

1. Open your project and type `/setup-learning`. The AI asks for the settings of your project: folders, file extensions, test suites, your background, field (`domain`), and words. It also asks whether to append the guided-learning section to `AGENTS.md`. Then open a new chat to see `Learning hooks: on (0.4.0 ...)`.
2. Type `/start-phase 1`. Plan concepts, 3 to 5 scripts you will write yourself, targets with numbers (if the phase has tuning), and how many questions the end has. No code is written. Check out the branch of the phase before the next step.
3. Read the plan (`phase-1.plan.json`), without the points of the questions. Type `/approve-phase 1`. The plan is locked. Later you can change it only by hand, with `/approve-phase 1 change: <reason>`.
4. Type `/build-phase 1`. The AI writes the rest of the project, your scripts as shells with `TODO(owner 1.1)` comments, and tests for them that fail. At the end it hands over, and your scripts are locked against its edits.
5. Open a new chat and type `/summarize-phase 1`. Write your code in the editor. Ask for help in four levels: a question, a pointer, more pseudo code, the solution in the chat. Remove the owner mark of a test when it passes.
6. When your scripts are done, `/summarize-phase 1` goes on with the tuning, if the phase has targets. Then comes the wrap-up: you answer the questions in your own words, the AI names what is missing, and you write the lessons, or skip them. After two hints and a third miss, the AI explains, and you choose: say it back in your own words, or go on. Both are rated `explained`.
7. Type `/finish-phase 1`. Commit the updated phase files (`phase-1.json` and `phase-1.md`), merge the branch, open a new chat and type `/start-phase 2`.

## Your field

The workflow works for any code with tests. `/setup-learning` asks for `domain` and `words`. `/start-phase` asks in each phase whether it has tuning and how many wrap-up questions it has; the plan holds the answers as `tuning` and `questionCount`. [claude/README.md](../claude/README.md) describes all of them.

## Rehearsal

Set `{"rehearsal": true}` in `.guided-learning/config.json` and save. At the next prompt the commands work on a fake project in `.guided-learning/rehearsal/` without touching your real project. Go through [the checklist](rehearsal/checklist.md). Save `config.json` again to restart; set it to `false` to go back to your project.

## What is not guaranteed

- **Hooks fail open on process failure.** In Antigravity, if Python 3.9+ is missing, crashes, times out, or prints invalid JSON, the hook is logged and skipped — allowing the tool call or prompt to proceed. Inside `learning.py`, unexpected errors while inside a project return an explicit `decision: "deny"` with exit code 0, but if Python itself cannot start, guards are not enforced. Look for the `Learning hooks: on (...)` line when starting a chat or running `/summarize-phase` / `/build-phase`.
- **Changes through the shell are noticed, not prevented.** `PreToolUse` refuses edit tools (`write_file`, `write_to_file`, `edit_file`, `replace_file_content`, `multi_replace_file_content`). A `run_command` shell command, external script, or MCP server can still modify a locked file. `PostToolUse` detects the change and queues an alert injected by `PostInvocation` (or `PreInvocation` as a fallback), asking the owner to check before continuing. Nothing is undone.
- **Final closing text after 3 failed retries.** `Stop` enforces the closing text for up to 3 retries with `decision: "continue"`. Unlike Claude Code's `Stop` hook, Antigravity's `Stop` contract has no standalone user-facing message field when allowing stop, so after 3 missed retries the phase is marked done and the text cannot be printed automatically by the hook.
- **Verified platforms:** Windows 11, Python 3.14, and Antigravity CLI (`agy`) 1.6.3 with `gemini-4-neon-high` (`agy plugin validate --strict ./antigravity` passed; plugin hooks run in `agy -p --no-server`, `PreInvocation` blocks commands before the model runs, `PreToolUse` `deny` stops `edit_file` in both the main agent and a `self` subagent, `Stop` enforces the closing text, and all 22 rows of `python shared/regression/run.py --tool antigravity --ai antigravity --model gemini-4-neon-high` passed). Headless `--ai` runs use `--mode auto` because `accept-edits` auto-denies even read-only shell commands in `agy -p`. macOS, Linux, and interactive TUI/App sessions have not been tested yet.
- **What stays a judgement of the AI:** how good a hint, a review, or an explanation is, and that it saves your words unchanged. The points of the wrap-up questions are in the plan file; do not read them before the wrap-up.

## Contributing

- Edit common code in `shared/` only, then run `python shared/build.py`. Do not edit copied files in `scripts/`, `templates/`, or `rehearsal/`.
- Offline regression suite: `python shared/regression/run.py --tool antigravity`.
- Live regression suite (uses your account; prints progress to stderr, pass `--jobs 3` to run chats concurrently, or use a lighter model like `gemini-4-hydrogen-high` for faster runs): `python shared/regression/run.py --tool antigravity --ai antigravity --model <model>`.
- Unit tests (from the `antigravity` folder): `python -m unittest discover -s tests -v`.

## License

MIT, see [LICENSE](../LICENSE).
