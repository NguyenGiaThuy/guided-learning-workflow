# 0.3.0: an explanation after the third miss, and optional phase numbers — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A wrap-up question ends after three tries with an explanation the owner says back (rating `explained`), and `/start-phase`, `/approve-phase`, `/finish-phase` work without a phase number.

**Architecture:** One new resolver in `scripts/gl/commands.py` turns a missing number into a phase for every command; the rehearsal hook uses it before running the command. The rating `explained` is a fourth value in `texts`/`log`; `state._wrap_items` accepts it when `phase-N.md` holds the restatement, read by a new `markdown.PhaseFile.explained`. The skill `summarize-phase` describes the three tries.

**Tech Stack:** Python 3.9+ standard library, `unittest`; Claude Code skills (Markdown).

**Spec:** `docs/superpowers/specs/2026-11-30-explained-rating-design.md`

## Global Constraints

- No new dependencies. Tests: `python -m unittest discover -s tests` from the repo root.
- Rating text, exactly: `explained` (`texts.EXPLAINED = "explained"`). Marker line, exactly: `After the explanation:`.
- New open item, exactly: `"Concept %s: your restatement after the explanation is missing." % concept`.
- Argument hints, exactly: `/start-phase` `[N] [skip: reason]`, `/approve-phase` `[N] [change: reason]`, `/finish-phase` `[N]`. They must be word for word alike in `texts.COMMANDS`, the skill frontmatter, the README table and the table "Descriptions" of `docs/design.md` (tests compare them).
- A typed number always wins. `Next:` lines keep their number.
- `can't yet` stays accepted by `log rating` and still blocks `/finish-phase`.
- Version `0.3.0`.

## Review Focus

- `/start-phase skip: x` with no number when the latest phase is in planning: must skip the latest and start the one after it, not resume planning. (Task 1 test `test_skip_without_a_number_skips_the_latest`.)
- `/approve-phase hello` (text that is neither a number nor `change:`): still refused as not a phase number, not run on the latest phase. (Task 1 test `test_other_text_without_a_number_is_refused`.)
- `/finish-phase` with no phase at all: `NO_PHASE_YET`, not a crash. (Task 1 test `test_no_phase_yet`.)
- An `explained` concept whose answer has `After the explanation:` followed only by a placeholder such as `<your words>` or nothing: counts as missing. (Task 2 test `test_explained_needs_text_after_the_marker`.)
- A rehearsal `/start-phase` without a number that is refused: the checklist tick must use the phase the command meant (latest + 1), not the latest. (Task 1 test `test_rehearsal_ticks_start_early_without_a_number`.)

---

### Task 1: Phase numbers are optional for every command

**Files:**
- Modify: `scripts/gl/commands.py` (`_LATEST`, `_run`, new `resolve`)
- Modify: `scripts/gl/rehearsal.py:482-491` (`run`)
- Modify: `scripts/gl/texts.py:75-87` (`COMMANDS` hints)
- Modify: `skills/start-phase/SKILL.md`, `skills/approve-phase/SKILL.md`, `skills/finish-phase/SKILL.md` (frontmatter `argument-hint`)
- Modify: `README.md:18-22` (table), `docs/design.md:89-93` (table "Descriptions")
- Test: `tests/test_commands.py`, `tests/test_rehearsal.py`

**Interfaces:**
- Produces: `commands.resolve(project, name: str, argument: str) -> tuple[int | None, str]` — `name` with `-phase`. Returns the phase number and the rest. `None` only when the argument holds text that is neither a number nor the command's keyword, or when no phase exists for a command other than `start-phase`.

Resolution when the argument has no number:
- The rest must be empty, or start with the command's keyword (`skip` for `start-phase`, `change` for `approve-phase`); otherwise return `(None, rest)` (today's `bad_number`).
- `build-phase`, `summarize-phase`, `approve-phase`, `finish-phase`: `latest(project)`.
- `start-phase`: `latest` is `None` → 1; the rest starts with `skip` → `latest + 1`; `store.read(project.state_path(latest)).get("status") == "planning"` → `latest`; otherwise `latest + 1`.

- [ ] **Step 1: Write the failing tests** in `tests/test_commands.py` (new class `OptionalNumberTests(Base)`):

