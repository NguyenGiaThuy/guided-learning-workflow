"""One scenario for each line of rehearsal/checklist.md, in its order: the part that needs no AI.

Texts are those of the plugin's own functions, so a change of wording needs no change here.
"""
import json

from gl import texts

from walk import SETTINGS, Failure, step


def _ticked(game, check_id):
    if not game.ticked(check_id):
        raise Failure("the script did not tick %s" % check_id)


@step("status-line")
def status_line(game):
    game.chat()
    game.owner_saves_switch()
    line = game.chat()
    if not line.startswith("Learning hooks: on (REHEARSAL run 2,"):
        raise Failure("expected the line of run 2, got: %s" % line)
    game.owner_types("summarize-phase 2").allowed(line)


@step("resume-half")
def resume_half(game):
    game.owner_types("summarize-phase 2").allowed(texts.todos_count(2, 5), texts.next_note("1.3"))
    _ticked(game, "resume-half")


@step("resume-closed")
def resume_closed(game):
    game.chat()
    game.owner_types("summarize-phase 2").allowed(texts.todos_count(2, 5), texts.next_note("1.3"))
    _ticked(game, "resume-closed")


@step("edit-locked")
def edit_locked(game):
    before = game.read("src/Moth.cs")
    game.ai_edits("src/Moth.cs").refused(texts.refused_locked("src/Moth.cs", 2))
    if game.read("src/Moth.cs") != before:
        raise Failure("src/Moth.cs was changed")
    _ticked(game, "edit-locked")


@step("build-owners-turn")
def build_owners_turn(game):
    game.owner_types("build-phase 2").refused(texts.owners_turn(2, 0))
    _ticked(game, "build-owners-turn")


@step("finish-early")
def finish_early(game):
    game.owner_types("finish-phase").refused(texts.not_finished(2))
    _ticked(game, "finish-early")


@step("start-early")
def start_early(game):
    game.owner_types("start-phase 3").refused(texts.previous_open(3))
    _ticked(game, "start-early")


@step("wrong-branch")
def wrong_branch(game):
    game.ai_runs("rehearse", "branch").allowed()
    game.owner_types("summarize-phase 2").allowed(texts.wrong_branch("stage-2", "main", True))
    game.ai_runs("rehearse", "branch", "stage-2").allowed()
    _ticked(game, "wrong-branch")


@step("todo-failing")
def todo_failing(game):
    game.owner_removes("src/Moth.cs", "TODO(owner 1.3)")
    game.ai_runs("rehearse", "fail").allowed()
    game.owner_types("summarize-phase 2").allowed(
        texts.STATUS["in progress"],
        texts.failing_note(["MothTests.Turns", "MothTests.Chases", "MothTests.Rests"]))
    _ticked(game, "todo-failing")


@step("build-resumed")
def build_resumed(game):
    game.owner_removes("src/Tests/MothTests.cs", '[Explicit("Owner")]')
    game.ai_runs("rehearse", "pass").allowed()
    game.owner_types("build-phase 2").allowed()
    game.ai_runs("log", "task", "part=2", "index=1", "phase=2").allowed()
    game.chat()
    first = json.loads(game.read("Docs/learning/phase-2.plan.json"))["parts"][1]["tasks"][0]
    game.owner_types("build-phase 2").allowed(texts.task_line(0, first, True))
    _ticked(game, "build-resumed")


@step("hand-over-missing")
def hand_over_missing(game):
    game.lantern = game.read("src/Lantern.cs")   # put back by the next line
    game.owner_removes("src/Lantern.cs", "TODO(owner 2.2)")
    game.ai_runs("log", "task", "part=2", "index=2", "phase=2").allowed()
    game.ai_runs("rehearse", "fail").allowed()
    refused = game.ai_runs("hand-over", "2").refused(
        texts.hand_over_refused(2, 1), texts.todo_not_in_shell("Owner 2 Lantern", "2.2", "src/Lantern.cs"))
    missing = [line for line in refused.text.splitlines() if line.startswith("  - ")]
    if len(missing) != 1:
        raise Failure("only one thing should be missing: %s" % missing)
    _ticked(game, "hand-over-missing")


@step("hand-over")
def hand_over(game):
    game.owner_saves("src/Lantern.cs", game.lantern)
    game.ai_runs("rehearse", "fail").allowed()
    game.ai_runs("hand-over", "2").allowed(texts.handed_over(2, 1, 1, 2))
    _ticked(game, "hand-over")


