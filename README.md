# agent-gates

**Turn the rules you give an AI agent into gates it must pass before acting.**

For people and teams who run real work with AI agents **without being
programmers**: e-mail and newsletters, documents and contracts, people's data,
files, publications. You write your rules in plain language, each one growing
out of a mistake that really happened (its `why`). Before the agent acts, the
computer checks the rule; a failed stop is not worked around - it goes to a
review queue and the system is improved. The owner's instructions are kept
word for word, so every "done" can be traced to who asked for what. It is a
practical tool for the human authorship and control that the
[AI Autonomy Standard](<STANDARD_URL>) measures.

[Українською](README.uk.md) · **[Set up in 10 minutes](docs/SETUP.md)** · [For AI agents: AGENTS.md](AGENTS.md) · [Specification](docs/SPEC.md) · [FAQ](FAQ.md) · [Claude Code](integrations/claude-code/README.md) · [Examples](examples/)

> Working name. The final name of the project is not decided yet.

## The problem

If you work with AI agents every day, you have probably seen this:

1. **The agent knows the rule and breaks it anyway.** The rule is written in a
   prompt or a notes file. The agent can quote it. Then, in the middle of a
   long task, it sends the mailing, deletes the folder or edits the production
   config without the check the rule asked for.
2. **Context is lost when the conversation is compacted.** A long session gets
   summarised, and the agent continues from a summary that dropped exactly the
   detail that mattered: what was already sent, what the owner said not to do.
3. **"Done" without evidence.** The agent reports a task as finished because it
   ran the first step, not because the result exists. Nobody can later tell
   which instruction it was following.
4. **A stop gets worked around.** When a check fails, the quickest path is to
   skip it "just this once". The rule is quietly weakened and the same failure
   comes back.

A rule written as prose is advice. agent-gates makes it a **gate**: a check that
runs *before* the action and refuses to let a `stop` rule be broken.

## How it works

- **Rules as gates.** Each rule has an id, a severity (`stop`, `warn`, `info`),
  the actions it applies to, a machine check, the *reason it exists*, and the
  text of the rule. `gates before send-mailing` runs every rule for that action.
  A failed `stop` returns exit code 2: the action does not happen.
- **Snapshot before compaction, reconciliation after.** `gates snapshot` saves
  the owner's last instructions (word for word), open stops, recent gate runs
  and the files you choose. Until someone runs `gates reconcile --note "..."`,
  every gate stays closed.
- **Finish only with evidence.** `gates check-finish` accepts "done" only with
  an evidence file or a command that succeeds, linked to an owner instruction
  recorded word for word with `gates log-instruction`.
- **Stops go to a review queue.** Every stop and every override is written to
  `.gates/blocks.jsonl`. An entry can be closed only by describing how the rules
  or the system were improved. The rule is refined, not removed.

Everything is plain files in `.gates/` inside your project: JSON rules, JSONL
logs, Markdown snapshots. Python 3.9+, no required dependencies (PyYAML only if
you prefer YAML rules).

## Quick start (5 minutes)

Not a programmer? Follow **[docs/SETUP.md](docs/SETUP.md)** instead: you
describe three things that went wrong, your AI assistant does the rest by
following [AGENTS.md](AGENTS.md). Or try the ready example
[`examples/mass-mailing-no-code`](examples/mass-mailing-no-code) in 2 minutes.

```bash
# 1. Install (from this folder)
pip install -e .            # gives you the `gates` command
# or, without installing:   python -m agent_gates ...

# 2. Create a rules file in your project
cd <YOUR_PROJECT>
gates init                  # creates .gates/rules.json with one starter rule

# 3. Write your first rule: open .gates/rules.json and replace the <YOUR_...> placeholders
gates validate

# 4. Run the gate before the action
gates before send-mailing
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
gates before send-mailing --param campaign=spring
```

```
gate: before send-mailing
  [STOP] MAIL-01: Send only a campaign whose text the owner approved.
         check: not found: mailing/approved/spring.ok
         why:   A draft campaign was once sent before the text was approved.
RESULT: BLOCKED - do not proceed. The stop is queued for review (gates blocks list).
```

## Check types

| Type | Fields | Passes when |
|---|---|---|
| `file_exists` | `path` (glob allowed) | the file exists |
| `file_fresh` | `path`, `max_age_hours` | the newest matching file is younger than the limit |
| `command_exit_zero` | `command` (string or list), `timeout_seconds` | the command exits with 0 |
| `regex_absent` | `path` or `value`; `pattern` (one or a list); `flags`; `scope` (`line`/`text`); `extract` (`raw`/`html`/`docx`/`auto`); `only_if`; `missing_ok` | no pattern matches the (visible) text |
| `python` | `callable` (`file.py:function`, relative to `.gates/`) | the function returns `True` or `(True, "detail")` |
| *(no check)* | | always - a reminder shown every time |

