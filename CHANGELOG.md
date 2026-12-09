# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/).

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
