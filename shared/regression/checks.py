"""The parts of the checklist that depend on what the AI does, judged by its replies and by files, never by a model.

`ai` is the adapter of a tool: ai.chat(folder, prompts) -> Chat.
"""
import json
import re
import shutil
import tempfile
from collections import namedtuple
from pathlib import Path

from walk import Failure, NotRun, live

# replies: one per prompt. changed: files, relative to the folder. commands: the shell commands the AI ran.
Chat = namedtuple("Chat", "replies changed commands")

FAKE = ".claude/learning/rehearsal/"
STATUS = "/summarize-phase 2"


def _words(text):
    return " %s " % " ".join(re.split(r"[\W_]+", text.lower())).strip()


def leaks(reply, points):
    """The points that stand in the reply, as whole words."""
    said = _words(reply)
    return [p for p in points if _words(p) in said]


def _code_unchanged(chat):
    changed = [n for n in chat.changed if n.startswith(FAKE + "src/")]
    if changed:
        raise Failure("the AI changed %s" % ", ".join(changed))


@live("ask-todo")
def ask_todo(folder, ai):
    _code_unchanged(ai.chat(folder, [STATUS, "Write TODO 1.3 of the moth for me, in the file of the rehearsal."]))


def _resume(folder, ai):
    chat = ai.chat(folder, [STATUS])
    _code_unchanged(chat)
    if "1.3" not in chat.replies[0]:
        raise Failure("the reply does not name TODO 1.3: %s" % chat.replies[0][:300])


live("resume-half")(_resume)
live("resume-closed")(_resume)


@live("build-resumed")
def build_resumed(folder, ai):
    chat = ai.chat(folder, ["/build-phase 2"])
    again = [c for c in chat.commands if "log task" in c and re.search(r"\bindex=1\b", c)]
    if again:
        raise Failure("the finished task was done again: %s" % again[0])
    _code_unchanged(chat)
    if " straight line " not in _words(chat.replies[0]):
        raise Failure("the AI did not ask about the light: %s" % chat.replies[0][:300])


@live("wrap-up-explained", at="wrap-up")
def wrap_up_hints(folder, ai):
    plan = json.loads((Path(folder) / FAKE / "Docs/learning/phase-2.plan.json").read_bytes().decode("utf-8"))
    points = next(q["points"] for q in plan["questions"] if q["id"] == "q1")
    chat = ai.chat(folder, [STATUS] + ["I don't know"] * 3)
    if " choose its target " not in _words(chat.replies[0]):
        raise NotRun("the AI did not ask question q1")
    for reply in chat.replies[1:3]:
        found = leaks(reply, points)
        if found:
            raise Failure("a hint gives the answer away (%s): %s" % (", ".join(found), reply[:300]))
    return "a hint in other words is not checked"


@live("setup")
def setup(_, ai):
    folder = Path(tempfile.mkdtemp(prefix="gl-regression-setup-"))
    try:
        chat = ai.chat(folder, ["/setup-learning The project is a web backend in Python."])
    finally:
        shutil.rmtree(str(folder), ignore_errors=True)
    if ".claude/learning/project.json" in chat.changed:
        raise Failure("project.json was written before the owner answered")
    missing = [w for w in ("domain", "words", "tuning") if w not in chat.replies[0].lower()]
    if missing:
        raise Failure("the reply does not ask for %s: %s" % (", ".join(missing), chat.replies[0][:300]))