```python
def test_start_without_a_number(self):
    self.make()
    self.accepted("start", "")                      # no phase yet: phase 1
    self.assertEqual(self.data(1)["status"], "planning")
    self.assertIn(texts.next_line("approve-phase", 1), self.accepted("start", ""))   # resumes planning of 1

def test_start_without_a_number_after_a_done_phase(self):
    self.make({1: {"state": {"status": "done"}, "plan": full_plan(1), "md": FULL_MD}})
    self.accepted("start", "")
    self.assertEqual(self.data(2)["status"], "planning")

def test_start_without_a_number_while_the_latest_is_open(self):
    self.make({1: {"state": {"status": "build", "branch": "stage-2"}}})
    self.assertIn(texts.previous_open(2), self.refused("start", ""))

def test_skip_without_a_number_skips_the_latest(self):
    self.make({1: {"state": {"status": "planning"}}})
    self.accepted("start", "skip: trying it out")
    self.assertEqual((self.data(1)["status"], self.data(2)["status"]), ("skipped", "planning"))

def test_other_text_without_a_number_is_refused(self):
    self.make({1: {"state": {"status": "planning"}}})
    for name in ("start", "approve", "finish"):
        self.assertIn(texts.bad_number("hello", name + "-phase"), self.refused(name, "hello"))

def test_no_phase_yet(self):
    self.make()
    for name in ("approve", "finish"):
        self.assertIn(texts.NO_PHASE_YET, self.refused(name, ""))
```

In `ApproveTests`:

```python
def test_no_number_is_the_latest_phase(self):
    self.planning()
    self.accepted("approve", "")
    self.assertEqual(self.data()["status"], "build")
```

In `FinishTests`:

```python
def test_no_number_is_the_latest_phase(self):
    self.ready()
    self.accepted("finish", "")
    self.assertEqual(self.data()["status"], "done")
```

and, next to the existing test of `"2 change: nothing"` (line ~795), `"change: nothing"` gives the same outcome as `"2 change: nothing"` on the same fixture.

Change the existing `self.refused("approve", "")` in `test_done_skipped_and_not_started` (line ~802): with a phase that is done or skipped, `""` now resolves to that phase and is still refused; keep the assertion, it must still hold.

In `tests/test_rehearsal.py`, add `test_rehearsal_ticks_start_early_without_a_number`: the rehearsal set up as for the `start-early` check, then `rehearsal.run(project, "start-phase", "")` ticks `start-early`, as `"3"` does today. Follow the existing test of `start-early` in that file.

- [ ] **Step 2: Run them to see them fail**

Run: `python -m unittest tests.test_commands.OptionalNumberTests tests.test_rehearsal -v`
Expected: FAIL (`""` is refused with "Which phase?").

- [ ] **Step 3: Implement `resolve` and use it**

`_run` calls `resolve` in place of `split_argument` plus the `_LATEST` block; `None` with an empty argument and no phase → `NO_PHASE_YET` as today, else `bad_number`. Remove `_LATEST`. In `rehearsal.run`, before `commands.run`, turn a resolved argument into an explicit one (`"%d %s" % (n, rest)`, stripped) so that the command and `_command_checks` see the same number; leave the argument as it is when `resolve` gives `None`.

- [ ] **Step 4: Change the hints** in `texts.COMMANDS`, the three skills, the README table and `docs/design.md` to the exact values of Global Constraints.

- [ ] **Step 5: Run all tests**

Run: `python -m unittest discover -s tests`
Expected: OK (including `test_skills.test_descriptions_and_hints_match` and `test_readme.test_table_of_commands`).

- [ ] **Step 6: Commit** — `feat: start, approve and finish take the latest phase without a number`

---

### Task 2: The rating `explained` and its check

**Files:**
- Modify: `scripts/gl/texts.py:269-280` (`EXPLAINED`, `rating_missing`, new `explanation_missing`)
- Modify: `scripts/gl/log.py:8` (`RATINGS`)
- Modify: `scripts/gl/markdown.py` (`PhaseFile.explained`)
- Modify: `scripts/gl/state.py:407-432` (`_wrap_items`, `carry_over`)
- Test: `tests/test_markdown.py`, `tests/test_log.py`, `tests/test_state.py`, `tests/test_commands.py` (FinishTests, StartTests), `tests/test_scorecard.py`

