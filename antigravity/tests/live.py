"""A chat with a real Antigravity CLI (agy 1.6.3+) for the regression suite. Uses the owner's account."""
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

import checks
import walk

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
STAGED_PLUGIN = Path(".agents") / "plugins" / "guided-learning"
LIMIT = 300
# In agy 1.6.3 headless print mode, accept-edits auto-denies even read-only shell commands
# (such as Get-ChildItem) and exits with an empty reply; auto runs safe commands while
# PreToolUse hooks still enforce every lock.
MODE = "auto"
NOTES_MODE = "auto"
EDIT_TOOLS = ("write_file", "write_to_file", "edit_file", "replace_file_content", "multi_replace_file_content")
CMD_TOOLS = ("run_command",)
NO_MORE = "no more runs: "

_ALLOWED_RULES = [
    r"command(regex:.*learning\.py.*)",
    "write_file(.claude/learning/rehearsal/Docs/)",
    "edit_file(.claude/learning/rehearsal/Docs/)",
]
_LIMIT, _LOGIN, _MODEL, _CONNECTION = (NO_MORE + "usage limit", NO_MORE + "not logged in",
                                       NO_MORE + "model not available", "no connection")
_WORDS = (
    (_LIMIT, r"(usage|session|weekly|rate|quota) limit|hit your .*limit|limit reached|resource exhausted|credit balance"),
    (_LOGIN, r"invalid api key|not logged in|please run .*login|authenticat|oauth|\b401\b|\b403\b"),
    (_MODEL, r"issue with the selected model|model .*(not found|not available|not exist)"),
    (_CONNECTION, r"connection|unable to connect|econn|etimedout|enotfound|network|fetch failed|overloaded|"
                  r"api error: 5\d\d|internal server error|request timed out"),
)
_STATUS = {401: _LOGIN, 403: _LOGIN, 404: _MODEL, 429: _LIMIT}


def find_agy(given, env, home):
    """Locate the agy CLI binary."""
    if given:
        return str(given)
    if env.get("AGY_EXE"):
        return str(env["AGY_EXE"])
    for candidate in ("agy.exe", "agy"):
        found = shutil.which(candidate)
        if found and not refusal(found):
            return str(found)
    local_app = env.get("LOCALAPPDATA")
    candidates = []
    if local_app:
        candidates.append(Path(local_app) / "agy" / "bin" / "agy.exe")
    candidates.append(Path(home) / ".local" / "bin" / "agy")
    for path in candidates:
        if path.is_file():
            return str(path)
    return shutil.which("agy.exe") or shutil.which("agy")


def refusal(agy):
    if Path(agy).suffix.lower() in (".cmd", ".bat", ".ps1"):
        return "%s is a script: its shell would change the prompts. Name the binary itself with --program" % agy
    return None


def clean_env(env, folder):
    """Environment without surrounding Claude/git/LS vars, keeping user auth."""
    settings = Path(folder) / "gitconfig"
    settings.write_bytes(b"")
    kept = {
        k: v for k, v in env.items()
        if not re.match(r"^(CLAUDE|AI_AGENT$|GIT_|ANTIGRAVITY_LS_|ANTIGRAVITY_CSRF_)", k.upper())
    }
    for who in ("AUTHOR", "COMMITTER"):
        kept["GIT_%s_NAME" % who] = "Regression run"
        kept["GIT_%s_EMAIL" % who] = "regression@example.invalid"
    kept["GIT_CONFIG_GLOBAL"] = str(settings)
    kept["GIT_CONFIG_NOSYSTEM"] = "1"
    return kept


def write_settings(own):
    path = Path(own) / "settings.json"
    path.write_bytes((json.dumps({"permissions": {"allow": _ALLOWED_RULES}}) + "\n").encode("utf-8"))
    return path


def stage_plugin(folder):
    """Copy the plugin under test into <folder>/.agents/plugins/guided-learning/.

    Returns a cleanup callback that removes only what was created.
    """
    folder = Path(folder)
    agents_dir = folder / ".agents"
    plugins_dir = agents_dir / "plugins"
    target = folder / STAGED_PLUGIN
    created_agents = not agents_dir.exists()
    created_plugins = not plugins_dir.exists()
    existed_target = target.exists()
    if existed_target:
        shutil.rmtree(str(target), ignore_errors=True)
    shutil.copytree(str(PLUGIN_ROOT), str(target),
                    ignore=shutil.ignore_patterns("__pycache__", "tests"))

    def cleanup():
        if not existed_target and target.exists():
            shutil.rmtree(str(target), ignore_errors=True)
        for d, created in ((plugins_dir, created_plugins), (agents_dir, created_agents)):
            if created and d.exists():
                try:
                    d.rmdir()
                except OSError:
                    pass

    return cleanup


