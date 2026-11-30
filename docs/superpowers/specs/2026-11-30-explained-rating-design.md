# Design: an explanation after the third miss in the wrap-up

Date: 2026-11-30. Status: approved by the owner. Two changes for 0.3.0: the explanation in the wrap-up, and phase numbers made optional.

## Why

A concept rated *can't yet* is gone over and asked again with no end, and it blocks `/finish-phase`. An owner who cannot answer is stuck in the wrap-up. The owner wants the wrap-up to always end, without hiding that the answer was given to them.

## Goals

- A question has at most three tries. "I don't know" and the like count as a try.
- After the third miss the AI explains, and the owner says it back in their own words or word for word. Then the question is done.
- The scorecard and the next phase show that the concept was explained, not learned.

## Non-goals

- A skip for the tuning. A missed target already closes with a written reason.
- A skip for the whole wrap-up, the lessons or *Process*.
- Logging every try in `phase-N.json`.

## Anti-goals

- The AI writes the owner's restatement for them.
- An explained concept that looks like *with help* on the scorecard.

## Approaches

- **A. Skill text and the new rating only.** The scripts accept `explained`. The restatement is left to the AI's word.
- **B. A plus a check of the restatement (chosen by the owner).** `/finish-phase` accepts `explained` only when the concept's answer holds the owner's restatement. The same check already looks for answers. It proves the step that matters, at no extra command.
- **C. B plus every try logged.** The script refuses `explained` before three logged misses. Strictest, but one command per try, each a possible permission prompt, and much more rehearsal and repeat-run work.

## The flow, per question

1. The owner answers. Saved under `### <question id>` in *Answers*, unchanged (as today).
2. Points missing: the AI names them, without the answer, and asks again. Saved after `After a hint:` (as today).
3. Still missing: a second hint, the same way, after a second `After a hint:`.
4. Still missing after the third try: the AI explains the missing points, how this project does it, and what it resembles in the owner's background. The owner says it back. Saved, in the owner's words, after a line `After the explanation:`.

A concept is then rated by its questions: `on my own` (all without a hint), `with help` (all after hints), `explained` (at least one needed the explanation).

## What changes

- **Rating `explained`** in `texts.py` and in the ratings that `log rating` accepts.
- **Finish check** (`state._wrap_items`): `explained` counts as rated, like `on my own` and `with help`. For an `explained` concept, at least one of its questions must have a non-empty part after `After the explanation:` in its answer, or a new open item names it: "`<concept>`: your restatement after the explanation is missing."
- **Carry-over** (`state.carry_over`): an `explained` concept is a weak concept, like `with help`, so the next plan gives it a place.
- **Scorecard**: the explain row shows `explained` as it is. No other change.
- **Skill** `summarize-phase`: the flow above replaces steps 2 and 3. It says the restatement is the owner's to type, may be a copy, and is saved unchanged.
- **Docs**: README (wrap-up step), `docs/design.md` (ratings, finish check), CHANGELOG. Version 0.3.0.

## My calls

- `can't yet` stays accepted by `log rating`, so open phases keep working, but the skill no longer uses it; such a concept goes on with the next try. It still blocks `/finish-phase`.
- A hint try reuses `After a hint:`. Only the restatement needs its own line, because only it is checked.
- The check looks at the text of `phase-N.md`, not at who typed it. That the restatement is the owner's stays a judgement of the AI, like the answers today.

## Second change: every phase number optional

The owner wants to type the commands without `N`. `/build-phase` and `/summarize-phase` already take the latest phase (`commands._LATEST`). The other three follow, approved by the owner:

- `/approve-phase [N] [change: reason]` and `/finish-phase [N]`: without a number, the latest phase (`commands.latest`). `change:` works without a number too.
- `/start-phase [N] [skip: reason]`: without a number,
  - no phase yet: phase 1;
  - the latest phase is in planning: that phase, which resumes its planning, as `/start-phase N` does today;
  - otherwise: the phase after the latest. If the latest is not finished, today's refusal lists what is open and how to skip.
  - `/start-phase skip: <reason>`: always the phase after the latest, which skips the latest.
- A typed number still wins. The `Next:` lines keep their number.
- The argument hints become `[N] ...` in the skills, `texts.COMMANDS`, the README table and the table "Descriptions" of `docs/design.md`, word for word alike. The rehearsal checklist gets rows for the forms without a number, and the rehearsal's own checks (`rehearsal._command_checks`) must resolve the number the same way as the command.

## Left to the builder

- The exact parsing of `After the explanation:` inside an answer section (`markdown.py`).
- Tests in `test_log`, `test_state`, `test_skills`, `test_commands`; a rehearsal checklist row if the rehearsal phase can show it; repeat runs as in earlier releases, if the owner wants them.
