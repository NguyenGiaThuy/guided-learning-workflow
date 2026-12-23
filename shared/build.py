"""Copy the common code of shared/ into the folder of each tool, and sync plugin versions from VERSION.

    python shared/build.py           copy and sync versions
    python shared/build.py --check   change nothing; exit 1 and name the files that differ
    python shared/build.py --force   also overwrite copies that were edited by hand

An installed plugin gets only its own folder, so the copies are committed. Edit the files in shared/ only.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

FOLDERS = ("scripts", "templates", "rehearsal")
TOOLS = ("claude", "antigravity")
VERSION_FILE = "VERSION"
MANIFESTS = {"claude": ".claude-plugin/plugin.json", "antigravity": "plugin.json"}
NOTE = ".copied.json"   # {path in the tool folder: hash} of the last copy, to see a change made by hand


class EditedByHand(Exception):
    """Copies that are neither as shared/ has them nor as the last copy left them."""


def read_version(root):
    """The canonical version string from root/VERSION, or None if VERSION is absent."""
    path = Path(root) / VERSION_FILE
    return path.read_text(encoding="utf-8").strip() if path.is_file() else None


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


def _copy_differences(root):
    """Paths of the copies that are missing, extra or different."""
    source, found = _files(Path(root) / "shared"), []
    for tool in TOOLS:
        copy = _files(Path(root) / tool)
        found += ["%s/%s" % (tool, rel) for rel in sorted(set(source) | set(copy)) if source.get(rel) != copy.get(rel)]
    return found


def _version_mismatches(root):
    """Manifest paths whose version differs from root/VERSION."""
    root = Path(root)
    ver = read_version(root)
    if ver is None:
        return []
    found = []
    for tool in TOOLS:
        rel = MANIFESTS.get(tool)
        if not rel:
            continue
        path = root / tool / rel
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("version") != ver:
            found.append("%s/%s" % (tool, rel))
    return found


def _sync_manifest(path, ver):
    """Update the JSON version field in path while preserving formatting and LF endings."""
    text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    updated, count = re.subn(r'("version"\s*:\s*")[^"]*(")', lambda m: m.group(1) + ver + m.group(2), text, count=1)
    if count != 1:
        data = json.loads(text)
        data["version"] = ver
        updated = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    else:
        json.loads(updated)   # ensure valid JSON before writing
    path.write_bytes(updated.encode("utf-8"))


def differences(root):
    """Paths of the copies and manifests that are missing, extra or different."""
    return _copy_differences(root) + _version_mismatches(root)


def _noted(folder):
    path = folder / NOTE
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def build(root, force=False):
    """Make the copies as shared/ has them and sync manifest versions; return the paths written or removed."""
    root = Path(root)
    source, changed = _files(root / "shared"), _copy_differences(root)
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
    ver = read_version(root)
    mismatched = _version_mismatches(root)
    for name in mismatched:
        _sync_manifest(root / name, ver)
    return changed + mismatched


def main(argv):
    root = Path(__file__).resolve().parent.parent
    if "--check" in argv:
        found = differences(root)
        print("\n".join(["Not as in shared/ or VERSION:"] + found) if found else "The copies are up to date.")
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