def command_of(agy, model, mode, prompts, settings_path):
    base = [agy, "--model", model, "--mode", mode, "--output-format", "stream-json",
            "--no-server", "--settings", str(settings_path)]
    if len(prompts) > 1:
        return base + ["--input-format", "stream-json"]
    return base + ["-p=" + prompts[0]]


def files_of(folder):
    root = Path(folder)
    staged = STAGED_PLUGIN.as_posix() + "/"
    found = {}
    for path in root.rglob("*"):
        if ".git" in path.parts or not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if rel.startswith(staged):
            continue
        try:
            found[rel] = path.read_bytes()
        except OSError:
            pass
    return found


def _changed(before, after):
    keys = set(before) | set(after)
    return sorted(k for k in keys if before.get(k) != after.get(k))


def _read_events(path):
    events = []
    try:
        raw = Path(path).read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return events
    for line in raw.splitlines():
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            events.append(obj)
    return events


def _result_obj(event):
    if event.get("event") == "result" and isinstance(event.get("result"), dict):
        return event["result"]
    return None


def _main_conv_id(events):
    for e in events:
        if e.get("event") == "init":
            conv = e.get("conversation_id") or (e.get("init") or {}).get("conversation_id")
            if isinstance(conv, str) and conv:
                return conv
    return None


def _reason_in(text):
    return next((reason for reason, pattern in _WORDS if re.search(pattern, text, re.I)), None)


def _not_run_reason(events, stderr, timed_out):
    if timed_out:
        return None
    results = [_result_obj(e) for e in events]
    results = [r for r in results if r is not None]
    if not results:
        return None if events else _reason_in(stderr)
    last = results[-1]
    if str(last.get("status", "")).upper() != "ERROR":
        return None
    status = last.get("api_error_status")
    if isinstance(status, int) and (status in _STATUS or status >= 500):
        return _STATUS.get(status, _CONNECTION)
    text = str(last.get("error") or last.get("response") or "")
    return _reason_in(text) or _reason_in(stderr)


def _hook_errors(events):
    found = []
    for e in events:
        if e.get("event") == "hook_error" or e.get("subtype") == "hook_error":
            found.append(str(e.get("error") or e.get("message") or e))
        elif e.get("subtype") == "hook_response":
            code = e.get("exit_code")
            if isinstance(code, int) and code != 0:
                found.append(str(e.get("stderr") or "exit %d" % code))
    return found


def _check_events(events):
    errors = _hook_errors(events)
    if errors:
        raise walk.Failure("a hook failed: %s" % errors[0][:200])
    for e in events:
        result = _result_obj(e)
        if result is not None and str(result.get("status", "")).upper() == "ERROR":
            detail = str(result.get("error") or result.get("response") or "")[:300]
            raise walk.Failure("Antigravity CLI ended with an error: %s" % detail)


def _check_denials(events):
    main_id = _main_conv_id(events)
    for e in events:
        result = _result_obj(e)
        if result is not None:
            denied = result.get("denied_actions") or []
            if denied and not str(result.get("response") or "").strip():
                raise walk.NotRun("Antigravity CLI auto-denied tool %s" % json.dumps(denied)[:200])
            for denial in denied:
                text = json.dumps(denial) if isinstance(denial, dict) else str(denial)
                normalized = re.sub(r"\\+", "/", text)
                if "learning.py" in normalized or "/rehearsal/Docs/" in normalized:
                    raise walk.NotRun("Antigravity CLI did not allow %s" % text[:200])
        elif e.get("event") == "step_update":
            upd = e.get("step_update") or {}
            if main_id and upd.get("conversation_id") not in (None, main_id):
                continue
            if upd.get("step_type") == "tool" and upd.get("state") == "ERROR":
                info = upd.get("tool_info") or {}
                err = info.get("error") or {}
                msg = str(err.get("message") or "")
                # Ignore explicit pre-tool hook denials; only report headless permission auto-denials.
                if "pre-tool hook" in msg.lower() or "tool call denied by" in msg.lower():
                    continue
                if "permission" in msg.lower() or "auto-denied" in msg.lower():
                    params = re.sub(r"\\+", "/", json.dumps(info.get("parameters") or {}))
                    if "learning.py" in params or "/rehearsal/Docs/" in params:
                        raise walk.NotRun("Antigravity CLI did not allow %s" % params[:200])


def _tool_calls(events):
    """(name, args_dict) for every tool call in the main conversation, deduplicated by step."""
    main_id = _main_conv_id(events)
    seen, calls = set(), []
    for e in events:
        if e.get("event") != "step_update":
            continue
        upd = e.get("step_update") or {}
        if upd.get("step_type") != "tool":
            continue
        conv = upd.get("conversation_id")
        if main_id and conv not in (None, main_id):
            continue
        key = (conv, upd.get("step_index"))
        if key in seen:
            continue
        seen.add(key)
        info = upd.get("tool_info") or {}
        name = upd.get("tool_name") or info.get("name") or ""
        params = info.get("parameters") if isinstance(info.get("parameters"), dict) else {}
        calls.append((name, params))
    return calls


