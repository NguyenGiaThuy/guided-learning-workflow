"""Copy the common code of shared/ into the folder of each tool.

    python shared/build.py           copy
    python shared/build.py --check   change nothing; exit 1 and name the files that differ
    python shared/build.py --force   also overwrite copies that were edited by hand

An installed plugin gets only its own folder, so the copies are committed. Edit the files in shared/ only.
"""
import hashlib
import json
import sys
from pathlib import Path

FOLDERS = ("scripts", "templates", "rehearsal")
TOOLS = ("claude",)
NOTE = ".copied.json"   # {path in the tool folder: hash} of the last copy, to see a change made by hand


class EditedByHand(Exception):
    """Copies that are neither as shared/ has them nor as the last copy left them."""


def _files(folder):
    """{relative path: bytes, with LF endings} of the common folders under `folder`."""
    found = {}
    for name in FOLDERS:
        for path in (folder / name).rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                found[path.relative_to(folder).as_posix()] = path.read_bytes().replace(b"\r\n", b"\n")
    return found


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def differences(root):
    """Paths of the copies that are missing, extra or different."""
    source, found = _files(Path(root) / "shared"), []
    for tool in TOOLS:
        copy = _files(Path(root) / tool)
        found += ["%s/%s" % (tool, rel) for rel in sorted(set(source) | set(copy)) if source.get(rel) != copy.get(rel)]
    return found


def _noted(folder):
    path = folder / NOTE
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def build(root, force=False):
    """Make the copies as shared/ has them; return the paths written or removed."""
    root = Path(root)
    source, changed = _files(root / "shared"), differences(root)
    if not force:
        by_hand = []
        for name in changed:
            tool, rel = name.split("/", 1)
            path = root / name
            if path.is_file() and _hash(path.read_bytes().replace(b"\r\n", b"\n")) != _noted(root / tool).get(rel):
                by_hand.append(name)
        if by_hand:
            raise EditedByHand(by_hand)
    for name in changed:
        rel, path = name.split("/", 1)[1], root / name
        if rel in source:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source[rel])
        else:
            path.unlink()
    for tool in TOOLS:
        note = json.dumps({rel: _hash(data) for rel, data in source.items()}, indent=1, sort_keys=True) + "\n"
        (root / tool).mkdir(parents=True, exist_ok=True)
        (root / tool / NOTE).write_bytes(note.encode("utf-8"))
    return changed


def main(argv):
    root = Path(__file__).resolve().parent.parent
    if "--check" in argv:
        found = differences(root)
        print("\n".join(["Not as in shared/:"] + found) if found else "The copies are up to date.")
        return 1 if found else 0
    try:
        changed = build(root, force="--force" in argv)
    except EditedByHand as e:
        print("Edited by hand, so nothing was copied. Move the change to shared/, or run with --force to lose it:\n"
              + "\n".join(e.args[0]))
        return 1
    print("\n".join(changed) if changed else "Nothing to copy.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
