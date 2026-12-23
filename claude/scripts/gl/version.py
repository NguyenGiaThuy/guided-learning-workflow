import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
MANIFESTS = (Path(".claude-plugin") / "plugin.json", Path("plugin.json"))
HASHED_DIRS = ("hooks", "scripts", "skills", "templates", "rehearsal")
HASHED_FILES = ("hooks.json", "plugin.json")
TOOL = ("claude" if (ROOT / ".claude-plugin" / "plugin.json").is_file()
        else "antigravity" if (ROOT / "plugin.json").is_file()
        else "claude")


def _read_version():
    for rel in MANIFESTS:
        path = ROOT / rel
        if path.is_file():
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)["version"]
    raise FileNotFoundError("No plugin manifest found in %s" % ROOT)


VERSION = _read_version()


def plugin_hash(root=None):
    """6 hex characters over the plugin folders and root manifests; ignores CRLF and __pycache__."""
    base = Path(root) if root is not None else ROOT
    files = []
    for name in HASHED_DIRS:
        folder = base / name
        if not folder.is_dir():
            continue
        for p in folder.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                files.append((p.relative_to(base).as_posix(), p))
    for name in HASHED_FILES:
        p = base / name
        if p.is_file():
            files.append((p.relative_to(base).as_posix(), p))
    digest = hashlib.sha256()
    for rel, p in sorted(files):
        data = p.read_bytes().replace(b"\r\n", b"\n")
        digest.update(rel.encode("utf-8") + b"\0")
        digest.update(hashlib.sha256(data).digest())
    return digest.hexdigest()[:6]
