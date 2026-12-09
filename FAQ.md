# FAQ

[Українською](FAQ.uk.md)

**1. What is agent-gates in one sentence?**
A small command-line tool that runs your rules as checks *before* an AI agent
acts, and refuses the action when a `stop` rule fails.

**2. Why not just write the rules in the system prompt?**
Do that too. But a prompt is advice: in a long task the agent can know a rule
and still skip it. A gate is a check that runs whether or not the agent
remembers it, especially when it is called from a hook or from the script that
performs the action.

**3. Does it work only with Claude Code?**
No. The core is a CLI: any agent, script or CI job can call
`gates before <action>` and stop on exit code 2. Claude Code hooks are one
ready-made integration.

**4. What do I need to install?**
Python 3.9 or newer. No other dependencies. PyYAML only if you want YAML rules.

**5. Can the agent simply skip the gate?**
If you rely on the agent calling the CLI itself - yes, it can forget. That is why
the recommended setups call the gate from outside the agent: a Claude Code
`PreToolUse` hook, or the wrapper script that does the real action.

**6. Can the agent override a stop?**
Only if `allow_override` is `true`, and only with a written reason. Every
override goes to the review queue. For irreversible actions set
`allow_override` to `false`.

**7. Why does every rule need a `why`?**
A rule without its reason gets deleted the first time it is inconvenient. The
reason is shown every time the rule stops something, so the person (or agent)
understands what it protects.

**8. What is the difference between `stop`, `warn` and `info`?**
`stop` blocks the action. `warn` is shown but does not block. `info` is shown as
information. A rule without a check is a reminder: it never fails.

**9. What is the review queue for?**
A stop means the rules did not foresee something. Instead of being worked
around, it is recorded in `.gates/blocks.jsonl`. It can be closed only by
describing how the rules or the system were improved, so the rule gets more
precise instead of weaker.

**10. What happens when the conversation is compacted?**
The `PreCompact` hook saves a snapshot (owner's last instructions word for word,
open stops, recent gate runs, your chosen files) and closes all gates. After
compaction, `SessionStart` shows the snapshot to the agent. Gates reopen only
after `gates reconcile --note "..."`.

**11. Why "word for word" instructions?**
Summaries drift. When a task is finished, it should be possible to see the exact
words of the person who asked for it. `gates log-instruction` stores the text
unchanged, and `check-finish` links the result to it.

**12. What counts as evidence for `check-finish`?**
A non-empty file (`--evidence`) or a command that exits with 0
(`--evidence-cmd`), for example a test run or a health check. You can add your
own rules for the special action `finish`.

**13. Where is the data stored? Is anything sent anywhere?**
Only in `.gates/` in your project, as plain JSON, JSONL and Markdown. The tool
makes no network calls. Commands you put in your own checks may, of course.

**14. Is it safe to run `command_exit_zero` and `python` checks?**
They run code you wrote, with your permissions. Treat a rules file like a
script: do not use rules files from sources you do not trust.

**15. Should I commit `.gates/` to version control?**
Commit `rules.json` and your custom checks. The logs (`journal.jsonl`,
`blocks.jsonl`, `instructions.jsonl`, `snapshots/`) may contain private text;
decide per project, and keep them out of public repositories.

**16. Can I use YAML instead of JSON?**
Yes: name the file `.gates/rules.yaml` and install PyYAML.

**17. A check is broken and blocks everything. What now?**
That is intentional: a broken gate must not look like an open one. Run
`gates validate`, fix the rule, and record what happened in the review queue.

**18. Can one action match several rules, and one rule several actions?**
Yes. `applies_to` is a list and accepts patterns such as `delete-*` or `*`.

**19. Is this production-ready?**
Version 0.1.0 is early. It is small and tested, but formats may change before
1.0. Read [SUPPORT.md](SUPPORT.md) for what support to expect.

**20. Who made it and why?**
See the Story section in the [README](README.md#story).
