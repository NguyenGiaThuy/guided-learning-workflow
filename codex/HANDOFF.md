# Handoff: port to Codex CLI

Read [shared/PORTING.md](../shared/PORTING.md) first. Nothing is built in this folder yet.

The owner uses Codex CLI. Version 0.137.0 was installed on 2026-12-22, with the `hooks` and `plugins` features on.

## From the documentation, not tried

Sources: [hooks](https://learn.chatgpt.com/docs/hooks), [plugins](https://developers.openai.com/codex/plugins/build), [skills](https://learn.chatgpt.com/docs/build-skills), [non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode). Check the current pages.

- `UserPromptSubmit` can block a prompt, `PreToolUse` can deny, `Stop` can make the AI continue.
- File edits arrive as `apply_patch`. The refusal of edits in `hooks.py` reads other tool names and inputs, and must read the paths and removed lines of a patch.
- A plugin can bundle skills and `hooks/hooks.json`. Its hooks get `PLUGIN_ROOT`, and the docs say `CLAUDE_PLUGIN_ROOT` too.
- Users must trust plugin hooks, again after a change. Say so in the README.
- A skill is called with `$name`. `agents/openai.yaml` with `allow_implicit_invocation: false` stops the AI from starting it by itself.
- The docs show no inline shell output in skills. Claude's `summarize-phase` and `build-phase` skills rely on it for the status.
- `codex exec --json` gives JSON lines.

## Open questions to try first

1. Do plugin hooks run in `codex exec`? The `--ai` checks and unattended tests need it.
2. Does a `UserPromptSubmit` block work for `$finish-phase`?
3. Does a `PreToolUse` deny stop `apply_patch`, also from a subagent?
4. One page says plugin lifecycle hooks are supported for plugins installed manually in Codex desktop. Do they work in the CLI?
