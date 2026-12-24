"""Tests for antigravity/plugin.json, hooks.json, skills, README, and --agents-md setup."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import learning  # noqa: E402
from gl import antigravity, log, setup, texts, version  # noqa: E402

SKILLS = ROOT / "skills"
ALLOWED_MANIFEST_KEYS = {"name", "displayName", "version", "description", "author", "homepage",
                         "repository", "logo", "suggestedPrompts", "disabled"}
FREE_TEXT = ("change", "text")
SETTINGS = {
    "docs": "Docs/learning",
    "code": ["src"],
    "extensions": [".cs"],
    "ownerMark": '[Explicit("Owner")]',
    "suites": ["Unit"],
    "background": "C# web developer",
}


def read_skill(name):
    return (SKILLS / name / "SKILL.md").read_bytes().decode("utf-8")


def frontmatter(text):
    head = re.match(r"---\n(.*?)\n---\n", text, re.S).group(1)
    found = {}
    for line in head.split("\n"):
        key, value = line.split(": ", 1)
        found[key] = json.loads(value) if value.startswith('"') else value
    return found


def code_lines(text):
    body = text.split("\n---\n", 1)[1]
    blocks = re.findall(r"(?ms)^```[a-z]*\n(.*?)^```", body)
    spans = re.findall(r"`([^`\n]+)`", re.sub(r"(?ms)^```.*?^```", "", body))
    return spans + [line for b in blocks for line in b.split("\n")]


def script_calls(text):
    found = []
    for line in code_lines(text):
        m = re.search(r'learning\.py>?"?\s+(.+)$', line)
        if m:
            found.append(m.group(1).split())
        elif re.match(r"(log|record-tests|hand-over|setup|status|version|hook)( |$)", line):
            found.append(line.split())
    return found


class ManifestAndHooksTests(unittest.TestCase):
    def test_plugin_json_valid_and_only_allowed_keys(self):
        expected = (ROOT.parent / "VERSION").read_text(encoding="utf-8").strip()
        raw = (ROOT / "plugin.json").read_bytes()
        self.assertNotIn(b"\r", raw)
        data = json.loads(raw.decode("utf-8"))
        self.assertEqual(data["name"], "guided-learning")
        self.assertEqual(data["version"], expected)
        self.assertEqual(version.VERSION, expected)
        self.assertTrue(set(data) <= ALLOWED_MANIFEST_KEYS, set(data) - ALLOWED_MANIFEST_KEYS)
        self.assertEqual(version.TOOL, "antigravity")

    def test_hooks_json_structure_and_events(self):
        raw = (ROOT / "hooks.json").read_bytes()
        self.assertNotIn(b"\r", raw)
        top = json.loads(raw.decode("utf-8"))
        self.assertEqual(list(top), ["guided-learning"])
        spec = top["guided-learning"]
        self.assertEqual(sorted(spec), sorted(antigravity.EVENTS))
        for event, entries in spec.items():
            if event in ("PreToolUse", "PostToolUse"):
                self.assertEqual(len(entries), 1)
                self.assertEqual(entries[0]["matcher"], "*")
                handlers = entries[0]["hooks"]
            else:
                handlers = entries
            self.assertEqual(len(handlers), 1)
            self.assertEqual(handlers[0]["type"], "command")
            self.assertIn("hook --antigravity " + event, handlers[0]["command"])

    def test_plugin_hash_changes_with_root_hooks_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "plugin.json").write_bytes(b'{"name":"x","version":"0.4.0"}\n')
            (p / "hooks.json").write_bytes(b'{"a":1}\n')
            before = version.plugin_hash(p)
            (p / "hooks.json").write_bytes(b'{"a":2}\n')
            self.assertNotEqual(before, version.plugin_hash(p))


class SkillTests(unittest.TestCase):
    def each(self, fn):
        for name in texts.COMMANDS:
            with self.subTest(name):
                fn(name, read_skill(name))

    def test_one_skill_per_command(self):
        self.assertEqual({p.parent.name for p in SKILLS.glob("*/SKILL.md")}, set(texts.COMMANDS))

    def test_frontmatter_matches_commands(self):
        def check(name, text):
            head = frontmatter(text)
            _, hint, desc = texts.COMMANDS[name]
            self.assertEqual(head["name"], name)
            self.assertEqual(head["description"], desc)
            self.assertEqual(head.get("argument-hint", ""), hint)
            self.assertEqual(head.get("disable-model-invocation"), "true")
            self.assertNotIn("allowed-tools", head)
        self.each(check)

    def test_line_limit_lf_and_no_claude_references(self):
        def check(name, text):
            self.assertLessEqual(len(text.splitlines()), 80)
            self.assertNotIn("\r", text)
            self.assertNotIn("CLAUDE_PLUGIN_ROOT", text)
            self.assertNotIn("run.sh", text)
            self.assertNotIn("!`", text)
            for line in text.splitlines():
                if re.search(r"\bgames?\b", line, re.I):
                    self.fail("%s: %s" % (name, line))
        self.each(check)

    def test_script_calls_and_log_fields(self):
        kinds = set()

        def check(name, text):
            for words in script_calls(text):
                self.assertIn(words[0], learning.SUBCOMMANDS, (name, words))
                names = re.findall(r"\b([a-z]+)=", " ".join(words[2:]))
                if words[0] == "log" and names:
                    self.assertEqual(tuple(n for n in names if n != "phase"), log.FIELDS[words[1]], words[1])
                    kinds.add(words[1])
        self.each(check)
        self.assertEqual(kinds, set(log.FIELDS) - {"note"})

    def test_owner_words_use_stdin(self):
        def check(name, text):
            for line in code_lines(text):
                fields = re.findall(r"\b(%s)=(\S+)" % "|".join(FREE_TEXT), line)
                self.assertEqual([v for _, v in fields], ["-"] * len(fields), line)
        self.each(check)

    def test_setup_uses_agents_md_flag(self):
        text = read_skill("setup-learning")
        self.assertIn("AGENTS.md", text)
        self.assertIn("--agents-md", text)
        self.assertNotIn("CLAUDE.md", text)
        self.assertNotIn("--claude-md", text)

    def test_pedagogical_rules_preserved(self):
        text = " ".join(read_skill("summarize-phase").split())
        for phrase in ("`I don't know`", "second hint", "After the third miss", "`After the explanation:`",
                       "`explained`", "may be a copy", "ask the owner to choose",
                       "`After the explanation: went on without saying it back`", "do not ask again",
                       "the owner may skip any or all of these", "`- skipped`", "Never skip for the owner",
                       "one owner script", "git history",
                       "Before the first tweak", "a failing owner test sends the phase back to build",
                       "commit their code", "after `/finish-phase N`", "before the merge",
                       "Notes go there", "`log note`"):
            self.assertIn(phrase, text)

    def test_start_phase_plan_example_keys(self):
        example = json.loads(re.search(r"```json\n(.*?)\n```", read_skill("start-phase"), re.S).group(1))
        self.assertEqual(set(example), {"phase", "concepts", "parts", "scripts", "targets", "questionCount", "questions"})


class AgentsMdSetupTests(unittest.TestCase):
    def test_setup_agents_md_flag_and_idempotency(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            root.mkdir()
            settings_file = Path(tmp) / "settings.json"
            settings_file.write_bytes(json.dumps(SETTINGS).encode("utf-8"))
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "learning.py"),
                                   "setup", str(settings_file), "--agents-md"],
                                  cwd=str(root), capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn(texts.setup_section_added("AGENTS.md"), done.stdout)
            first = (root / "AGENTS.md").read_bytes()
            self.assertIn(b"<!-- guided-learning:start -->", first)

            # Second run is idempotent.
            second_done = setup.apply(root, SETTINGS, agentsMd=True)
            self.assertIn(texts.setup_section_there("AGENTS.md"), second_done)
            self.assertEqual((root / "AGENTS.md").read_bytes(), first)


class ReadmeTests(unittest.TestCase):
    def test_commands_table_and_links_and_caveats(self):
        expected = (ROOT.parent / "VERSION").read_text(encoding="utf-8").strip()
        raw = (ROOT / "README.md").read_bytes()
        self.assertNotIn(b"\r", raw)
        text = raw.decode("utf-8")
        self.assertIn("Version %s." % expected, text)
        rows = re.findall(r"(?m)^\| `/([a-z-]+)` \|(?: `(.*?)`)? \| (.*) \|$", text)
        self.assertEqual(rows, [(name, hint, desc) for name, (_, hint, desc) in texts.COMMANDS.items()])
        for link in re.findall(r"\]\(([^)#:]+)\)", text):
            self.assertTrue((ROOT / link).exists(), link)
        self.assertIn("fail open", text)
        self.assertIn("PostToolUse", text)
        self.assertIn("Stop", text)
        self.assertIn("agy -p", text)


if __name__ == "__main__":
    unittest.main()
