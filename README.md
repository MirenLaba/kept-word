# KeptWord

**Your AI assistant can quote your rules - and still breaks them, forgets them
after the conversation is compacted, and says "done" without proof.**

*KeptWord - house rules the computer checks for your AI assistant: gates before
risky actions, proof before every "done".*

Guardrails for Claude Code, Codex and any agent that reads `AGENTS.md` - for
people and teams who run e-mail, documents, files and people's data with AI,
**without programming**. You write your rules in plain language, each one
growing out of a mistake that really happened (its `why`). It grew out of a
working system that the MiREN Institute of Living Education has used every day
since September 2026; this open version was written anew in December 2026. It is
a practical tool for human authorship and control in work with AI.

[Українською](README.uk.md) · **[Set up in 10 minutes](docs/SETUP.md)** · [For AI agents: AGENTS.md](AGENTS.md) · [Permissions recipe](docs/PERMISSIONS.md) · [Specification](docs/SPEC.md) · [FAQ](FAQ.md) · [Claude Code](integrations/claude-code/README.md) · [Codex / AGENTS.md](integrations/codex/README.md) · [Examples](examples/)

![A gate stops a newsletter: an unsubscribed address and an unfilled name](docs/media/1_gate.gif)

## Is this your problem?

| What people say | What KeptWord does |
|---|---|
| "Claude ignores my CLAUDE.md", "Codex ignores AGENTS.md" | the rule becomes a check that runs before the action |
| "It forgets my instructions after compaction" | a snapshot before, and no gated action until the files are re-read ([demo](docs/media/2_compaction.gif)) |
| "It said done, but nothing was done" | "done" needs a file or a command as evidence ([demo](docs/media/3_done_with_proof.gif)) |
| "I click Allow all day" | routine runs on its own, risky actions go through a gate |
| "I correct it, it agrees, and does it again" | each stop is queued until the rule or the system is improved |

It also works for office work: mailings, documents, spreadsheets, people's data.

## What's inside: one solution in five parts

1. **Gates before the action, each with its "why".** *The agent knows the rule
   and breaks it anyway* - so before the action the computer checks the rule:
   `kept-word before send-mailing` runs every rule for that action, a failed
   `stop` returns exit code 2 and the action does not happen, and the reason
   the rule exists is shown every time.
2. **Snapshot before compaction, mandatory reconciliation after.** *A long
   conversation is summarised and the detail that mattered is gone* - so
   `kept-word snapshot` saves the owner's last instructions word for word, open
   stops, recent gate runs and the files you choose, and every gate stays
   closed until someone runs `kept-word reconcile --note "..."`.
3. **"Done" only with evidence; the owner's words kept verbatim.** *The agent
   reports success after the first step, and nobody can tell which instruction
   it followed* - so `kept-word check-finish` accepts "done" only with an
   evidence file or a command that succeeds, linked to an instruction recorded
   word for word with `kept-word log-instruction`.
4. **A permissions recipe: routine runs on its own, risky goes through
   gates.** *You either click "allow" all day or stop reading what you allow* -
   so [docs/PERMISSIONS.md](docs/PERMISSIONS.md) shows how to let the agent do
   routine work without asking, and route every action with real-world effect
   through a gate, for Claude Code and for Codex / `AGENTS.md`.
5. **A stop queue: not worked around, refined.** *When a check fails, the
   quickest path is to skip it "just this once"* - so every stop and every
   override goes to `.keptword/blocks.jsonl`, and an entry is closed only by
   describing how the rules or the system were improved. The rule is refined,
   not removed.

A rule written as prose is advice. KeptWord makes it a **gate**: a check that
runs *before* the action and refuses to let a `stop` rule be broken.

Everything is plain files in `.keptword/` inside your project: JSON rules, JSONL
logs, Markdown snapshots. Python 3.9+, no required dependencies (PyYAML only if
you prefer YAML rules).

## Quick start (5 minutes)

Not a programmer? Follow **[docs/SETUP.md](docs/SETUP.md)** instead: you
describe three things that went wrong, your AI assistant does the rest by
following [AGENTS.md](AGENTS.md). Or try the ready example
[`examples/mass-mailing-no-code`](examples/mass-mailing-no-code) in 2 minutes.

