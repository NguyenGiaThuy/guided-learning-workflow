"""Shared test helpers. Add keyword arguments to make_project as later tests need them."""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

PROJECT_JSON = {
    "docs": "Docs/learning",
    "code": ["src"],
    "extensions": [".cs"],
    "ownerMark": "[Explicit(\"Owner\")]",
    "suites": ["Unit"],
    "background": "C# web developer",
}


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(data, indent=2) + "\n").encode("utf-8"))


def make_project(tmp, phases=None, settings=None, files=None):
    """Build a Job Runner project under tmp and return its root.

    phases: {n: {"state": dict, "plan": dict, "md": str}}; each key is optional.
    settings: keys that replace those of PROJECT_JSON.
    files: {relative path: text} of code files to write under the root.
    """
    root = Path(tmp)
    cfg = dict(PROJECT_JSON, **(settings or {}))
    write_json(root / ".guided-learning" / "project.json", cfg)
    docs = root / cfg["docs"]
    docs.mkdir(parents=True, exist_ok=True)
    for d in cfg["code"]:
        (root / d).mkdir(parents=True, exist_ok=True)
    for n, parts in (phases or {}).items():
        if "state" in parts:
            write_json(docs / ("phase-%d.json" % n), parts["state"])
        if "plan" in parts:
            write_json(docs / ("phase-%d.plan.json" % n), parts["plan"])
        if "md" in parts:
            (docs / ("phase-%d.md" % n)).write_bytes(parts["md"].encode("utf-8"))
    for rel, text in (files or {}).items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    return root


def shell(todos):
    """Text of a code file that still holds the given TODO ids ("1.3", ...)."""
    lines = ["class Shell {"]
    for t in todos:
        lines.append("    // TODO(owner %s) do something" % t)
    lines.append("}")
    return chr(10).join(lines) + chr(10)


def script(sid, name, todos, tests=(), path=None):
    return {"id": sid, "name": name, "path": path or "src/%s.cs" % name, "concept": "states",
            "todos": list(todos), "tests": list(tests)}


def plan(scripts, parts=None, targets=None):
    """A Job Runner plan; by default all scripts are in one part."""
    return {"phase": 2, "concepts": [{"id": "states", "name": "Worker states"}],
            "parts": parts or [{"name": "Part 1", "tasks": ["Shells and tests"],
                                "scripts": [s["id"] for s in scripts]}],
            "scripts": scripts, "targets": targets or [], "questions": []}


FULL_MD = """# Phase 2

## Notes for later

## Answers

### q1
It takes the shortest queue within the limit.

## Concept summary

### Worker states
A state machine with two states.

## Lessons
- one
- two
- three

## Process
Surprised me: the tests came first
Differently: start smaller
"""

FRESH = 4000000000.0   # a result time after any file written by a test
OLD = 1.0


def suite_result(tests, time=FRESH):
    return {"time": time, "tests": tests}


def set_switch(root, text):
    """Write config.json with the given raw text (str or bytes)."""
    p = Path(root) / ".guided-learning" / "config.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))


def mark_seen(root, run=1):
    """Note config.json as seen, so that the rehearsal folder of a test is not made again."""
    learning = Path(root) / ".guided-learning"
    write_json(learning / "local" / "seen.json", {"mtime": (learning / "config.json").stat().st_mtime_ns, "run": run})


def full_plan(n=2, parts=None):
    """A complete plan: three scripts (Worker, Cache, Importer) in one part, one concept, one target."""
    scripts = [script(1, "Worker", ["1.1", "1.2"], ["WorkerTests.Picks", "WorkerTests.Stops"]),
               script(2, "Cache", ["2.1"], ["CacheTests.Stores"]),
               script(3, "Importer", ["3.1"], ["ImporterTests.Imports"])]
    targets = [{"id": "jobs", "text": "Jobs done per minute", "measure": "20 test runs",
                "settings": ["Worker.speed"], "min": 40, "max": 60}]
    result = plan(scripts, parts, targets)
    result.update(phase=n, questions=[{"id": "q1", "concept": "states", "text": "How does it choose a queue?",
                                       "points": ["shortest", "within the limit"]}])
    return result


TWO_PARTS = [{"name": "Workers", "tasks": ["Shells", "Tests"], "scripts": [1, 2]},
             {"name": "Importer", "tasks": ["Shell"], "scripts": [3]}]

# The test code of full_plan, without the owner mark.
TEST_CODE = {"src/WorkerTests.cs": "class WorkerTests { void Picks() {} void Stops() {} }\n",
             "src/CacheTests.cs": "class CacheTests { void Stores() {} }\n",
             "src/ImporterTests.cs": "class ImporterTests { void Imports() {} }\n"}


def git(root, *args):
    """Run git in a repository of a test, as nobody in particular. Returns its output."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    done = subprocess.run(["git", "-C", str(root), "-c", "core.autocrlf=false"] + list(args), env=env,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if done.returncode:
        raise AssertionError("git %s: %s" % (" ".join(args), done.stderr.decode("utf-8", "replace")))
    return done.stdout.decode("utf-8")


def git_init(root):
    """Make root a repository with everything committed on main. False if git is missing."""
    try:
        git(root, "init", "-q")
    except OSError:
        return False
    (Path(root) / ".gitignore").write_bytes(b".guided-learning/local/\n.guided-learning/config.json\n")
    commit(root)
    git(root, "branch", "-q", "-M", "main")
    return True


def commit(root):
    git(root, "add", "-A")
    git(root, "commit", "-q", "--allow-empty", "-m", "x")
