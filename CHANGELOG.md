# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/).

## [0.3.0] - 2026-12-16

### Changed
- An action that no rule names is now a stop (`GATES-UNKNOWN-ACTION`); it used to
  pass. A rule for `*` alone does not name an action.
- `allow_override` is `false` unless you set it to `true`.
- A repeated instruction is recorded again, so `--instruction latest` is always the
  last one; only the same text twice in a row stays one entry.
- `gated.sh` and `gated.ps1` accept only `--param` and `--override` before the
  separator.
- A `python` check must return `True`, `False` or `(True/False, "detail")`.
- `docs/PERMISSIONS.md`: allow one small launcher per action instead of the wrapper
  with any command.

### Fixed
- Input is read as UTF-8 on every system. On Windows, text outside the system code
  page was recorded garbled and could let a blocked tool call through.
- Every error in the PreToolUse hook exits with 2, so Claude Code does not go on.
- `negate` no longer turns a check that could not run into a pass.
- `sys.exit()` inside a `python` check no longer ends the gate.
- `gated.sh` no longer uses `eval`: a line break in a parameter could skip the gate.
- `gated.ps1` no longer runs the command when the gate was not found, and accepts
  `KEPTWORD="python -m keptword"`.
- A damaged `state.json` keeps the gates closed; files are replaced atomically and
  written under a lock, so parallel runs lose nothing and ids stay unique.
- A parameter value is never a path pattern: `--param campaign=*` no longer matches
  any approval file.
- HTML with many unclosed `<script>` tags is read in linear time.
- Values that a shell would interpret are refused in string commands.
- `timeout_seconds` also stops the processes a command has started.
- Word documents: text after a text box in the same paragraph is inspected.
- Windows paths match `hook_map` patterns written with `/`; the PowerShell tool is
  covered by the shipped settings.
- A rules file with a byte order mark is read; one that is not UTF-8 is explained.
- `kept-word doctor` recognises hooks started with `python -m keptword`.

## [0.2.0] - unreleased

### Changed
- The project is named **KeptWord** (it was developed under the working name
  agent-gates). PyPI package `kept-word`, Python import `keptword`, command
  `kept-word` with the short alias `kw`, project folder `.keptword/`,
  environment variable `KEPTWORD_ROOT`.
- README presents KeptWord as one solution in five parts.

### Added
- `docs/PERMISSIONS.md` (EN/UA): routine runs on its own, risky actions go
  through gates - recipes for Claude Code and for Codex / `AGENTS.md`.
- `integrations/codex/`: `AGENTS.md` snippet, `gated.sh` / `gated.ps1` wrappers
  that run a command only if its gate passes, and a worked example.
- `schema/rules.schema.json` (JSON Schema 2020-12) and a built-in validator
  without dependencies; problems name the rule id and the field.
- `kept-word validate --strict --json --file`; warnings for `<YOUR_...>`
  placeholders left, no blocking rule, and `hook_map` actions without rules.
- `kept-word schema`, `kept-word doctor`, `kept-word hook-test`, `kept-word before --dry-run`.
- `regex_absent`: `extract` (`html`, `docx`, `auto`), `scope: text`, `only_if`,
  a list of patterns, and `value` to check a string instead of a file.
- Date placeholders `{today}`, `{yesterday}`, `{now}`, with optional format.
- Optional top-level `format: 1`; a newer format is refused with a clear message.
- `x-` keys for your own annotations in rules, checks and settings.
- The journal records the sha256 of every file passed as a parameter.
- `docs/SPEC.md` (normative behaviour), `AGENTS.md` (for AI agents setting it
  up), `docs/SETUP.md` / `docs/SETUP.uk.md` (for people, 10 minutes).
- Runnable example for non-programmers: `examples/mass-mailing-no-code`.
- CI on Python 3.9-3.13, Linux, Windows and macOS.

### Changed
- Unknown keys in the rules file are now errors (they were ignored).
- Fail closed everywhere: any exception inside a check fails it; unreadable
  hook input or an internal error in the PreToolUse hook blocks the call.
  Covered by `tests/test_fail_closed.py`.

## [0.1.0] - unreleased

### Added
- `kept-word before <action>`: rules as gates with severities `stop`, `warn`, `info`.
- Check types: `file_exists`, `file_fresh`, `command_exit_zero`, `regex_absent`,
  `python`; reminders (rules without a check); `negate`; `{param}` placeholders.
- `kept-word check-finish`: "done" only with evidence and a recorded owner instruction.
- `kept-word log-instruction` / `kept-word instructions`: owner instructions stored word for word.
- `kept-word snapshot` / `kept-word reconcile`: snapshot before compaction, gates closed until reconciled.
- `kept-word blocks list|close|add`: review queue; closing requires a description of the improvement.
- Overrides with a reason, always queued; can be disabled with `allow_override: false`.
- Claude Code hooks: `session-start`, `user-prompt`, `pre-tool-use`, `pre-compact`, `stop`.
- JSONL journal of every gate run.
- Three examples: sending a mailing, deleting files, changing production configuration.
- Optional YAML rules (PyYAML).
