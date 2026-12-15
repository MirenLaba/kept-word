# KeptWord specification

Version of this document: for KeptWord **0.3.0**, rules **format 1**.
Audience: AI agents and programmers who install, configure, extend or embed
KeptWord. People who just want to set it up should read
[SETUP.md](SETUP.md) instead.

The key words MUST, MUST NOT, SHOULD and MAY are used as in RFC 2119.

Contents:
[1. Principles](#1-principles) ·
[2. Files](#2-files-and-where-they-live) ·
[3. Rules file](#3-rules-file-format-1) ·
[4. Placeholders](#4-placeholders) ·
[5. Check types](#5-check-types) ·
[6. Evaluation](#6-how-a-gate-is-evaluated) ·
[7. CLI and exit codes](#7-command-line-and-exit-codes) ·
[8. JSON output](#8-json-output-of-kept-word-before---json) ·
[9. Logs (JSONL)](#9-log-formats) ·
[10. Hooks](#10-hook-contracts-claude-code) ·
[11. Errors](#11-behaviour-on-errors-fail-closed) ·
[12. Versioning](#12-versioning)

## 1. Principles

1. **Fail closed.** When a gate cannot decide, the action does not happen.
   Section 11 lists every case.
2. **Every rule carries its reason** (`why`), shown on every stop.
3. **A stop is reviewed, not bypassed.** Stops and overrides are queued in
   `blocks.jsonl`; an entry is closed only with a description of how the rules
   or the system were improved.
4. **Plain local files.** No network calls, no telemetry, no required
   dependencies (Python 3.9+ standard library; PyYAML optional).

## 2. Files and where they live

The **project root** is, in order of precedence: `--root`, `$KEPTWORD_ROOT`,
`$CLAUDE_PROJECT_DIR`, the current directory. Everything lives in
`<root>/.keptword/`:

| Path | Written by | Content |
|---|---|---|
| `rules.json` (or `rules.yaml` / `rules.yml`) | you | rules and settings (section 3) |
| `checks/*.py` | you | your own `python` checks (convention, any path works) |
| `journal.jsonl` | KeptWord, append-only | one line per gate run and per state change (9.1) |
| `blocks.jsonl` | KeptWord | the review queue (9.2) |
| `instructions.jsonl` | KeptWord | owner instructions, word for word (9.3) |
| `state.json` | KeptWord | flags, e.g. a snapshot waiting for reconciliation (9.4) |
| `.lock` | KeptWord | empty; held while a process writes, so parallel runs do not lose entries |
| `snapshots/SNAPSHOT-<stamp>.md`, `snapshots/latest.md` | KeptWord | snapshots before compaction (9.5) |

If several rule files exist, the first of `rules.json`, `rules.yaml`,
`rules.yml` is used. Relative paths inside checks are resolved against the
**project root**; `python` callables against the **folder of the rules file**.
The rules file is UTF-8, with or without a byte order mark.

## 3. Rules file (format 1)

The structure is defined by [`schema/rules.schema.json`](../schema/rules.schema.json)
(JSON Schema 2020-12). `kept-word schema` prints it; `kept-word validate` applies it.
Editors that understand JSON Schema can use it via
`"$schema": "<path-or-url-to>/rules.schema.json"`.

```json
{
  "format": 1,
  "settings": { "allow_override": false },
  "rules": [
    {
      "id": "MAIL-01",
      "severity": "stop",
      "applies_to": ["send-mailing"],
      "check": { "type": "file_exists", "path": "mailing/approved/{campaign}.ok" },
      "why": "A draft campaign was once sent before the owner approved the text.",
      "text": "Send only a campaign whose text the owner approved."
    }
  ]
}
```

### 3.1 Top level

| Key | Type | Required | Meaning |
|---|---|---|---|
| `format` | integer, `1` | no (default 1) | version of this format (section 12) |
| `settings` | object | no | section 3.3 |
| `rules` | array of rule | yes | may be empty |
| `$schema` | string | no | ignored; for editors |

Unknown top-level keys are an error.

### 3.2 Rule

| Key | Type | Required | Meaning |
|---|---|---|---|
| `id` | string, `^[A-Za-z0-9][A-Za-z0-9._-]*$` | yes | unique in the file |
| `severity` | `stop` \| `warn` \| `info` | yes | only a failed `stop` blocks |
| `applies_to` | non-empty array of non-empty strings | yes | action names; shell-style patterns (`*`, `?`, `[...]`, `fnmatch`, case-sensitive) |
| `check` | object | no | section 5. Without `check` the rule is a **reminder**: it is shown and never fails |
| `why` | non-empty string | yes | what went wrong once, so the rule exists |
| `text` | non-empty string | yes | what must be done |
| `x-*` | anything | no | your own annotations (owner, date, link); ignored |

Any other key is an error (a typo such as `severty` must not be silently ignored).

### 3.3 Settings

| Key | Type | Default | Meaning |
|---|---|---|---|
| `allow_override` | boolean | `false` | whether `--override REASON` may pass failed stops once |
| `stop_requires_logged_instruction` | boolean | `false` | the `stop` hook refuses to end a turn while the owner's last message is not in `instructions.jsonl` |
| `hook_map` | array | `[]` | which tool calls trigger which action (10.3) |
| `snapshot_include` | array of strings | `[]` | files whose first 60 lines are copied into each snapshot |
| `reconcile_checklist` | array of strings | `[]` | extra items in the snapshot's checklist |
| `snapshot_instructions` | integer ≥ 0 | `10` | how many recent instructions a snapshot contains |
| `snapshot_journal` | integer ≥ 0 | `15` | how many recent journal lines a snapshot contains |
| `x-*` | anything | | ignored |

### 3.4 Validation

`kept-word validate` runs two layers and reports every problem with the rule id
and the field, e.g. `rule MAIL-01: check: missing required 'max_age_hours'`.

1. The JSON Schema.
2. Checks a schema cannot express: duplicate ids; regular expressions
   (`pattern`, `only_if`, `hook_map.tool`, `hook_map.pattern`) that do not
   compile (placeholders are replaced by `x` before compiling).

**Warnings** (valid, but almost certainly not intended; fatal only with
`--strict`): example placeholders `<YOUR_...>` left in the file; no rule is a
`stop` with a check; a `hook_map` action that no rule names (every such call
will be blocked).

A file that fails validation is never used: every command that needs the
rules exits with 1, and the PreToolUse hook blocks (section 11).

## 4. Placeholders

Any string field of a check MAY contain placeholders, filled at run time:

| Placeholder | Value |
|---|---|
| `{name}` | `--param name=value` (or, from a hook, the tool input; 10.3) |
| `{action}` | the action being gated |
| `{root}` | the absolute project root |
| `{today}`, `{yesterday}` | local date, `YYYY-MM-DD` |
| `{now}` | local time, `YYYY-MM-DDTHH:MM:SS` |
| `{today:%d.%m.%Y}` | any date placeholder with a Python `strftime` format |

A placeholder is `{` + identifier (`[A-Za-z_][A-Za-z0-9_]*`) + optional
`:format` + `}`. Other braces (regex quantifiers `{2,3}`, JSON) are left as
they are. A parameter with the same name as a date placeholder wins.
To match a literal `{word}` in a regular expression, write `\{word\}`.

**A placeholder without a value fails the check** with
`parameter {name} not given (use --param name=...)`. A gate never guesses.

In a `path`, only the rule's own `*`, `?` and `[...]` form a pattern; the same signs
inside a filled value are literal, so `--param campaign=*` does not match every file.

`command_exit_zero` with `"literal": true` is not filled at all. When its
`command` is a **string**, a value given by the caller (`--param`, tool input,
the action name) may contain only letters, digits and `_ @ + = : , . / -` (on
Windows also `\`); with anything else - a space, a quote, `;`, `&`, `$` - the
check fails, because a shell would interpret it. Use the list form for such values.

## 5. Check types

Every check returns *passed* or *failed* plus a one-line `detail` shown to the
person or agent. Every check MAY set `"negate": true`: the answer is inverted
and `detail` is prefixed with `negated: `. Only an answer is inverted: a check
that **could not be carried out** (nothing to inspect, an unreadable file, a
command that did not start or timed out, a `python` check that raised or gave no
answer, a missing parameter) fails with and without `negate`. Keys starting with `x-` are ignored.

### 5.1 `file_exists`

| Field | Required | Meaning |
|---|---|---|
| `path` | yes | file or folder; glob allowed (`*`, `?`, `[...]`, `**` recursive) |

Passes when at least one match exists.

### 5.2 `file_fresh`

| Field | Required | Meaning |
|---|---|---|
| `path` | yes | as above |
| `max_age_hours` | yes, number > 0 | |

Passes when the **newest** match was modified at most `max_age_hours` ago.
Fails when nothing matches.

### 5.3 `command_exit_zero`

| Field | Required | Meaning |
|---|---|---|
| `command` | yes | array of strings (run directly, recommended) or string (run through the shell, see section 4) |
| `timeout_seconds` | no, default 60 | the command and the processes it started are killed after this time and the check fails |
| `literal` | no, default false | do not fill placeholders |

Runs in the project root with your permissions. Passes on exit code 0.
`detail` contains the last line of stdout+stderr; stdin is empty. Fails if the
command cannot start or times out. With `negate`, use the array form: `cmd.exe`
answers 1 both for "not found" and for an ordinary failure.

### 5.4 `regex_absent`

Passes when **no** pattern matches. With `negate: true` it becomes "must be
present".

| Field | Required | Meaning |
|---|---|---|
| `path` | exactly one of `path` / `value` | file(s) to inspect; glob allowed |
| `value` | | a string to inspect instead of a file, usually a placeholder such as `{file}` or `{subject}` |
| `pattern` | yes | regular expression (Python `re`) or a non-empty list of them; the check fails on the first that matches |
| `flags` | no | `"i"` = ignore case. Inline flags work too, e.g. `(?-i:ABC)` for one case-sensitive part |
| `scope` | no, `line` (default) \| `text` | `line`: each line separately; `text`: the whole text at once, so `\s` can cross lines |
| `extract` | no, `raw` (default) \| `html` \| `docx` \| `auto` | what text is inspected (below) |
| `only_if` | no | regular expression; a file (or value) in which it does **not** match is skipped - the rule applies only in that context |
| `missing_ok` | no, default false | when no file matches `path`: pass instead of fail |

`re.MULTILINE` is always on. `extract`:

- `raw` - the file as UTF-8 text (invalid bytes replaced).
- `html` - visible text: `<script>`, `<style>`, `<head>` removed; block tags
  become line breaks; other tags removed; entities decoded; runs of whitespace
  (including no-break spaces) collapsed to one space per line.
- `docx` - paragraphs of a Word document (body, headers, footers, footnotes,
  endnotes; tables and text boxes included), one per line; tabs kept.
  Standard library only.
- `auto` - `html` for `.html`/`.htm`, `docx` for `.docx`, otherwise `raw`.

`detail` on failure: `<file>:<line> matches /<pattern>/: '<fragment>'` (for
`scope: text` the line is where the match starts). A file that cannot be read
or parsed fails the check. With several files the first match wins; passing
detail reports how many files were inspected and how many were skipped by
`only_if`.

### 5.5 `python`

| Field | Required | Meaning |
|---|---|---|
| `callable` | yes, `path/to/file.py:function` | path relative to the folder of the rules file, or absolute |

The function receives a copy of the context:
`{"root", "rules_dir", "action", "params"}` and returns `True` / `False`, or a
tuple `(bool, "detail")`. Any other value, an exception, `sys.exit()`, a missing
file or a missing function fails the check with the reason in `detail`. The module is loaded fresh on
every run; it runs with your permissions.

## 6. How a gate is evaluated

`kept-word before <action>`:

1. Load and validate the rules (section 3.4); on failure exit 1.
2. If `state.json` has `pending_reconcile: true`, add the built-in stop
   `GATES-RECONCILE`. If no rule **names** the action, add the built-in stop
   `GATES-UNKNOWN-ACTION`: a misspelled action must not pass unchecked. A rule
   names an action when one of its `applies_to` patterns matches it; a bare `*`
   applies to every action but names none. Built-in stops cannot be overridden.
3. For each rule whose `applies_to` matches the action, in file order: run its
   check (or record a reminder). All applicable rules run, even after a failure,
   so the report is complete.
4. The action is **blocked** if any `stop` rule failed.
5. If blocked and `--override REASON` is given and `allow_override` is true and
   no built-in stop is among the stops: every failed stop is queued with
   `source: "override"` and the reason, and the action passes **once**.
   Otherwise every failed stop is queued with `source: "gate"` (an identical
   open entry - same rule, same action, no override - is counted up, not
   duplicated).
6. One `before` line is appended to `journal.jsonl`.

`--dry-run` performs steps 1-4 only and writes nothing.

`kept-word check-finish` passes only if: `--task` is not empty; at least one
`--evidence FILE` (exists, non-empty) or `--evidence-cmd CMD` (exit 0, run
literally) is given and all of them hold; `--instruction ID|latest` names a
recorded instruction; and every `stop` rule for the special action `finish`
passes (`finish` needs no rule of its own here). Failed finish rules are queued
with `source: "finish"`.

## 7. Command line and exit codes

| Command | Exit codes |
|---|---|
| `kept-word before <action> [--param k=v]... [--override R] [--json] [--dry-run]` | 0 pass (or overridden), 2 blocked, 1 rules missing/invalid |
| `kept-word check-finish --task T [--evidence F]... [--evidence-cmd C]... [--instruction ID\|latest]` | 0 pass, 2 blocked, 1 rules invalid |
| `kept-word validate [--strict] [--json] [--file F]` | 0 valid, 1 problems (or warnings with `--strict`) |
| `kept-word schema` | 0; prints the JSON Schema |
| `kept-word doctor` | 0 nothing to fix, 1 something to fix; writes nothing |
| `kept-word hook-test --tool T [--input JSON]` | 0 not gated or passes, 2 would block; writes nothing |
| `kept-word init` | 0; creates `.keptword/rules.json` unless a rules file exists |
| `kept-word log-instruction TEXT\|-` / `kept-word instructions [--last N]` | 0; 1 on empty text |
| `kept-word snapshot [--reason R]` / `kept-word reconcile --note N` | 0; `reconcile` 1 if nothing waits or the note is shorter than 15 characters |
| `kept-word blocks list [--all]` / `close ID --how H [--with-owner]` / `add --source S --detail D [--action A]` | 0; `close` 1 if `--how` is shorter than 15 characters or the id is unknown/closed |
| `kept-word status` | 0 |
| `kept-word hook <event>` | section 10 |

**Rule for callers: treat every non-zero exit as "do not proceed".** Exit 2
means a gate said no; exit 1 means the gate could not run (configuration or
internal error) - also no. A command-line usage error (unknown option) exits 2
with `usage:` on stderr and writes nothing.

## 8. JSON output of `kept-word before --json`

```json
{
  "action": "send-mailing",
  "params": { "campaign": "spring" },
  "results": [
    { "id": "MAIL-01", "severity": "stop", "ok": false, "kind": "file_exists",
      "detail": "not found: mailing/approved/spring.ok",
      "text": "Send only a campaign whose text the owner approved.",
      "why": "A draft campaign was once sent before the text was approved." }
  ],
  "blocked": true,
  "stops": ["MAIL-01"],
  "overridden": false
}
```

`kind` is the check type, `reminder` for a rule without a check, or
`built-in` for `GATES-RECONCILE` and `GATES-UNKNOWN-ACTION`. `kept-word validate --json` prints
`{"file", "ok", "problems": [...], "warnings": [...]}`.

## 9. Log formats

All logs are UTF-8 JSON Lines, one object per line, appended under a file lock. Timestamps are
local time with offset, ISO 8601 to the second (`2026-01-31T18:05:00+02:00`).
Readers MUST skip lines that do not parse (KeptWord does). Fields may be
added in later versions; readers MUST ignore unknown fields.

### 9.1 `journal.jsonl`

Common fields: `ts`, `event`. Per event:

| `event` | Further fields |
|---|---|
| `before` | `action`, `params` (object), `result` (`PASS` \| `BLOCKED` \| `OVERRIDDEN`), `failed` (ids of all failed rules, any severity), `override` (reason or null), `files` (object: parameter name → sha256 of the file it names, for every parameter that is an existing file) |
| `finish` | `task`, `result` (`PASS` \| `BLOCKED`), `evidence`, `evidence_cmds`, `instruction` (id), `problems` |
| `instruction` | `id` |
| `snapshot` | `reason`, `path` |
| `reconcile` | `note`, `snapshot` |
| `block-closed` | `id`, `how` |

### 9.2 `blocks.jsonl` (the review queue)

The file is rewritten atomically (temporary file + rename) when an entry changes.

| Field | Meaning |
|---|---|
| `id` | `B-0001`, `B-0002`, ... |
| `status` | `open` \| `closed` |
| `created`, `last_seen` | timestamps |
| `count` | how many times this open stop happened |
| `source` | `gate` \| `override` \| `finish` \| any string given to `blocks add` |
| `action`, `rule_id`, `detail` | what was stopped and why (last occurrence) |
| `override` | the reason, for overrides only |
| `closed`, `how`, `with_owner` | set by `blocks close` |

### 9.3 `instructions.jsonl`

`id` (`I-0001`...), `ts`, `source` (`owner`, `user-prompt-hook` or the
`--source` given), `text` (exactly as given), `sha256` (of the text with
whitespace runs collapsed - used to match the transcript). The same text recorded
twice in a row is one entry; a text that was recorded earlier, before others, is
recorded again, so that `latest` is always the last thing the owner said.

### 9.4 `state.json`

`pending_reconcile` (bool), `snapshot` (path), `snapshot_ts`, `reconciled`,
`reconcile_note`. Replaced atomically. A missing file means "no flags"; a damaged
one counts as `pending_reconcile: true`, and `kept-word reconcile` repairs it.

### 9.5 Snapshot (Markdown)

Sections in this order: taken/reason; owner's last instructions (verbatim);
open stops; recent gate runs; each `snapshot_include` file (first 60 lines);
checklist (three built-in items + `reconcile_checklist`); the reconcile
command. Written to `SNAPSHOT-<YYYYMMDDTHHMMSS>.md` and `latest.md`.

## 10. Hook contracts (Claude Code)

`kept-word hook <event>` reads one JSON object on stdin (UTF-8, whatever the
system encoding is) and answers with an exit
code, stdout and stderr, following Claude Code's hook protocol: exit 0 =
continue (stdout of `SessionStart` is added to the agent's context), exit 2 =
block (stderr is shown to the agent). Check the current Claude Code hooks
documentation if your version differs.

| Event (`kept-word hook ...`) | Claude Code hook | Reads from stdin | Exit / output |
|---|---|---|---|
| `pre-tool-use` | `PreToolUse` | `tool_name`, `tool_input` | 0 if no rules file, no `hook_map` match, or all matched gates pass; **2** with an explanation on stderr if a matched gate blocks, the rules file is invalid, stdin is not a JSON object, or any error occurs - never 1, because Claude Code continues after 1 |
| `pre-compact` | `PreCompact` | `trigger` (optional) | always 0; takes a snapshot, sets `pending_reconcile`; stderr names the snapshot |
| `session-start` | `SessionStart` | nothing required | always 0; stdout: the waiting snapshot (if any) with the instruction to reconcile, the number of open stops, the last 3 instructions |
| `stop` | `Stop` | `transcript_path` (only if `stop_requires_logged_instruction`) | 2 while a snapshot is not reconciled, or while the last user message in the transcript is not recorded; otherwise 0 |
| `user-prompt` | `UserPromptSubmit` | `prompt` | always 0; records the prompt word for word |

### 10.1 Transcript reading (`stop`)

The transcript is JSONL. A line with `"type": "user"` whose `message.content`
is a string, or a list of `{"type": "text"}` parts without any `tool_result`
part, is a user message. The last such message must be in
`instructions.jsonl` (compared by `sha256`, section 9.3).

### 10.2 What "blocked" tells the agent

The stderr of a blocked `pre-tool-use` lists each failed stop with its `text`,
check `detail` and `why`, and ends with: do not work around the gate; fix the
cause or tell the owner what is missing.

### 10.3 `hook_map`

```json
"hook_map": [
  { "tool": "Bash", "pattern": "send_mailing\\.py", "action": "send-mailing" },
  { "tool": "Edit|Write", "pattern": "config/production/", "action": "change-production-config" },
  { "tool": "mcp__mail__send", "field": "to", "action": "send-mail" }
]
```

| Field | Required | Meaning |
|---|---|---|
| `tool` | yes | regular expression, must match the **whole** tool name |
| `action` | yes | the action to gate |
| `pattern` | no | regular expression **searched** in the subject; without it every call of the tool matches |
| `field` | no | the input field used as the subject |

The **subject** is `field` if given; otherwise `command` for `Bash` and `PowerShell`;
`file_path` (or `notebook_path`) for `Edit`, `Write`, `MultiEdit`,
`NotebookEdit`; otherwise the tool input serialised as JSON. `pattern` is searched
in the subject as it is and with `\` replaced by `/`, so `config/production/` also
matches a Windows path. Every matching
entry runs its gate, in order; the first that blocks blocks the call. The gate
receives the parameters `subject` plus every top-level tool-input field whose
value is a string or a number (as a string), so rules can use `{subject}`,
`{command}`, `{file_path}`, `{to}`...

`kept-word hook-test --tool Bash --input '{"command": "..."}'` shows which entries
match and what the gates would say, without recording anything.

### 10.4 Other agents

Any agent or script integrates through the CLI: run `kept-word before <action>`
before the action and proceed only on exit 0; run `kept-word check-finish` before
reporting a task as done. Prefer calling it from the code that performs the
action, so it does not depend on the agent remembering.

## 11. Behaviour on errors (fail closed)

| Situation | Result |
|---|---|
| Rules file is not valid JSON/YAML, or fails validation | every command that needs rules exits 1; `pre-tool-use` exits 2 |
| Rules file uses a newer `format` | exit 1: "upgrade KeptWord"; `pre-tool-use` exits 2 |
| No rule names the action (a typo, a forgotten rule) | `before` and `pre-tool-use` exit 2 with `GATES-UNKNOWN-ACTION`; not overridable |
| A placeholder has no value | the check fails |
| A value with spaces or shell signs would go into a string `command` | the check fails |
| A file to inspect is missing, unreadable or not a valid document | the check fails (`missing_ok` is the only opt-out, for `regex_absent`) |
| A `python` check raises, exits, gives no answer, or its file/function is missing | the check fails |
| A command cannot start or times out | the check fails |
| Any other exception inside a check (e.g. a regex that becomes invalid after filling a parameter) | the check fails: `check could not run (...)` |
| Any of the failures above in a check with `negate` | the check still fails |
| `pre-tool-use` gets stdin that is not UTF-8 | exit 2 |
| `pre-tool-use` gets stdin that is not a JSON object | exit 2 (when a rules file exists) |
| Any error while handling `pre-tool-use` | exit 2 |
| Internal error in any other command | exit 1 (non-zero = do not proceed) |
| Damaged line in a JSONL log | skipped, so one bad line does not stop the gate |
| `state.json` is damaged | treated as a snapshot waiting for reconciliation |
| A snapshot is waiting for reconciliation | every `before` blocks with `GATES-RECONCILE`; not overridable |

One open case is intentional: a project **without** a rules file has not
opted in, so `pre-tool-use` lets calls through (and `before` exits 1).

What a gate cannot see, it cannot stop: a tool call no `hook_map` entry matches,
a hook the agent does not run or cuts off at its own time limit, a script started
past its wrapper, someone editing the files in `.keptword/`.
[PERMISSIONS.md](PERMISSIONS.md) shows how to close these side doors.

These behaviours are covered by `tests/test_fail_closed.py`,
`test_check_safety.py`, `test_hook_input.py`, `test_store.py` and
`test_wrappers.py`.

## 12. Versioning

- The package follows Semantic Versioning. Before 1.0, minor versions MAY
  change formats; every change is listed in `CHANGELOG.md`.
- The rules file carries `format` (integer). Format 1 is the format of 0.1.0
  extended in 0.2.0 with new optional fields and placeholders. Neither 0.1.0 nor
  0.2.0 was released, so two tightenings kept the number: unknown keys are
  errors (0.2.0; put your own annotations under `x-` keys), and `allow_override`
  is `false` unless set (0.3.0). From 0.3.0 on, a change that makes an existing valid file invalid or
  changes its meaning MUST increase `format`.
- KeptWord refuses a file whose `format` is higher than it understands,
  instead of guessing.
- Log formats (section 9) only gain fields within a format version; readers
  ignore unknown fields.
- `schema/rules.schema.json` is the normative structure; this document is
  normative for behaviour. If they disagree, it is a bug - please report it.
