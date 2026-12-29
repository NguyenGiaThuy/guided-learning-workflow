"""Adapter between Antigravity's camelCase hook payloads and gl.hooks / gl.commands.

Antigravity hooks use protojson (strict camelCase output, unknown keys rejected) and fail open on
non-zero exit or invalid JSON, so answer() always returns a single valid JSON line and exits 0.
Plugin hooks run with the plugin root as working directory, so project discovery reads `cwd` or
`workspacePaths[0]` from stdin instead of os.getcwd().
"""
import hashlib
import json
import os
import re
import time
import uuid
from pathlib import Path

from . import commands, hooks, project, rehearsal, render, store, texts
from .project import LEARNING

DAY = 24 * 3600
MAX_FORCE_CONTINUES = 2
_WRITE_TOOLS = ("write_file", "write_to_file")
_EDIT_TOOLS = ("edit_file", "replace_file_content", "multi_replace_file_content")
_USER_REQUEST = re.compile(r"^\s*<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>\s*$", re.S)


def _cwd(data):
    """Project directory from the payload, falling back to workspacePaths[0] then os.getcwd()."""
    if isinstance(data, dict):
        given = data.get("cwd")
        if isinstance(given, str) and given.strip():
            return given
        workspaces = data.get("workspacePaths")
        if isinstance(workspaces, list):
            for path in workspaces:
                if isinstance(path, str) and path.strip():
                    return path
    return os.getcwd()


def _session(data):
    if not isinstance(data, dict):
        return None
    conv = data.get("conversationId")
    return conv if isinstance(conv, str) and conv else None


def _strip_user_request(text):
    if not isinstance(text, str):
        return ""
    match = _USER_REQUEST.match(text)
    return match.group(1) if match else text


def _system_step(ai_text, owner_markdown=None):
    inner = {"systemMessage": ai_text}
    if owner_markdown is not None:
        inner["metadata"] = {"user_markdown": owner_markdown}
    return {"systemMessage": inner}


def _error_step(user_text):
    return {"errorMessage": {"userMessage": user_text}}


# --- tool translation -----------------------------------------------------------------------------

def _tool_path(args):
    for key in ("Path", "path", "TargetFile", "file_path"):
        value = args.get(key)
        if value is not None:
            return value
    return None


def _translate_write(args):
    path = _tool_path(args)
    append = bool(args.get("Append") or args.get("append"))
    if append:
        # Append never removes existing TODOs, while Edit still resolves the path and blocks locked/workflow files.
        return "Edit", {"file_path": path, "old_string": "", "new_string": ""}
    if "Content" in args:
        content = args.get("Content")
    elif "content" in args:
        content = args.get("content")
    else:
        content = args.get("CodeContent")
    return "Write", {"file_path": path, "content": content}


def _translate_edit(args):
    path = _tool_path(args)
    if isinstance(args.get("Edits"), list):
        edits = []
        for item in args["Edits"]:
            if isinstance(item, dict):
                edits.append({"old_string": item.get("Target"), "new_string": item.get("Replacement"),
                              "replace_all": True})
        return "MultiEdit", {"file_path": path, "edits": edits}
    if isinstance(args.get("ReplacementChunks"), list):
        edits = []
        for item in args["ReplacementChunks"]:
            if isinstance(item, dict):
                edits.append({"old_string": item.get("TargetContent"),
                              "new_string": item.get("ReplacementContent"), "replace_all": True})
        return "MultiEdit", {"file_path": path, "edits": edits}
    old = args.get("Target") if "Target" in args else args.get("TargetContent")
    new = args.get("Replacement") if "Replacement" in args else args.get("ReplacementContent")
    return "Edit", {"file_path": path, "old_string": old, "new_string": new, "replace_all": True}


def _translate_tool(data, cwd):
    tool_call = data.get("toolCall") if isinstance(data.get("toolCall"), dict) else {}
    name = tool_call.get("name")
    args = tool_call.get("args") if isinstance(tool_call.get("args"), dict) else {}
    if name in _WRITE_TOOLS:
        claude_name, claude_input = _translate_write(args)
    elif name in _EDIT_TOOLS:
        claude_name, claude_input = _translate_edit(args)
    else:
        claude_name, claude_input = name, args
    return {
        "tool_name": claude_name,
        "tool_input": claude_input,
        "tool_use_id": tool_call.get("id"),
        "session_id": _session(data),
        "cwd": cwd,
    }


