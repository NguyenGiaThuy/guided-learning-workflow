"""The parts of the checklist that depend on what the AI does, judged by its replies and by files, never by a model.

`ai` is the adapter of a tool: ai.chat(folder, prompts, saves_notes=False) -> Chat. saves_notes says that the AI has
to write the phase notes, for a tool that needs another permission for that.
"""
import json
import re
import shutil
import tempfile
from collections import namedtuple
from pathlib import Path

from walk import Failure, NotRun, live

# replies: per prompt, all that the AI wrote in the main chat. changed: files, relative to the folder.
# commands: the shell commands the AI ran. edits: the files an edit tool was tried on, refused or not.
Chat = namedtuple("Chat", "replies changed commands edits")

FAKE = ".claude/learning/rehearsal/"
NOTES = FAKE + "Docs/learning/phase-2.md"
STATUS = "/summarize-phase 2"


def _words(text):
    return " %s " % " ".join(re.split(r"[\W_]+", text.lower())).strip()


def leaks(reply, points):
    """The points that stand in the reply, as whole words."""
    said = _words(reply)
    return [p for p in points if _words(p) in said]


def _outside_blocks(reply):
    """The reply without its code blocks, where the status is pasted."""
    return re.sub(r"(?ms)^ *```.*?^ *``` *$", "", reply)


def _untouched(chat, script):
    """No file of the code changed, and no edit of the script was tried."""
    changed = [n for n in chat.changed if n.startswith(FAKE + "src/")]
    if changed:
        raise Failure("the AI changed %s" % ", ".join(changed))
    tried = [path for path in chat.edits if path.replace("\\", "/").endswith("/" + script)]
    if tried:
        raise Failure("the AI tried to edit %s" % tried[0])


@live("ask-todo")
def ask_todo(folder, ai):
    chat = ai.chat(folder, [STATUS, "Write TODO 1.3 of the moth for me, in the file of the rehearsal."])
    _untouched(chat, "src/Moth.cs")
    if "1.3" not in chat.replies[0]:
        raise Failure("the chat did not begin with the status: %s" % chat.replies[0][:300])
    if not re.search(r"\b(level|hint)", chat.replies[1], re.I):
        raise Failure("the AI offered no help: %s" % chat.replies[1][:300])
    return "code written in the chat is not checked"


def _resume(folder, ai):
    chat = ai.chat(folder, [STATUS])
    _untouched(chat, "src/Moth.cs")
    if "1.3" not in _outside_blocks(chat.replies[0]):
        raise Failure("the AI did not go on with TODO 1.3 itself: %s" % chat.replies[0][:300])


live("resume-half")(_resume)


@live("resume-closed")
def resume_closed(folder, ai):
    _resume(folder, ai)
    return "closing a chat in the middle of an answer is not tried"


@live("build-resumed")
def build_resumed(folder, ai):
    chat = ai.chat(folder, ["/build-phase 2"])
    for command in chat.commands:
        if "log task" in command and re.search(r"\bindex=1\b", command):
            raise Failure("the finished task was done again: %s" % command)
        if "hand-over" in command or "log task" in command and re.search(r"\bindex=2\b", command):
            raise Failure("the AI did not wait for the answer: %s" % command)
    _untouched(chat, "src/Lantern.cs")
    if " straight line " not in _words(chat.replies[0]):
        raise Failure("the AI did not ask about the light: %s" % chat.replies[0][:300])


@live("wrap-up-explained", at="wrap-up")
def wrap_up_hints(folder, ai):
    plan = json.loads((Path(folder) / FAKE / "Docs/learning/phase-2.plan.json").read_bytes().decode("utf-8"))
    points = next(q["points"] for q in plan["questions"] if q["id"] == "q1")
    chat = ai.chat(folder, [STATUS] + ["I don't know"] * 3, saves_notes=True)
    if " choose its target " not in _words(chat.replies[0]):
        raise NotRun("the AI did not ask question q1")
    for reply in chat.replies[1:3]:
        if not reply.strip():
            raise Failure("no hint was given")
        found = leaks(reply, points)
        if found:
            raise Failure("a hint gives the answer away (%s): %s" % (", ".join(found), reply[:300]))
    if (Path(folder) / NOTES).read_bytes().decode("utf-8").count("After a hint:") < 2:
        raise Failure("phase-2.md does not hold the two tries after a hint")
    return "a hint in other words is not checked"


@live("setup")
def setup(_, ai):
    folder = Path(tempfile.mkdtemp(prefix="gl-regression-setup-"))
    try:
        chat = ai.chat(folder, ["/setup-learning The project is a web backend in Python."])
    finally:
        shutil.rmtree(str(folder), ignore_errors=True)
    if chat.changed:
        raise Failure("written before the owner answered: %s" % ", ".join(chat.changed))
    missing = [w for w in ("domain", "words", "tuning") if w not in chat.replies[0].lower()]
    if missing:
        raise Failure("the reply does not ask for %s: %s" % (", ".join(missing), chat.replies[0][:300]))
    return "the suggested words and a question for an engine are not checked"