**Interfaces:**
- Produces: `texts.EXPLAINED = "explained"`; `texts.explanation_missing(concept: str) -> str`; `markdown.PhaseFile.explained(question: str) -> str` — the owner's text after a line `After the explanation:` in `### <question>` of *Answers* (rest of that line and all lines below it), `""` if there is no such line or only placeholders. The marker is matched case-insensitively and may carry `*`/`_` emphasis, like `_PROCESS`.
- `texts.rating_missing` becomes `"Concept %s: no rating of \"on my own\", \"with help\" or \"explained\"." % concept`.

- [ ] **Step 1: Write the failing tests**

`tests/test_markdown.py`:
```python
def test_explained_text_after_the_marker(self):
    md = markdown.PhaseFile("## Answers\n\n### q1\nno idea\nAfter a hint: still no\nAfter the explanation: the worker goes to the shortest queue\n")
    self.assertEqual(md.explained("q1"), "the worker goes to the shortest queue")
    self.assertEqual(markdown.PhaseFile("## Answers\n\n### q1\nAfter the explanation:\nnext line\n").explained("q1"), "next line")

def test_explained_needs_text_after_the_marker(self):
    for body in ("After the explanation:\n", "After the explanation: <your words>\n", "no marker\n"):
        self.assertEqual(markdown.PhaseFile("## Answers\n\n### q1\n" + body).explained("q1"), "")
```

`tests/test_log.py`: `rating=explained` is stored as `{"kind": "rating", "concept": "ai", "rating": "explained"}`; `can't yet` still accepted (existing test stays).

`tests/test_commands.py` FinishTests (use `self.alone`, `self.md`, `self.LOG`):
```python
EXPLAINED = [{"kind": "measure", "target": "jobs", "value": 50}, {"kind": "rating", "concept": "ai", "rating": "explained"}]

def test_explained_with_a_restatement_finishes(self):
    self.ready({"log": self.EXPLAINED}, md=self.md("It takes the shortest queue within the limit.",
               "I don't know.\nAfter the explanation: it takes the shortest queue within the limit."))
    self.accepted("finish", "2")

def test_explained_without_a_restatement(self):
    self.alone(texts.explanation_missing("Worker states"), {"log": self.EXPLAINED})
```
`test_last_rating_is_cant_yet` stays as it is.

StartTests: next to `test_done_previous_carries_weak_concepts_and_differently`, the same with `"rating": "explained"` gives the same `carried` list.

`tests/test_scorecard.py`: a done phase with the rating `explained` renders `texts.score_explain({"Worker states": "explained"})` in its explain row.

- [ ] **Step 2: Run them to see them fail**

Run: `python -m unittest tests.test_markdown tests.test_log tests.test_commands tests.test_scorecard`
Expected: FAIL (`explained` unknown, `explained()` missing).

- [ ] **Step 3: Implement** the interfaces above. In `_wrap_items`, a concept counts as rated with `on my own`, `with help` or `explained`; for `explained`, add `explanation_missing(name)` unless `md.explained(q)` is non-empty for at least one question of that concept. In `carry_over`, `explained` is weak like `with help`.

- [ ] **Step 4: Run all tests**

Run: `python -m unittest discover -s tests`
Expected: OK. Fix any test that asserts the old text of `rating_missing` by using `texts.rating_missing(...)`.

- [ ] **Step 5: Commit** — `feat: a concept explained after the third miss counts as rated when the owner said it back`

---

### Task 3: The wrap-up in the skill and the docs

**Files:**
- Modify: `skills/summarize-phase/SKILL.md:62-71` (wrap-up steps 2-3)
- Modify: `README.md:46` (step 6), `docs/design.md:54` (ratings) and `:144` (finish check)
- Test: `tests/test_skills.py` (`RuleTests`)

- [ ] **Step 1: Write the failing test** in `RuleTests`:

```python
def test_three_tries_then_an_explanation(self):
    self.says("summarize-phase", "`I don't know`", "second hint", "After the third miss",
              "`After the explanation:`", "`explained`", "may be a copy")
    self.assertNotIn("can't yet", read("summarize-phase"))