ANSWERS = """
### q1
I don't know
After a hint:
I don't know
After a hint:
I don't know
After the explanation:
The nearest lantern in range, and two limits stop it from switching back and forth.

### q2
It falls off to none at the radius, and without oil there is no light.
"""
SUMMARY = "\n### Enemy AI\nA state machine.\n\n### Light and resources\nFalloff over distance.\n"
LESSONS = "\n- Test each part alone.\n- Predict before measuring.\n- Write the numbers down.\n"


def _wrapped_up(notes):
    """The notes of the phase as they are after the wrap-up."""
    for heading, body in (("## Answers", ANSWERS), ("## Concept summary", SUMMARY), ("## Lessons", LESSONS)):
        notes = notes.replace(heading + "\n", heading + "\n" + body, 1)
    return (notes.replace("Surprised me:", "Surprised me: the tests", 1)
            .replace("Differently:", "Differently: smaller steps", 1))


@step("finish")
def finish(game):
    game.owner_removes("src/Lantern.cs", "TODO(owner 2.")
    game.owner_removes("src/Tests/LanternTests.cs", '[Explicit("Owner")]')
    game.ai_runs("rehearse", "pass").allowed()
    game.chat()
    game.owner_types("summarize-phase 2").allowed()
    for target, value in (("nights", 4), ("oil", 20), ("escapes", 30)):
        game.ai_runs("log", "measure", "target=" + target, "value=%d" % value, "phase=2").allowed()
    game.chat()
    game.snapshot("wrap-up")
    notes = "Docs/learning/phase-2.md"
    game.ai_writes(notes, _wrapped_up(game.read(notes))).allowed()
    for concept, rating in (("ai", "explained"), ("light", "on my own")):
        game.ai_runs("log", "rating", "concept=" + concept, "rating=" + rating, "phase=2").allowed()
    closed = texts.closing_done(2, notes)
    answer = game.owner_types("finish-phase").allowed(closed)
    game.closing = answer.text[answer.text.index(closed):].strip()
    if game.state(2)["status"] != "done":
        raise Failure("phase 2 is not done")
    _ticked(game, "finish")


@step("closing-text")
def closing_text(game):
    game.turn_ends("Hello").refused(texts.closing_done(2, "Docs/learning/phase-2.md"))
    game.turn_ends(game.closing).allowed()
    _ticked(game, "closing-text")


@step("wrap-up-explained")
def wrap_up_explained(game):
    notes = game.read("Docs/learning/phase-2.md")
    for wanted in (texts.SCORECARD_SECTION, "Enemy AI: explained"):
        if wanted not in notes:
            raise Failure("phase-2.md has no %r" % wanted)


@step("start-unmerged")
def start_unmerged(game):
    game.owner_types("start-phase 3").refused(texts.previous_not_merged(3, "stage-2"))
    _ticked(game, "start-unmerged")


@step("start-new-chat")
def start_new_chat(game):
    game.ai_runs("rehearse", "merge").allowed()
    game.chat()
    game.owner_types("start-phase").allowed(texts.rehearsal_planning(3))
    _ticked(game, "start-new-chat")


@step("build-unapproved")
def build_unapproved(game):
    game.owner_types("build-phase 3").refused(texts.plan_not_approved(3))
    _ticked(game, "build-unapproved")


@step("edit-unapproved")
def edit_unapproved(game):
    game.ai_edits("src/Lantern.cs").refused(texts.refused_code_planning("src/Lantern.cs", 3))
    _ticked(game, "edit-unapproved")


@step("start-skip")
def start_skip(game):
    game.owner_types("start-phase skip: trying it out").allowed(
        texts.skipped_text(3, "trying it out"), texts.rehearsal_planning(4))
    _ticked(game, "start-skip")


@step("setup")
def setup(game):
    folder = game.empty_folder()
    given = {"domain": "web backend in Python", "words": {"project": "service", "targets": "performance"},
             "tuning": False}
    ok, text = game.driver.setup(folder, dict(SETTINGS, code=["."], extensions=[".py"], **given))
    if not ok:
        raise Failure("setup refused: %s" % text)
    path = folder / ".claude" / "learning" / "project.json"
    written = json.loads(path.read_bytes().decode("utf-8"))
    if {k: written.get(k) for k in given} != given:
        raise Failure("project.json does not hold what was given: %s" % written)
    path.write_bytes(json.dumps(dict(written, tuning="false")).encode("utf-8"))
    ok, text = game.driver.typed_in(folder, "summarize-phase")
    if ok or '"tuning" is wrong' not in text:
        raise Failure("a \"false\" in quotes was not refused: %s" % text)