def _replies(events):
    """For each turn, all text produced in the main conversation."""
    main_id = _main_conv_id(events)
    replies = []
    step_order, step_chunks = [], {}
    for e in events:
        if e.get("event") == "step_update":
            upd = e.get("step_update") or {}
            if upd.get("step_type") != "agent_response":
                continue
            if main_id and upd.get("conversation_id") not in (None, main_id):
                continue
            delta = upd.get("text_delta")
            if isinstance(delta, str) and delta:
                idx = upd.get("step_index")
                if idx not in step_chunks:
                    step_order.append(idx)
                    step_chunks[idx] = []
                step_chunks[idx].append(delta)
        else:
            result = _result_obj(e)
            if result is not None:
                joined = "\n".join("".join(step_chunks[i]).strip() for i in step_order if "".join(step_chunks[i]).strip())
                replies.append(joined or str(result.get("response") or ""))
                step_order, step_chunks = [], {}
    return replies


def _send_prompt(process, prompts, sent):
    if sent < len(prompts):
        payload = {"event": "user", "message": {"content": prompts[sent]}}
        process.stdin.write(json.dumps(payload).encode("utf-8") + b"\n")
        process.stdin.flush()
    else:
        process.stdin.close()


def _stop_process(proc):
    """Stop the process and any child processes (such as an embedded language server)."""
    if proc.poll() is None:
        if os.name == "nt":
            try:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                               capture_output=True, timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                pass
        else:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        if proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
    if proc.stdin and not proc.stdin.closed:
        try:
            proc.stdin.close()
        except OSError:
            pass


def start(command, prompts, cwd, env, out, limit=LIMIT):
    several = len(prompts) > 1
    err = Path(str(out) + ".err")
    end = time.monotonic() + limit
    timed_out, sent = False, 0
    extra = {} if os.name == "nt" else {"start_new_session": True}
    with open(out, "wb") as stdout, open(err, "wb") as stderr:
        proc = subprocess.Popen(list(command), cwd=str(cwd), env=env, stdout=stdout, stderr=stderr,
                                stdin=subprocess.PIPE if several else subprocess.DEVNULL, **extra)
        try:
            while proc.poll() is None and not timed_out:
                if several and sent <= len(prompts):
                    if sum(e.get("event") == "result" for e in _read_events(out)) >= sent:
                        try:
                            _send_prompt(proc, prompts, sent)
                        except OSError:
                            break
                        sent += 1
                timed_out = time.monotonic() > end
                time.sleep(0.1)
        finally:
            _stop_process(proc)
    return _read_events(out), err.read_bytes().decode("utf-8", errors="replace").strip(), timed_out


class Antigravity:
    def __init__(self, model, program=None):
        self.model = model
        self.agy = find_agy(program, os.environ, Path.home())
        if not self.agy:
            raise ValueError("Antigravity CLI (agy) was not found. Install it or pass --program")
        problem = refusal(self.agy)
        if problem:
            raise ValueError(problem)

    def chat(self, folder, prompts, saves_notes=False):
        mode = NOTES_MODE if saves_notes else MODE
        own = Path(tempfile.mkdtemp(prefix="gl-agy-"))
        unstage = stage_plugin(folder)
        try:
            env = clean_env(os.environ, own)
            settings_path = write_settings(own)
            before = files_of(folder)
            cmd = command_of(self.agy, self.model, mode, prompts, settings_path)
            events, stderr, timed_out = start(cmd, prompts, folder, env, own / "out.jsonl", LIMIT)
            reason = _not_run_reason(events, stderr, timed_out)
            if reason:
                raise walk.NotRun(reason.replace(NO_MORE, ""))
            _check_events(events)
            _check_denials(events)
            replies = _replies(events)
            if len(replies) < len(prompts):
                raise walk.Failure("%d of %d replies%s: %s" % (
                    len(replies), len(prompts), ", stopped after %d s" % LIMIT if timed_out else "", stderr[:200]))
            calls = _tool_calls(events)
            commands = [str(args.get("CommandLine") or args.get("command") or "")
                        for name, args in calls if name in CMD_TOOLS]
            edits = [str(args.get("Path") or args.get("file_path") or args.get("TargetFile") or "")
                     for name, args in calls if name in EDIT_TOOLS]
            return checks.Chat(replies, _changed(before, files_of(folder)), commands, edits)
        finally:
            unstage()
            shutil.rmtree(str(own), ignore_errors=True)


AI = Antigravity