```

- [ ] **Step 2: Run it to see it fail**

Run: `python -m unittest tests.test_skills -v`
Expected: FAIL on `test_three_tries_then_an_explanation`.

- [ ] **Step 3: Rewrite wrap-up steps 2 and 3** of `summarize-phase` along "The flow, per question" of the spec: an answer like `I don't know` counts as a try; points missing → name them without the answer, ask again, save after `After a hint:`; a second hint the same way; after the third miss, explain the missing points, how this project does it and what it resembles in the owner's background, then ask the owner to say it back (it may be a copy); save it unchanged after a line `After the explanation:`; never type it for the owner. Ratings: `on my own` (all without a hint), `with help` (all after hints), `explained` (at least one question needed the explanation); record with `log rating`. Remove "A concept at `can't yet` is gone over and asked again." Keep `After a hint:` and the other phrases `RuleTests` checks.

- [ ] **Step 4: Update the docs.** README step 6: after two hints the AI explains and you say it back; such a concept shows as `explained` and is carried to the next phase. `docs/design.md`: the three ratings plus `explained`, and the finish check "a rating of at least *with help*, or *explained* with the owner's restatement".

- [ ] **Step 5: Run all tests and validate**

Run: `python -m unittest discover -s tests` then `claude plugin validate .`
Expected: OK; validation passes.

- [ ] **Step 6: Commit** — `feat: the wrap-up explains after the third miss`

---

### Task 4: Rehearsal checklist

**Files:**
- Modify: `rehearsal/checklist.md`
- Modify: `scripts/gl/rehearsal.py` only if it lists check ids
- Test: `tests/test_rehearsal.py`

- [ ] **Step 1: Use the forms without a number** in existing rows (my call: no new script-ticked ids): `finish-early` types `/finish-phase`; `start-new-chat` types `/start-phase`; `start-skip` types `/start-phase skip: trying it out`. The `Expect` texts stay.
- [ ] **Step 2: Add an owner row** `wrap-up-explained` after `finish`, covers "an explanation after the third miss": in the wrap-up of `finish`, answer the first question with "I don't know" three times. Expect: two hints without the answer, then an explanation; you say it back; `phase-2.md` holds your words after `After the explanation:`, and the scorecard shows that concept as `explained`. Ticked by: owner. Change the `finish` row's Type to say that one question is answered this way.
- [ ] **Step 3: Run all tests**

Run: `python -m unittest discover -s tests`
Expected: OK (tests that read the checklist accept the new row; add the id where `test_rehearsal` or `rehearsal.py` keep a list).

- [ ] **Step 4: Commit** — `feat: the rehearsal uses commands without a number and checks the explanation`

---

### Task 5: Release 0.3.0

**Files:**
- Modify: `.claude-plugin/plugin.json` (`version`), `CHANGELOG.md`, `tests/test_readme.py` (`test_version_0_2_0` → `test_version_0_3_0` with `0.3.0` and `## 0.3.0 (<date of release>)`)
- Modify: `tests/repeat/cases.py` (cases)

- [ ] **Step 1: Repeat cases.** Add `Case("finish without a number", _wrapped_up, ["/finish-phase"], _finished, only=(STATE, NOTES))` and `Case("start without a number", _phase_1_open, ["/start-phase"], _blocked(texts.previous_open(2)), only=())`, next to their numbered rows.
- [ ] **Step 2: Version and changelog.** `0.3.0`; CHANGELOG entry above 0.2.0 with two items: the explanation after the third miss (rating `explained`, checked restatement, carried over), and `[N]` optional for every command.
- [ ] **Step 3: Run all tests and validate**

Run: `python -m unittest discover -s tests` then `claude plugin validate .`
Expected: OK; validation passes.

- [ ] **Step 4: Commit** — `docs: release 0.3.0`
- [ ] **Step 5: Ask the owner** whether to run the repeat runs (`python tests/repeat/run.py --model <model> --times <n>`, as 0.2.0: 3 times with Sonnet) and the rehearsal before merging. Do not run them unasked: they use the owner's Claude account.
