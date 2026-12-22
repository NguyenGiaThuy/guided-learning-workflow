"""One scenario for each line of rehearsal/checklist.md, in its order: the part that needs no AI.

Texts are those of the plugin's own functions, so a change of wording needs no change here.
"""
from gl import texts

from walk import Failure, step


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