# --- pending alerts (PostToolUse -> PostInvocation / PreInvocation) -------------------------------

def _conv_key(conv_id):
    key = conv_id or "default"
    return hashlib.sha256(key.encode("utf-8", "surrogatepass")).hexdigest()[:24]


def _conv_dir(folder, conv_id):
    return Path(folder) / _conv_key(conv_id)


def _state_file(folder, conv_id):
    return _conv_dir(folder, conv_id) / "state.json"


def _msg_hash(text):
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def _alert_dirs(data, cwd):
    dirs = []
    try:
        found = project.find(cwd)
    except Exception:
        found = None
    if found is not None:
        dirs.append(found.root / LEARNING / "local" / "alerts")
    else:
        folder = Path(os.path.realpath(cwd))
        for d in [folder] + list(folder.parents):
            local = d / LEARNING / "local"
            if local.is_dir():
                dirs.append(local / "alerts")
                break
    artifact = data.get("artifactDirectoryPath") if isinstance(data, dict) else None
    if isinstance(artifact, str) and artifact.strip():
        dirs.append(Path(artifact) / "scratch" / "gl-alerts")
    return dirs


def _prune_old(folder):
    limit = time.time() - DAY
    try:
        for name in os.listdir(folder):
            path = folder / name
            try:
                if path.is_dir():
                    for child in os.listdir(path):
                        cpath = path / child
                        try:
                            if os.stat(cpath).st_mtime < limit:
                                os.remove(cpath)
                        except OSError:
                            pass
                    try:
                        if not os.listdir(path):
                            os.rmdir(path)
                    except OSError:
                        pass
                elif os.stat(path).st_mtime < limit:
                    os.remove(path)
            except OSError:
                pass
    except OSError:
        pass


def _read_turn_state(dirs, conv_id):
    for folder in dirs:
        path = _state_file(folder, conv_id)
        if not path.is_file():
            continue
        try:
            stored = store.read(path)
        except Exception:
            continue
        continues = stored.get("continues")
        continues = continues if isinstance(continues, int) and continues >= 0 else 0
        seen = stored.get("seen")
        seen = [s for s in seen if isinstance(s, str)] if isinstance(seen, list) else []
        return continues, seen
    return 0, []


def _write_turn_state(dirs, conv_id, continues, seen):
    if not dirs:
        return
    try:
        store.write(_state_file(dirs[0], conv_id), {"continues": continues, "seen": seen})
    except OSError:
        pass


def _reset_turn_state(data, cwd):
    conv_id = _session(data)
    for folder in _alert_dirs(data, cwd):
        path = _state_file(folder, conv_id)
        try:
            if path.is_file():
                os.remove(path)
        except OSError:
            pass


def _save_alert(data, cwd, owner_msg, ai_msg, blocking=False):
    dirs = _alert_dirs(data, cwd)
    if not dirs:
        return
    conv_id = _session(data)
    cdir = _conv_dir(dirs[0], conv_id)
    filename = "alert-%020d-%s.json" % (time.time_ns(), uuid.uuid4().hex[:12])
    target = cdir / filename
    try:
        store.write(target, {"owner": owner_msg, "ai": ai_msg, "blocking": bool(blocking)})
        _prune_old(dirs[0])
    except OSError:
        pass


def _consume_alerts(data, cwd, seen=None):
    """Consume all pending alerts for this conversation, deduplicating by ai_msg hash.

    Returns (steps, any_blocking, new_hashes).
    """
    steps = []
    any_blocking = False
    known = set(seen or ())
    batch_seen = set()
    new_hashes = []
    conv_id = _session(data)
    for folder in _alert_dirs(data, cwd):
        cdir = _conv_dir(folder, conv_id)
        if not cdir.is_dir():
            continue
        try:
            names = sorted(n for n in os.listdir(cdir) if n.startswith("alert-") and n.endswith(".json"))
        except OSError:
            continue
        for name in names:
            target = cdir / name
            try:
                item = store.read(target)
            except Exception:
                item = {}
            try:
                os.remove(target)
            except OSError:
                pass
            if not isinstance(item, dict) or not item:
                continue
            ai_msg = str(item.get("ai") or item.get("owner") or "")
            owner_msg = str(item.get("owner") or "")
            is_blocking = bool(item.get("blocking"))
            digest = _msg_hash(ai_msg)
            if digest in known:
                if digest in batch_seen and is_blocking:
                    any_blocking = True
                continue
            known.add(digest)
            batch_seen.add(digest)
            new_hashes.append(digest)
            if is_blocking:
                any_blocking = True
            steps.append(_system_step(ai_msg, owner_msg))
    return steps, any_blocking, new_hashes


