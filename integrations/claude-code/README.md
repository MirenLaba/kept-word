# Claude Code integration

Claude Code can run a command at fixed moments of a session ("hooks"). It
passes a JSON object on stdin and reads the exit code: `0` continues, `2`
blocks, and the text on stderr is shown to the agent. KeptWord provides one
entry point for each moment: `kept-word hook <event>`.

Copy the `"hooks"` block from [`settings.example.json`](settings.example.json)
into your project's `.claude/settings.json` (or merge it with what is already
there). If `kept-word` is not on your PATH, use `python -m keptword hook <event>`
and make sure the package is installed (`pip install -e <path-to-kept-word>`).

Hook commands run with your user permissions. Read them before you enable them.

| Hook | Command | What it does | Which pain it addresses |
|---|---|---|---|
| `SessionStart` | `kept-word hook session-start` | Prints open stops and the owner's latest instructions into the agent's context. If a snapshot is waiting, prints it and tells the agent to reconcile first. | Lost context after compaction or a new session |
| `UserPromptSubmit` | `kept-word hook user-prompt` | Records every message of the owner word for word in `.keptword/instructions.jsonl`. Optional. | "Done" without the owner's actual words |
| `PreToolUse` | `kept-word hook pre-tool-use` | Matches the tool call against `settings.hook_map`. A match runs `kept-word before <action>`; a failed `stop` blocks the call (exit 2) and explains why. | Rules the agent "knows" but breaks |
| `PreCompact` | `kept-word hook pre-compact` | Saves `.keptword/snapshots/latest.md` and closes all gates until `kept-word reconcile --note "..."` is run. | Lost context after compaction |
| `Stop` | `kept-word hook stop` | Refuses to end the turn while a snapshot is not reconciled, and (if `stop_requires_logged_instruction` is on) while the owner's last message is not recorded. | Unverified "done" |

## Mapping tool calls to actions

`settings.hook_map` in your rules file decides which tool calls are gated:

```json
"hook_map": [
  { "tool": "Bash|PowerShell", "pattern": "send_mailing\\.py", "action": "send-mailing" },
  { "tool": "Edit|Write", "pattern": "config/production/", "action": "change-production-config" }
]
```

- `tool` - a regular expression matched against the whole tool name.
- `pattern` - a regular expression searched in the "subject": the command for
  `Bash` and `PowerShell`, the file path for `Edit` / `Write` / `MultiEdit` / `NotebookEdit`, the
  JSON of the input for other tools. Use `field` to pick a specific input field.
  Write paths with `/`: Windows paths are matched too.
- `action` - the gate to run. At least one rule must name it in `applies_to`,
  otherwise the call is blocked as an unknown action.

Inside rules, the subject is available as `{subject}`, and simple input fields
as `{command}`, `{file_path}` and so on.

## Notes

- If there is no rules file, `pre-tool-use` lets everything through. If the
  rules file is broken, it blocks: a broken gate must not look like an open one.
- The `Stop` hook blocks until the cause is fixed. The agent is told the exact
  command that fixes it, so it can resolve the situation itself.
- Hook formats can change between Claude Code versions. Check the current hooks
  documentation if a hook does not fire.

## Any other agent

KeptWord does not depend on Claude Code. For any agent or script, put this
instruction in the agent's system prompt or tool wrapper:

> Before any action listed in `.keptword/rules.json`, run `kept-word before <action>`.
> Exit code 2 means stop: do not proceed and do not work around it. Before you
> report a task as done, run `kept-word check-finish --task ... --evidence ... --instruction ...`.

Better still, call the CLI from the wrapper that executes the action, so the
check does not depend on the agent remembering it:

```bash
kept-word before send-mailing --param campaign="$CAMPAIGN" || exit 2
python send_mailing.py "$CAMPAIGN"
```
