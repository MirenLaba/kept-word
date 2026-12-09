# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/).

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
