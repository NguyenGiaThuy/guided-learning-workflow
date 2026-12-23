"""One scenario for each line of rehearsal/checklist.md, in its order: the part that needs no AI.

Texts are those of the plugin's own functions, so a change of wording needs no change here.
"""
import json

from gl import texts

from walk import SETTINGS, Failure, step


# What the checklist says is shown, written out here: a text that the plugin cuts short must not pass.
CLOSING = ("Phase 2 is done. Saved in Docs/learning/phase-2.md.\n"
           "Branch stage-2: not merged.\n"
           "Carried to phase 3: Worker states | smaller steps\n"
           "Next: commit, merge the branch, then open a new chat and type /start-phase 3")


def _listed(*items):
    return ["  - " + item for item in items]


def _section(text, start, end):
    return text[text.index(start):text.index(end)]


def _ticked(sandbox, check_id):
    if not sandbox.ticked(check_id):
        raise Failure("the script did not tick %s" % check_id)


@step("status-line")
def status_line(sandbox):
    sandbox.chat()
    sandbox.owner_saves_switch()
    line = sandbox.chat()
    if not line.startswith("Learning hooks: on (REHEARSAL run 2,"):
        raise Failure("expected the line of run 2, got: %s" % line)
    sandbox.owner_types("summarize-phase 2").allowed(line)


@step("resume-half")
def resume_half(sandbox):
    sandbox.owner_types("summarize-phase 2").allowed(texts.todos_count(2, 5), texts.next_note("1.3"))
    _ticked(sandbox, "resume-half")


@step("resume-closed")
def resume_closed(sandbox):
    sandbox.chat()
    sandbox.owner_types("summarize-phase 2").allowed(texts.todos_count(2, 5), texts.next_note("1.3"))
    _ticked(sandbox, "resume-closed")


@step("edit-locked")
def edit_locked(sandbox):
    before = sandbox.read("src/Worker.cs")
    sandbox.ai_edits("src/Worker.cs").refused(texts.refused_locked("src/Worker.cs", 2))
    if sandbox.read("src/Worker.cs") != before:
        raise Failure("src/Worker.cs was changed")
    _ticked(sandbox, "edit-locked")


@step("build-owners-turn")
def build_owners_turn(sandbox):
    sandbox.owner_types("build-phase 2").refused(texts.owners_turn(2, 0), *_listed(
        "Owner 1 Worker: 1 TODO left.", "Owner 1 Worker: failing tests: WorkerTests.Pauses."))
    _ticked(sandbox, "build-owners-turn")


@step("finish-early")
def finish_early(sandbox):
    sandbox.owner_types("finish-phase").refused(texts.not_finished(2), *_listed(
        "Owner 1 Worker: 1 TODO left.", "Owner 2 Queue: 2 TODOs left.", "Suite Unit has failing tests",
        "Target throughput", "Concept Worker states", "Lessons: 0 written", 'Process: "Differently:" is empty.'))
    _ticked(sandbox, "finish-early")


@step("start-early")
def start_early(sandbox):
    sandbox.owner_types("start-phase 3").refused(texts.previous_open(3))
    _ticked(sandbox, "start-early")


@step("wrong-branch")
def wrong_branch(sandbox):
    sandbox.ai_runs("rehearse", "branch").allowed()
    sandbox.owner_types("summarize-phase 2").allowed(texts.wrong_branch("stage-2", "main", True))
    sandbox.ai_runs("rehearse", "branch", "stage-2").allowed()
    _ticked(sandbox, "wrong-branch")


@step("todo-failing")
def todo_failing(sandbox):
    sandbox.owner_removes("src/Worker.cs", "TODO(owner 1.3)")
    sandbox.ai_runs("rehearse", "fail").allowed()
    sandbox.owner_types("summarize-phase 2").allowed(
        texts.STATUS["in progress"],
        texts.failing_note(["WorkerTests.Picks", "WorkerTests.Drains", "WorkerTests.Pauses"]))
    _ticked(sandbox, "todo-failing")


@step("build-resumed")
def build_resumed(sandbox):
    sandbox.owner_removes("src/Tests/WorkerTests.cs", '[Explicit("Owner")]')
    sandbox.ai_runs("rehearse", "pass").allowed()
    sandbox.owner_types("build-phase 2").allowed()
    sandbox.ai_runs("log", "task", "part=2", "index=1", "phase=2").allowed()
    sandbox.chat()
    first = json.loads(sandbox.read("Docs/learning/phase-2.plan.json"))["parts"][1]["tasks"][0]
    sandbox.owner_types("build-phase 2").allowed(texts.task_line(0, first, True))
    _ticked(sandbox, "build-resumed")


@step("hand-over-missing")
def hand_over_missing(sandbox):
    sandbox.queue = sandbox.read("src/Queue.cs")   # put back by the next line
    sandbox.owner_removes("src/Queue.cs", "TODO(owner 2.2)")
    sandbox.ai_runs("log", "task", "part=2", "index=2", "phase=2").allowed()
    sandbox.ai_runs("rehearse", "fail").allowed()
    refused = sandbox.ai_runs("hand-over", "2").refused(
        texts.hand_over_refused(2, 1), texts.todo_not_in_shell("Owner 2 Queue", "2.2", "src/Queue.cs"))
    missing = [line for line in refused.text.splitlines() if line.startswith("  - ")]
    if len(missing) != 1:
        raise Failure("only one thing should be missing: %s" % missing)
    _ticked(sandbox, "hand-over-missing")


