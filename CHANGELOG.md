# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/).

## [0.2.0] - unreleased

### Added
- `schema/rules.schema.json` (JSON Schema 2020-12) and a built-in validator
  without dependencies; problems name the rule id and the field.
- `gates validate --strict --json --file`; warnings for `<YOUR_...>`
  placeholders left, no blocking rule, and `hook_map` actions without rules.
- `gates schema`, `gates doctor`, `gates hook-test`, `gates before --dry-run`.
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
- `gates before <action>`: rules as gates with severities `stop`, `warn`, `info`.
- Check types: `file_exists`, `file_fresh`, `command_exit_zero`, `regex_absent`,
  `python`; reminders (rules without a check); `negate`; `{param}` placeholders.
- `gates check-finish`: "done" only with evidence and a recorded owner instruction.
- `gates log-instruction` / `gates instructions`: owner instructions stored word for word.
- `gates snapshot` / `gates reconcile`: snapshot before compaction, gates closed until reconciled.
- `gates blocks list|close|add`: review queue; closing requires a description of the improvement.
- Overrides with a reason, always queued; can be disabled with `allow_override: false`.
- Claude Code hooks: `session-start`, `user-prompt`, `pre-tool-use`, `pre-compact`, `stop`.
- JSONL journal of every gate run.
- Three examples: sending a mailing, deleting files, changing production configuration.
- Optional YAML rules (PyYAML).