# --- transcript reading for Stop ------------------------------------------------------------------

def _text_of_value(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts = []
        for item in value:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "\n".join(p for p in parts if p)
    return ""


def _read_jsonl(path):
    entries = []
    try:
        raw = Path(path).read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return entries
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            entries.append(obj)
    return entries


def _full_entry_content(transcript_path, step_index):
    full_path = Path(transcript_path).with_name("transcript_full.jsonl")
    if not full_path.is_file():
        return None
    for entry in reversed(_read_jsonl(full_path)):
        if entry.get("step_index") == step_index:
            return _text_of_value(entry.get("content") or entry.get("response") or entry.get("text"))
    return None


def _last_assistant_message(data):
    direct = data.get("lastAssistantMessage")
    if isinstance(direct, str) and direct:
        return direct
    transcript = data.get("transcriptPath")
    if not isinstance(transcript, str) or not transcript.strip():
        return ""
    entries = _read_jsonl(transcript)
    collected = []
    for entry in reversed(entries):
        if entry.get("type") == "USER_INPUT":
            break
        if entry.get("type") != "PLANNER_RESPONSE":
            continue
        truncated = entry.get("truncated_fields")
        text = None
        if isinstance(truncated, list) and "content" in truncated and entry.get("step_index") is not None:
            text = _full_entry_content(transcript, entry.get("step_index"))
        if not text:
            text = _text_of_value(entry.get("content") or entry.get("response") or entry.get("text"))
        if text:
            collected.append(text)
    collected.reverse()
    return "\n".join(collected)


# --- event handlers -------------------------------------------------------------------------------

def _session_start(data, cwd):
    conv_id = _session(data)
    result = hooks.handle("SessionStart", {"session_id": conv_id, "cwd": cwd}, cwd)
    if not result:
        return {}
    owner_line = result.get("systemMessage", "")
    ai_context = (result.get("hookSpecificOutput") or {}).get("additionalContext") or owner_line
    return {"injectSteps": [_system_step(ai_context, owner_line)]}


def _status_line(found, conv_id):
    return render.one_line(found) if found.hooks_seen(conv_id) else texts.HOOKS_NOT_SEEN


def _run_command(found, prompt, parsed, conv_id, cwd):
    """Run a slash command for PreInvocation. Returns (ok, text)."""
    name, argument = parsed
    if name == "summarize-phase":
        line = _status_line(found, conv_id)
        out = rehearsal.run(found, "summarize-phase", argument, watch=True, session=conv_id, above=line)
        return out.ok, out.text
    if name == "build-phase":
        out = rehearsal.run(found, "build-phase", argument, watch=True, session=conv_id)
        if not out.ok:
            return False, out.text
        line = _status_line(found, conv_id)
        status_out = rehearsal.run(found, "summarize-phase", argument, watch=False, above=line)
        return True, status_out.text + "\n" + out.text
    result = hooks.handle("UserPromptSubmit", {"prompt": prompt, "session_id": conv_id, "cwd": cwd}, cwd)
    if not result:
        return True, ""
    if result.get("decision") == "block":
        return False, result.get("reason", "")
    return True, (result.get("hookSpecificOutput") or {}).get("additionalContext", "")


def _pre_invocation(data, cwd):
    if not isinstance(data, dict):
        return {}
    inv_num = data.get("invocationNum", 0)
    if inv_num == 0:
        _reset_turn_state(data, cwd)
    steps, _, _ = _consume_alerts(data, cwd)
    if inv_num == 0:
        prompt = _strip_user_request(data.get("lastUserInput"))
        parsed = commands.parse(prompt)
        if parsed is not None and parsed[0] != "setup-learning":
            conv_id = _session(data)
            try:
                found = project.find(cwd)
                if found is not None:
                    rehearsal.sync(found)
                    ok, text = _run_command(found, prompt, parsed, conv_id, cwd)
                    if not ok:
                        steps.append(_error_step(text))
                        return {"injectSteps": steps, "terminationBehavior": "terminate"}
                    if text:
                        steps.append(_system_step(text))
            except Exception as e:
                if isinstance(e, (hooks.HookError, rehearsal.RehearsalError, store.BadJson,
                                  store.LockTimeout, OSError)):
                    msg = texts.hook_error(e)
                else:
                    msg = texts.unexpected_error(e)
                steps.append(_error_step(msg))
                return {"injectSteps": steps, "terminationBehavior": "terminate"}
    return {"injectSteps": steps} if steps else {}


def _in_project(cwd):
    """True if cwd is inside a project, including when project.json is unreadable."""
    try:
        return project.find(cwd) is not None
    except store.BadJson:
        return True
    except Exception:
        return False


def _pre_tool_use(data, cwd):
    try:
        translated = _translate_tool(data, cwd) if isinstance(data, dict) else None
        result = hooks.handle("PreToolUse", translated, cwd)
    except Exception as e:
        if _in_project(cwd):
            return {"decision": "deny", "reason": texts.unexpected_error(e)}
        return {}
    if isinstance(result, dict):
        out = result.get("hookSpecificOutput")
        if isinstance(out, dict) and out.get("permissionDecision") == "deny":
            return {"decision": "deny", "reason": out.get("permissionDecisionReason", "")}
    return {}


def _post_tool_use(data, cwd):
    if not isinstance(data, dict):
        return {}
    event = "PostToolUseFailure" if data.get("error") else "PostToolUse"
    translated = _translate_tool(data, cwd)
    result = hooks.handle(event, translated, cwd)
    if isinstance(result, dict) and result:
        owner_msg = result.get("systemMessage", "")
        ai_msg = (result.get("reason")
                  or (result.get("hookSpecificOutput") or {}).get("additionalContext")
                  or owner_msg)
        blocking = result.get("decision") == "block"
        _save_alert(data, cwd, owner_msg, ai_msg, blocking=blocking)
    return {}


def _post_invocation(data, cwd):
    if not isinstance(data, dict):
        return {}
    dirs = _alert_dirs(data, cwd)
    conv_id = _session(data)
    continues, seen = _read_turn_state(dirs, conv_id)
    steps, any_blocking, new_hashes = _consume_alerts(data, cwd, seen=seen)
    if not steps:
        return {}
    updated_seen = seen + new_hashes
    if any_blocking and continues < MAX_FORCE_CONTINUES:
        _write_turn_state(dirs, conv_id, continues + 1, updated_seen)
        return {"injectSteps": steps, "terminationBehavior": "force_continue"}
    _write_turn_state(dirs, conv_id, continues, updated_seen)
    return {"injectSteps": steps}


def _stop(data, cwd):
    if not isinstance(data, dict):
        return {"decision": "allow"}
    reason = data.get("terminationReason")
    if reason and reason != "NO_TOOL_CALL":
        return {"decision": "allow"}
    message = _last_assistant_message(data)
    result = hooks.handle("Stop", {"session_id": _session(data), "last_assistant_message": message, "cwd": cwd}, cwd)
    if isinstance(result, dict) and result.get("decision") == "block":
        return {"decision": "continue", "reason": result.get("reason", "")}
    return {"decision": "allow"}


_HANDLERS = {
    "SessionStart": _session_start,
    "PreInvocation": _pre_invocation,
    "PreToolUse": _pre_tool_use,
    "PostToolUse": _post_tool_use,
    "PostInvocation": _post_invocation,
    "Stop": _stop,
}
EVENTS = tuple(_HANDLERS)


def handle(event, data, cwd):
    handler = _HANDLERS.get(event)
    if handler is None:
        return {}
    return handler(data, cwd)


def answer(event, raw):
    """The output for the bytes of stdin: always one valid JSON line."""
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except Exception:
        data = None
    try:
        cwd = _cwd(data)
    except OSError:
        return "{}"
    result = handle(event, data, cwd)
    return json.dumps(result)
