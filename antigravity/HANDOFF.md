# Handoff: port to Antigravity CLI

Read [shared/PORTING.md](../shared/PORTING.md) first. Nothing is built in this folder yet.

The owner uses Antigravity CLI (`agy`). It was not found on the path on 2026-12-22.

## From the documentation, not tried

Sources: [hooks](https://antigravity.google/docs/hooks), [plugins](https://antigravity.google/docs/plugins), [skills](https://antigravity.google/docs/skills), [headless mode](https://antigravity.google/docs/cli/headless). Check the current pages.

- Events: `SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`, `Stop`. The CLI's own format has no prompt-submit event.
- To block a command: `PreInvocation` gets `lastUserInput` and can end with `terminationBehavior: "terminate"` and an `errorMessage`. The plugin page does not list `PreInvocation` among the hooks of plugins.
- `PreToolUse` can deny `write_file`, `edit_file` and `run_command`. `Stop` can answer `continue`.
- **Hooks fail open:** a crash, timeout, non-zero exit or invalid JSON lets the tool run. A guard must exit 0 with a `deny`.
- Input is JSON in camelCase, with other names than Claude's (`toolCall`, `conversationId`, `workspacePaths`).
- On Windows hooks run through `cmd.exe`. A plugin's hooks run with the plugin root as working folder.
- The pages name two different fields for barring a skill from the AI (`disable-model-invocation`, `disable-slash-command`).
- `agy -p` with `--output-format stream-json` runs without a chat window.

## Open questions to try first

1. Can a plugin block a typed command before the AI sees it, in the CLI?
2. Do hooks run with `agy -p`?
3. Does a `deny` stop an edit of a file, also from a subagent?
4. What happens to the guards when a hook fails? Tell the owner what is then not enforced.
