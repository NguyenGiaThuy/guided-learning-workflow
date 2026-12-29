# Changelog

## 0.5.5 (2026-12-29)

- Antigravity: gate `force_continue` in `PostInvocation` to blocking alerts with a per-turn retry cap (`MAX_FORCE_CONTINUES = 2`), deduplicate repeated alerts within a turn, and store alerts as individual atomic files so parallel `PostToolUse` calls do not race.
- Hooks: skip `PreToolUse`/`PostToolUse` snapshots for known read-only tools and extend the wait window gently while a `.lock` file is held so concurrent tool calls do not trigger false `files_changed` alerts.

## 0.5.4 (2026-12-24)

- You choose the number of wrap-up questions in each phase: `/start-phase` asks, the plan holds it as `questionCount`, and `/approve-phase` checks it.
- `/setup-learning` no longer asks about tuning or the number of questions. A project that has `tuning` or `questions` in `project.json` keeps them: `questions` is now the number the AI suggests, and it counts for a plan without `questionCount`.

## 0.5.3 (2026-12-24)

- You may skip the lessons and the two process sentences of the wrap-up, all or some. The AI says so when it asks, and `phase-N.md` holds `skipped` in their place. A skipped "Differently" is not carried to the next phase.

## 0.5.2 (2026-12-24)

- After the explanation in the wrap-up, the AI asks whether you want to say it back in your own words or go on. Before, it asked until you said it back. Both are rated `explained`, and `phase-N.md` notes when you went on.

## 0.5.1 (2026-12-24)

- Antigravity: the manifest names the repository, so an update checker can find new versions. The README says how to update. Otherwise the plugin is unchanged.

## 0.5.0 (2026-12-24)

- The data folder of a project is `.guided-learning/` instead of `.claude/learning/`, so it belongs to no AI tool. **A project that was set up before must be moved by hand, else the plugin is off there and protects nothing:** rename `.claude/learning` to `.guided-learning`, and replace `.claude/learning` with `.guided-learning` in `.gitignore` and in the section of `CLAUDE.md`. Phase files stay where they are.
- The plugin is for any software project. The default words are `project` and `performance` for every project without `words`, `/setup-learning` suggests neutral settings, and the rehearsal is a new fake project, Job Runner. For other words, set `words` in `project.json`.

## 0.4.1 (2026-12-22)

- A single phase can have no tuning: while planning, the AI asks, and `"tuning": false` in the plan means no targets are needed. The setting of the project is the default.

## 0.4.0 (2026-12-22)

- `/setup-learning` also asks how many wrap-up questions a phase has (`questions`, 1 to 20). `/approve-phase` then needs exactly that many in the plan, and the number is stored at the approval like `tuning`.
- In the repository: common code in `shared/`, automated rehearsal. Otherwise the plugin is unchanged.

## 0.3.1 (2026-12-01)

- A command is recognized when the editor puts a note before it, such as which file was opened. Before, such a command reached the AI but not the hook: the turn did not move on, and a hand-over was refused.

## 0.3.0 (2026-11-30)

- After the third miss of a wrap-up question the AI explains, and the owner says the explanation back. The concept is rated `explained`, `/finish-phase` checks that the restatement is saved, and the concept is carried to the next phase as weak.
- The number `[N]` is optional for every command. Without it, `/start-phase` takes the phase after the latest or resumes the one being planned, and the other commands take the latest.

## 0.2.0 (2026-11-26)

- `/setup-learning` asks for the field of the project (`domain`), two words for the texts (`words`) and whether phases have tuning (`tuning`). Every fixed text uses the project's words.
- With `"tuning": false` a phase needs no targets and goes from the build straight to the wrap-up.

## 0.1.0 (2026-11-26)

First version.

- Six commands: `/setup-learning`, `/start-phase`, `/approve-phase`, `/build-phase`, `/summarize-phase`, `/finish-phase`.
- Hooks that check the commands, show the status line, refuse edits of locked files, notice changes by another route, and ask for the closing text.
- A phase that is open on another branch is named there, and its scripts stay locked.
- Records and test results through one script (NUnit 3, JUnit XML, or lines of `name,pass` and `name,fail`), and a scorecard per phase.
- Rehearsal on a fake project, with a checklist and reports.
- Unit tests and a runner for repeat runs with Claude Code.
