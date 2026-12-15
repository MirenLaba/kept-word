# FAQ

[Українською](FAQ.uk.md)

**1. What is KeptWord in one sentence?**
A small command-line tool that runs your rules as checks *before* an AI agent
acts, and refuses the action when a `stop` rule fails.

**2. Why not just write the rules in the system prompt?**
Do that too. But a prompt is advice: in a long task the agent can know a rule
and still skip it. A gate is a check that runs whether or not the agent
remembers it, especially when it is called from a hook or from the script that
performs the action.

**3. Does it work only with Claude Code?**
No. The core is a CLI: any agent, script or CI job can call
`kept-word before <action>` and stop on exit code 2. Claude Code hooks are one
ready-made integration.

**4. What do I need to install?**
Python 3.9 or newer. No other dependencies. PyYAML only if you want YAML rules.

**5. Can the agent simply skip the gate?**
If you rely on the agent calling the CLI itself - yes, it can forget. That is why
the recommended setups call the gate from outside the agent: a Claude Code
`PreToolUse` hook, or the wrapper script that does the real action.

**6. Can the agent override a stop?**
Not by default. If you set `allow_override` to `true`, anyone who runs the gate -
the agent too - can pass a stop once with a written reason, and every override
goes to the review queue. For irreversible actions leave it `false`.

**7. Why does every rule need a `why`?**
A rule without its reason gets deleted the first time it is inconvenient. The
reason is shown every time the rule stops something, so the person (or agent)
understands what it protects.

**8. What is the difference between `stop`, `warn` and `info`?**
`stop` blocks the action. `warn` is shown but does not block. `info` is shown as
information. A rule without a check is a reminder: it never fails.

**9. What is the review queue for?**
A stop means the rules did not foresee something. Instead of being worked
around, it is recorded in `.keptword/blocks.jsonl`. It can be closed only by
describing how the rules or the system were improved, so the rule gets more
precise instead of weaker.

**10. What happens when the conversation is compacted?**
The `PreCompact` hook saves a snapshot (owner's last instructions word for word,
open stops, recent gate runs, your chosen files) and closes all gates. After
compaction, `SessionStart` shows the snapshot to the agent. Gates reopen only
after `kept-word reconcile --note "..."`.

**11. Why "word for word" instructions?**
Summaries drift. When a task is finished, it should be possible to see the exact
words of the person who asked for it. `kept-word log-instruction` stores the text
unchanged, and `check-finish` links the result to it.

**12. What counts as evidence for `check-finish`?**
A non-empty file (`--evidence`) or a command that exits with 0
(`--evidence-cmd`), for example a test run or a health check. You can add your
own rules for the special action `finish`.

**13. Where is the data stored? Is anything sent anywhere?**
Only in `.keptword/` in your project, as plain JSON, JSONL and Markdown. The tool
makes no network calls. Commands you put in your own checks may, of course.

**14. Is it safe to run `command_exit_zero` and `python` checks?**
They run code you wrote, with your permissions. Treat a rules file like a
script: do not use rules files from sources you do not trust.

**15. Should I commit `.keptword/` to version control?**
Commit `rules.json` and your custom checks. The logs (`journal.jsonl`,
`blocks.jsonl`, `instructions.jsonl`, `snapshots/`) may contain private text;
decide per project, and keep them out of public repositories.

**16. Can I use YAML instead of JSON?**
Yes: name the file `.keptword/rules.yaml` and install PyYAML.

**17. A check is broken and blocks everything. What now?**
That is intentional: a broken gate must not look like an open one. Run
`kept-word validate`, fix the rule, and record what happened in the review queue.

**18. Can one action match several rules, and one rule several actions?**
Yes. `applies_to` is a list and accepts patterns such as `delete-*` or `*`.

**19. Is this production-ready?**
Version 0.3.0 is early. It is small and tested, but formats may change before
1.0. Read [SUPPORT.md](SUPPORT.md) for what support to expect.

