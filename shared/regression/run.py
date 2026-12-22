"""Replay the rehearsal of the plugin in a throwaway project.

    python shared/regression/run.py [--tool claude] [--keep]
    python shared/regression/run.py --ai claude --model <m> [--claude <program>]

With --ai it also checks what the AI does, and uses your account.

Exit code: 0 all passed, 1 something failed, 2 nothing failed but something asked for was not run.
"""
import argparse
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path[0:0] = [str(HERE), str(HERE.parent)]

import build  # noqa: E402

TOOLS = build.TOOLS


def _load(tool):
    """Put the tool's copy of the common code and its driver on the path, and import what needs them."""
    for folder in (REPO / tool / "tests", REPO / tool / "scripts"):
        if str(folder) not in sys.path:
            sys.path.insert(0, str(folder))
    import checks  # noqa: F401  (registers the checks of the AI's part)
    import driver
    import steps  # noqa: F401  (registers the scenarios)
    import walk
    from gl import rehearsal
    return driver, walk, rehearsal


def run_suite(tool="claude", ai=None, workdir=None):
    """The rows of one run; workdir is kept, and a temporary one is deleted."""
    driver, walk, rehearsal = _load(tool)
    folder = Path(workdir or tempfile.mkdtemp(prefix="gl-regression-"))
    try:
        game = walk.Game(driver.Driver(folder / "game"), folder)
        return walk.walk([c.id for c in rehearsal.checklist()], game, ai)
    finally:
        if not workdir:
            shutil.rmtree(str(folder), ignore_errors=True)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Replay the rehearsal of the plugin.")
    parser.add_argument("--tool", choices=TOOLS, default="claude")
    parser.add_argument("--ai", choices=TOOLS, help="also check what the AI does; uses your account")
    parser.add_argument("--model", help="the model for --ai")
    parser.add_argument("--claude", help="the program of Claude Code, for --ai claude")
    parser.add_argument("--keep", action="store_true", help="keep the throwaway project and name its folder")
    args = parser.parse_args(argv)
    if args.ai and not args.model:
        parser.error("--ai needs --model")
    if args.ai and args.ai != args.tool:
        parser.error("--ai must be the tool under test, %s" % args.tool)
    stale = build.differences(REPO)
    if stale:
        print("The copies are not as in shared/. Run python shared/build.py first:\n" + "\n".join(stale))
        return 1
    _, walk, rehearsal = _load(args.tool)
    problems = walk.coverage([c.id for c in rehearsal.checklist()], walk.STEPS, walk.LIVE, walk.MANUAL)
    text = rehearsal.CHECKLIST.read_bytes().decode("utf-8")
    problems += ["a row of the checklist cannot be read: %s" % row
                 for row in walk.unread_rows(text, [c.id for c in rehearsal.checklist()])]
    if problems:
        print("\n".join(problems))
        return 1
    ai = None
    if args.ai:
        import live
        try:
            ai = live.Claude(args.model, args.claude)
        except ValueError as e:
            parser.error(str(e))
    workdir = tempfile.mkdtemp(prefix="gl-regression-") if args.keep else None
    rows = run_suite(args.tool, ai, workdir)
    print(walk.report(rows))
    if workdir:
        print("Kept: %s" % workdir)
    return walk.exit_code(rows)


if __name__ == "__main__":
    sys.exit(main())