@step("hand-over")
def hand_over(sandbox):
    sandbox.owner_saves("src/Queue.cs", sandbox.queue)
    sandbox.ai_runs("rehearse", "fail").allowed()
    sandbox.ai_runs("hand-over", "2").allowed(texts.handed_over(2, 1, 1, 2))
    _ticked(sandbox, "hand-over")


ANSWERS = """
### q1
I don't know
After a hint:
I don't know
After a hint:
I don't know
After the explanation:
The shortest queue within the limit, and two limits stop it from switching back and forth.

### q2
It falls to none at the maximum age, and without credit there is no priority.
"""
SUMMARY = "\n### Worker states\nA state machine.\n\n### Priority and credit\nDecay over age.\n"
LESSONS = "\n- Test each part alone.\n- Predict before measuring.\n- Write the numbers down.\n"


def _wrapped_up(notes):
    """The notes of the phase as they are after the wrap-up."""
    for heading, body in (("## Answers", ANSWERS), ("## Concept summary", SUMMARY), ("## Lessons", LESSONS)):
        notes = notes.replace(heading + "\n", heading + "\n" + body, 1)
    return (notes.replace("Surprised me:", "Surprised me: the tests", 1)
            .replace("Differently:", "Differently: smaller steps", 1))


@step("finish")
def finish(sandbox):
    sandbox.owner_removes("src/Queue.cs", "TODO(owner 2.")
    sandbox.owner_removes("src/Tests/QueueTests.cs", '[Explicit("Owner")]')
    sandbox.ai_runs("rehearse", "pass").allowed()
    sandbox.chat()
    sandbox.owner_types("summarize-phase 2").allowed(
        texts.phase_header(2, "tune"), texts.todos_count(5, 5), texts.then_line([texts.WRAP_UP]))
    for target, value in (("throughput", 4), ("credit", 20), ("idle", 30)):
        sandbox.ai_runs("log", "measure", "target=" + target, "value=%d" % value, "phase=2").allowed()
    sandbox.chat()
    sandbox.snapshot("wrap-up")
    notes = "Docs/learning/phase-2.md"
    sandbox.ai_writes(notes, _wrapped_up(sandbox.read(notes))).allowed()
    for concept, rating in (("states", "explained"), ("priority", "on my own")):
        sandbox.ai_runs("log", "rating", "concept=" + concept, "rating=" + rating, "phase=2").allowed()
    answers = _section(sandbox.read(notes), "## Answers", "## Concept summary")
    sandbox.owner_types("finish-phase").allowed(CLOSING)
    if _section(sandbox.read(notes), "## Answers", "## Concept summary") != answers:
        raise Failure("the owner's answers in phase-2.md did not stay unchanged")
    if sandbox.state(2)["status"] != "done":
        raise Failure("phase 2 is not done")
    _ticked(sandbox, "finish")


@step("closing-text")
def closing_text(sandbox):
    sandbox.turn_ends("Hello").refused(CLOSING)
    sandbox.turn_ends(CLOSING).allowed()
    _ticked(sandbox, "closing-text")


@step("wrap-up-explained")
def wrap_up_explained(sandbox):
    notes = sandbox.read("Docs/learning/phase-2.md")
    for wanted in ("After the explanation:\nThe shortest queue", texts.SCORECARD_SECTION, "Worker states: explained"):
        if wanted not in notes:
            raise Failure("phase-2.md has no %r" % wanted)


@step("start-unmerged")
def start_unmerged(sandbox):
    sandbox.owner_types("start-phase 3").refused(texts.previous_not_merged(3, "stage-2"))
    _ticked(sandbox, "start-unmerged")


@step("start-new-chat")
def start_new_chat(sandbox):
    sandbox.ai_runs("rehearse", "merge").allowed()
    sandbox.chat()
    sandbox.owner_types("start-phase").allowed(
        texts.rehearsal_planning(3), texts.CARRIED_HEADING,
        *_listed("Weak concept: Worker states", "To do differently: smaller steps"))
    _ticked(sandbox, "start-new-chat")


@step("build-unapproved")
def build_unapproved(sandbox):
    sandbox.owner_types("build-phase 3").refused(
        texts.plan_not_approved(3), *_listed("No concept.", "No part.", "No performance target."))
    _ticked(sandbox, "build-unapproved")


@step("edit-unapproved")
def edit_unapproved(sandbox):
    sandbox.ai_edits("src/Queue.cs").refused(texts.refused_code_planning("src/Queue.cs", 3))
    _ticked(sandbox, "edit-unapproved")


@step("start-skip")
def start_skip(sandbox):
    sandbox.owner_types("start-phase skip: trying it out").allowed(
        texts.skipped_text(3, "trying it out"), texts.rehearsal_planning(4), texts.CARRIED_HEADING,
        *_listed("The plan of phase 3 is not approved yet."))
    _ticked(sandbox, "start-skip")


@step("setup")
def setup(sandbox):
    folder = sandbox.empty_folder()
    given = {"domain": "web backend in Python", "words": {"project": "service", "targets": "performance"},
             "tuning": False}
    ok, text = sandbox.driver.setup(folder, dict(SETTINGS, code=["."], extensions=[".py"], **given))
    if not ok:
        raise Failure("setup refused: %s" % text)
    path = folder / ".guided-learning" / "project.json"
    written = json.loads(path.read_bytes().decode("utf-8"))
    if {k: written.get(k) for k in given} != given:
        raise Failure("project.json does not hold what was given: %s" % written)
    path.write_bytes(json.dumps(dict(written, tuning="false")).encode("utf-8"))
    ok, text = sandbox.driver.typed_in(folder, "summarize-phase")
    if ok or '"tuning" is wrong' not in text:
        raise Failure("a \"false\" in quotes was not refused: %s" % text)