```bash
# 1. Install (from this folder)
pip install -e .            # gives you the `kept-word` command
# or, without installing:   python -m keptword ...

# 2. Create a rules file in your project
cd <YOUR_PROJECT>
kept-word init                  # creates .keptword/rules.json with one starter rule

# 3. Write your first rule: open .keptword/rules.json and replace the <YOUR_...> placeholders
kept-word validate

# 4. Run the gate before the action
kept-word before send-mailing
echo $?                     # 0 = go, 2 = blocked
```

A rule looks like this:

```json
{
  "id": "MAIL-01",
  "severity": "stop",
  "applies_to": ["send-mailing"],
  "check": { "type": "file_exists", "path": "mailing/approved/{campaign}.ok" },
  "why": "A draft campaign was once sent before the text was approved.",
  "text": "Send only a campaign whose text the owner approved."
}
```

```bash
kept-word before send-mailing --param campaign=spring
```

```
gate: before send-mailing
  [STOP] MAIL-01: Send only a campaign whose text the owner approved.
         check: not found: mailing/approved/spring.ok
         why:   A draft campaign was once sent before the text was approved.
RESULT: BLOCKED - do not proceed. The stop is queued for review (kept-word blocks list).
```

## Check types

| Type | Fields | Passes when |
|---|---|---|
| `file_exists` | `path` (glob allowed) | the file exists |
| `file_fresh` | `path`, `max_age_hours` | the newest matching file is younger than the limit |
| `command_exit_zero` | `command` (a list; a string goes through the shell), `timeout_seconds` | the command exits with 0 |
| `regex_absent` | `path` or `value`; `pattern` (one or a list); `flags`; `scope` (`line`/`text`); `extract` (`raw`/`html`/`docx`/`auto`); `only_if`; `missing_ok` | no pattern matches the (visible) text |
| `python` | `callable` (`file.py:function`, relative to `.keptword/`) | the function returns `True` or `(True, "detail")` |
| *(no check)* | | always - a reminder shown every time |

Any check can add `"negate": true` to turn its answer around; a check that could
not run stays failed. `{name}` in a check is filled from
`--param name=value`; `{today}`, `{yesterday}`, `{now}` (with an optional
format, `{today:%d.%m.%Y}`) are built in; a missing parameter fails the check.
A broken check fails closed. The exact behaviour of every field is in
[docs/SPEC.md](docs/SPEC.md); the structure is
[schema/rules.schema.json](schema/rules.schema.json).

Severities: `stop` blocks the action, `warn` is shown but does not block,
`info` is shown as information.

## Commands

| Command | Purpose |
|---|---|
| `kept-word init` / `kept-word validate [--strict] [--json]` | create / check the rules file against the schema |
| `kept-word doctor` | check the whole setup and say in plain words what to fix |
| `kept-word before <action> [--param k=v] [--override REASON] [--json] [--dry-run]` | run the gate (`--dry-run` records nothing) |
| `kept-word hook-test --tool T --input JSON` | show which gate an agent's tool call would trigger |
| `kept-word schema` | print the JSON Schema of the rules file |
| `kept-word check-finish --task T --evidence FILE --evidence-cmd CMD --instruction ID\|latest` | allow "done" only with evidence |
| `kept-word log-instruction "<exact text>"` (or `-` for stdin) | record the owner's instruction word for word |
| `kept-word instructions [--last N]` | show recorded instructions |
| `kept-word snapshot [--reason R]` / `kept-word reconcile --note N` | before / after compaction |
| `kept-word blocks list [--all]` / `close ID --how "..."` / `add` | the review queue |
| `kept-word status` | what is open right now |
| `kept-word hook <event>` | entry point for Claude Code hooks |

Exit codes: `0` pass, `2` blocked, `1` configuration or internal error.
**Treat every non-zero exit as "do not proceed".**

## Settings

Optional `"settings"` in the rules file:

| Key | Default | Meaning |
|---|---|---|
| `allow_override` | `false` | whether `--override` may pass a failed stop once (always queued for review) |
| `hook_map` | `[]` | which agent tool calls trigger which gate (see the integration guide) |
| `stop_requires_logged_instruction` | `false` | the Stop hook refuses to end a turn while the owner's last message is not recorded |
| `snapshot_include` | `[]` | files whose beginning is copied into each snapshot |
| `reconcile_checklist` | `[]` | your own items to verify after compaction |

## Use with an agent

- **Claude Code:** add the hooks from
  [`integrations/claude-code/settings.example.json`](integrations/claude-code/settings.example.json).
  Gates then run automatically before mapped tool calls, before compaction,
  at session start and at the end of each turn.
- **Codex and any agent that reads `AGENTS.md`:** add the block from
  [`integrations/codex/AGENTS.snippet.md`](integrations/codex/AGENTS.snippet.md)
  to your project's `AGENTS.md` and run risky actions through the
  [`gated`](integrations/codex/gated.sh) wrapper. See
  [integrations/codex](integrations/codex/README.md).
- **Any other agent or script:** call `kept-word before <action>` from the wrapper
  that performs the action, and stop on exit code 2. See the
  [integration guide](integrations/claude-code/README.md#any-other-agent).
- **Which actions to allow without asking:** [docs/PERMISSIONS.md](docs/PERMISSIONS.md).

## Examples

- [`examples/mass-mailing-no-code`](examples/mass-mailing-no-code) - **runs as it is**, for non-programmers: before a newsletter, a fresh unsubscribe list, nobody unsubscribed among recipients, the provider's daily limit, no `[name]` left in the letter.
- [`examples/send-mailing`](examples/send-mailing) - approval flag, fresh recipient list, no placeholders, provider limit.
- [`examples/delete-files`](examples/delete-files) - fresh backup, protected folders (custom python check), queued overrides.
- [`examples/production-config`](examples/production-config) - tests before change, rollback plan, no secrets, finish gate.

## Fails closed

When KeptWord cannot decide, the action does not happen: a broken rules
file, an action name that no rule mentions, a missing parameter, an unreadable
document, a crashing check, a command that cannot start, unreadable hook input
or an internal error in the PreToolUse hook - all of them stop the action
instead of letting it through. The intended exception is a project that has no
rules file at all (it has not opted in). A gate can only stop what is routed
through it: how to close the side doors is in
[docs/PERMISSIONS.md](docs/PERMISSIONS.md). The full list is in [SPEC section 11](docs/SPEC.md#11-behaviour-on-errors-fail-closed)
and the cases are covered by tests, see [`tests/test_fail_closed.py`](tests/test_fail_closed.py).

## Story

This tool comes from a working system, not from a lab. The Institute has used
that system every day since September 2026; this open version was written anew in
December 2026.

Its author, **Iryna Laba (Miren)**, is a psychologist, writer, researcher and
system architect. She founded the **MiREN Institute of Living Education** in
Ukraine and runs it every day inside a system she designed and built together
with AI agents. She practises non-programmer agentic engineering: she directs
the agents in plain language and by voice, and the agents write the code under
her architecture and control.

In such a system, quality cannot rest on reading code. It rests on the
coherence of the whole: rules, gates and checks, one source of truth, memory
and decision logs kept in her own files. The same failures kept coming back -
a rule the agent could quote but broke, details lost after compaction, "done"
without a result. Each failure became a gate. This repository is a general
version of that idea, so that anyone can apply it to their own needs.

## Status

Version 0.3.0 - early. The file formats may still change before 1.0. See
[CHANGELOG.md](CHANGELOG.md).

## Contributing, support, security

- [CONTRIBUTING.md](CONTRIBUTING.md) - how to propose changes and new check types.
- [SUPPORT.md](SUPPORT.md) - what support to expect (honestly: best effort).
- [SECURITY.md](SECURITY.md) - how to report a vulnerability.
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) - Contributor Covenant 2.1.

## License

Apache License 2.0 - see [LICENSE](LICENSE) and [NOTICE](NOTICE).