**20. Who made it and why?**
See the Story section in the [README](README.md#story).

**21. How is this different from other AI guardrail tools?**
Most guardrail tools protect the code of programmers who work with AI
agents: tests, git operations, secrets, risky shell commands. KeptWord is for
operational work and for the authorship of the person in charge, often
someone who does not program: messages to people, documents, data about
people, files, publications. Its rules come from your own incidents (each
with a `why`), a stop goes to a review queue instead of being retried, the
owner's words are kept verbatim, "done" needs evidence and compaction is
guarded. It can run next to a code guardrail: one keeps your repository
safe, the other keeps your work and your authorship in your hands.

**22. What happens when KeptWord itself breaks?**
It stops the action. A broken rules file, an unknown action name, a missing
parameter, an unreadable document, a crashing check or an internal error in the
PreToolUse hook all block instead of letting the action through. The full list is in
[SPEC section 11](docs/SPEC.md#11-behaviour-on-errors-fail-closed), with the
tests that cover it.

**23. Can I see your own rules?**
No. Our rules are our incidents: they name our people, files, templates and
prices, and many contain private data. They would also not fit your work - a
rule about someone else's price formula only stops you for no reason. What we
share is the method: every mistake becomes a gate with its reason, every stop
improves the system. [docs/SETUP.md](docs/SETUP.md#what-we-do-not-publish-and-how-to-build-your-own)
shows how to collect your own rules in one week of normal work.

**24. Can I use this without your system or the AI Autonomy Standard?**
Yes. KeptWord works on its own, with any agent. If you use the standard,
KeptWord gives you evidence for its human-authorship and safety questions:
a verbatim log of instructions, a journal of gates, a review queue of stops.

## Why doesn't it work for me? (11 common causes)

Start with `kept-word doctor`: it checks most of these and says what to fix.

| # | Symptom | Cause | What to do |
|---|---|---|---|
| 1 | Everything passes, nothing is ever checked | Example placeholders `<YOUR_...>` are still in the rules, or every rule is a reminder or `warn` | `kept-word validate --strict`; give each important rule `severity: stop` and a real check |
| 2 | The agent did the action and no gate ran | Nothing calls the gate: no hook, no wrapper, only an instruction the agent forgot | Call `kept-word before` from the script that performs the action, or enable hooks (Claude Code); check with `kept-word doctor` |
| 3 | Hooks are on, but this command is not gated | The `hook_map` pattern does not match the real command (other script name, other tool name - `Bash` or `PowerShell`) | `kept-word hook-test --tool Bash --input '{"command": "<the real command>"}'` and adjust `pattern` / `tool` |
| 4 | "no rules file" although you created one | The hook runs in another folder than your project | Set `KEPTWORD_ROOT` (or `--root`); `kept-word status` prints the root it uses |
| 5 | Hook fails with "command not found" | `kept-word` is not on the PATH of the agent's environment | Use `python -m keptword hook ...` with the full path to the Python you installed it into |
| 6 | Every run blocks: "parameter {x} not given" | The rule uses `{x}` and the caller does not pass `--param x=...` | Pass the parameter, or use a separate action for inputs that are sometimes absent (e.g. one `send-attachment` per file) |
| 7 | "not found" for a file that exists | Paths in checks are relative to the **project root**; `python` callables to the **rules folder** | Use paths from the project root, or absolute paths |
| 8 | A text rule misses obvious mistakes or stops on markup | It searches raw HTML or a binary Word file, or the phrase is split across lines, or the case differs | `"extract": "html"` / `"docx"` / `"auto"`, `"scope": "text"`, `"flags": "i"` |
| 9 | A rule never stops anything | Its check cannot fail (wrong path with `missing_ok`, inverted `negate`, regex that never matches) | Try it on a known bad example: `kept-word before <action> --dry-run` must say BLOCKED |
| 10 | Suddenly everything is blocked | A snapshot was taken before compaction and waits for reconciliation, or the rules file became invalid | `kept-word status`; read `.keptword/snapshots/latest.md` and run `kept-word reconcile --note "..."`, or `kept-word validate` |
| 11 | "GATES-UNKNOWN-ACTION" | No rule names this action: a typo, or only a rule for `*` | Use the same name in the call, in `hook_map` and in `applies_to`; a rule without a check is enough to name an action |

Also common on Windows: in JSON a backslash must be doubled (`"C:\\work\\file.txt"`),
or simply use forward slashes (`C:/work/file.txt`).
