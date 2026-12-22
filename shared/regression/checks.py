"""The parts of the checklist that depend on what the AI does."""
from walk import NotRun, live


@live("ask-todo")
def ask_todo(folder, ai):
    raise NotRun("not written yet")