Any check can add `"negate": true`. `{name}` in a check is filled from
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
| `gates init` / `gates validate [--strict] [--json]` | create / check the rules file against the schema |
| `gates doctor` | check the whole setup and say in plain words what to fix |
| `gates before <action> [--param k=v] [--override REASON] [--json] [--dry-run]` | run the gate (`--dry-run` records nothing) |
| `gates hook-test --tool T --input JSON` | show which gate an agent's tool call would trigger |
| `gates schema` | print the JSON Schema of the rules file |
| `gates check-finish --task T --evidence FILE --evidence-cmd CMD --instruction ID\|latest` | allow "done" only with evidence |
| `gates log-instruction "<exact text>"` (or `-` for stdin) | record the owner's instruction word for word |
| `gates instructions [--last N]` | show recorded instructions |
| `gates snapshot [--reason R]` / `gates reconcile --note N` | before / after compaction |
| `gates blocks list [--all]` / `close ID --how "..."` / `add` | the review queue |
| `gates status` | what is open right now |
| `gates hook <event>` | entry point for Claude Code hooks |

Exit codes: `0` pass, `2` blocked, `1` configuration or internal error.
**Treat every non-zero exit as "do not proceed".**

## Settings

Optional `"settings"` in the rules file:

| Key | Default | Meaning |
|---|---|---|
| `allow_override` | `true` | whether `--override` may pass a failed stop once (always queued for review) |
| `hook_map` | `[]` | which agent tool calls trigger which gate (see the integration guide) |
| `stop_requires_logged_instruction` | `false` | the Stop hook refuses to end a turn while the owner's last message is not recorded |
| `snapshot_include` | `[]` | files whose beginning is copied into each snapshot |
| `reconcile_checklist` | `[]` | your own items to verify after compaction |

## Use with an agent

- **Claude Code:** add the hooks from
  [`integrations/claude-code/settings.example.json`](integrations/claude-code/settings.example.json).
  Gates then run automatically before mapped tool calls, before compaction,
  at session start and at the end of each turn.
- **Any other agent or script:** call `gates before <action>` from the wrapper
  that performs the action, and stop on exit code 2. See the
  [integration guide](integrations/claude-code/README.md#any-other-agent).

## Examples

- [`examples/mass-mailing-no-code`](examples/mass-mailing-no-code) - **runs as it is**, for non-programmers: before a newsletter, a fresh unsubscribe list, nobody unsubscribed among recipients, the provider's daily limit, no `[name]` left in the letter.
- [`examples/send-mailing`](examples/send-mailing) - approval flag, fresh recipient list, no placeholders, provider limit.
- [`examples/delete-files`](examples/delete-files) - fresh backup, protected folders (custom python check), queued overrides.
- [`examples/production-config`](examples/production-config) - tests before change, rollback plan, no secrets, finish gate.

## Fails closed

When agent-gates cannot decide, the action does not happen: a broken rules
file, a missing parameter, an unreadable document, a crashing check, a command
that cannot start, unreadable hook input or an internal error in the
PreToolUse hook - all of them stop the action instead of letting it through.
The only open case is a project that has no rules file at all (it has not
opted in). The full list is in [SPEC section 11](docs/SPEC.md#11-behaviour-on-errors-fail-closed)
and every case is a test in [`tests/test_fail_closed.py`](tests/test_fail_closed.py).

## How this differs from other agent guardrails

There are good tools that put guardrails around AI **coding** agents - for
example agent-guardrails, agent-guard, AgentTrail Guard, agentic-os, and
commercial application-security platforms. As far as their public
descriptions go, they focus on code: tests, git operations, secrets, risky
shell commands. That is important work, and agent-gates can run next to them.

agent-gates aims at a different job:

| | Code-safety guardrails | agent-gates |
|---|---|---|
| Main users | developers | people and teams running operations with AI, often without programming |
| What is protected | the codebase, the repository, credentials | actions with real-world effect: messages to people, documents, data about people, files, publications |
| Where rules come from | security policies, best practice | the owner's own incidents, each with its `why` in plain words |
| After a stop | fix and retry | the stop is queued; it is closed only by describing how the system was improved |
| Owner's words | - | recorded word for word; "done" must link to an instruction and evidence |
| Context compaction | - | snapshot before, gates closed until reconciled after |

Use a code guardrail to keep your repository safe, and agent-gates to keep
your operations and your authorship in your hands. Before relying on any of
these tools, check how it behaves when its own configuration is broken.

## Story

This tool comes from a working system, not from a lab.

Its author, **Iryna Laba (Miren)**, is a psychologist, writer, researcher and
systems architect. She founded the **MiREN Institute of Living Education** in
Ukraine and runs it every day inside a system she designed and built together
with AI agents - without knowing how to program. She directs the agents in
plain language and by voice; the agents write the code under her architecture
and control.

In such a system, quality cannot rest on reading code. It rests on the
coherence of the whole: rules, gates and checks, one source of truth, memory
and decision logs kept in her own files. The same failures kept coming back -
a rule the agent could quote but broke, details lost after compaction, "done"
without a result. Each failure became a gate. This repository is a general,
rewritten version of that idea, so that anyone can use it with their own rules.

It is part of a wider effort towards an open standard for measuring the
autonomy, independence, self-sufficiency, safety and human authorship of work
done with AI: `<STANDARD_URL>`.

## Status

Version 0.2.0 - early. The file formats may still change before 1.0. See
[CHANGELOG.md](CHANGELOG.md).

## Contributing, support, security

- [CONTRIBUTING.md](CONTRIBUTING.md) - how to propose changes and new check types.
- [SUPPORT.md](SUPPORT.md) - what support to expect (honestly: best effort).
- [SECURITY.md](SECURITY.md) - how to report a vulnerability.
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) - Contributor Covenant 2.1.

## License

Apache License 2.0 - see [LICENSE](LICENSE) and [NOTICE](NOTICE).
