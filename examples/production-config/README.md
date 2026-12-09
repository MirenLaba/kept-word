# Example: changing production configuration

The strictest example. It shows:

- **Gates on file edits**: with the Claude Code `PreToolUse` hook, an `Edit` or
  `Write` to a path matching `<YOUR_PROD_CONFIG_REGEX>` runs the
  `change-production-config` gate first. The file path is available to rules as
  `{file_path}` and `{subject}`.
- **A finish gate**: `PROD-04` applies to the special action `finish`, so
  `kept-word check-finish` refuses "done" without a fresh health report.
- **Owner's instruction logged word for word**: `stop_requires_logged_instruction`
  makes the `Stop` hook refuse to end a turn while the owner's last message is
  not in the instruction log. Add the `UserPromptSubmit` hook to record it
  automatically.
- **No overrides** (`allow_override: false`).

Typical flow for an agent:

```bash
kept-word before change-production-config --param file_path=<YOUR_FILE>
# ... make the change ...
kept-word before deploy-production --param version=<YOUR_VERSION>
# ... deploy, run the health check ...
kept-word check-finish --task "<YOUR_TASK>" \
    --evidence <YOUR_HEALTH_REPORT> --evidence-cmd "<YOUR_SMOKE_TEST>" \
    --instruction latest
```
