# AGENTS.md - instructions for an AI agent setting up KeptWord

You are an AI agent (Claude Code, Codex, Cursor, Aider or similar) and a person
asked you to install or configure KeptWord for them. This file tells you how
to do it well. The person may not be a programmer: speak to them in plain
words, ask about their work, never about JSON.

Normative details (every field, exit code, log format, hook contract) are in
[docs/SPEC.md](docs/SPEC.md). The machine-readable rules format is
[schema/rules.schema.json](schema/rules.schema.json) (`kept-word schema` prints it).

## Ground rules for you

1. **The rules are theirs, not yours.** Every rule comes from something that
   went wrong (or nearly went wrong) in *their* work. Do not invent rules
   "for best practice" and do not copy rules from examples without asking.
2. **`why` is written from their story**, in their words, one or two sentences.
   It is shown to them and to you every time the rule stops something.
3. **Never weaken a gate to make it pass.** If a gate blocks you later, fix the
   cause or tell the person what is missing. Do not edit the rule, add
   `--override` or set `allow_override: true` unless the person asks for it in
   so many words.
4. **No secrets in rules.** Rules and checks are files they may share. Point to
   a secret store; never paste tokens or passwords.
5. **Fail closed is a feature.** Do not wrap `kept-word` calls so that errors are
   ignored. Any non-zero exit means "do not proceed" (SPEC section 7).

## Step 1 - ask before you install (5 questions)

Ask these one at a time, in plain words, and write the answers down:

1. "Which actions of your AI assistant would hurt most if they went wrong?
   For example: sending messages to many people, deleting files, changing
   something people rely on, publishing, paying."
2. "Has one of them already gone wrong, or almost? What exactly happened?"
   (Each story becomes one rule. Ask for 3 to start with.)
3. "What would have had to be checked *before*, so it would not have happened?"
4. "How could a computer see that it was checked? A file that exists, a list
   that is fresh, a word that must not appear, a command that must succeed?"
5. "When the gate says stop, may anyone - including me - skip it once with a
   written reason, or never?" (`allow_override`; never is the default)

If they cannot name an incident yet, start with **one** reminder rule (no
check) for their riskiest action, and come back after a week of work
(see [docs/SETUP.md](docs/SETUP.md#what-we-do-not-publish-and-how-to-build-your-own)).

## Step 2 - install and create the rules file

```bash
python --version                         # 3.9 or newer
pip install -e <path-to-kept-word>     # or: pip install <the published package>
cd <their project folder>
kept-word init                               # creates .keptword/rules.json with one starter rule
kept-word doctor                             # says what is still missing
```

If `kept-word` is not on PATH, use `python -m keptword ...` everywhere,
including in hook commands.

## Step 3 - turn each incident into a rule

Use this mapping. Pick the simplest check that would have caught the incident.

| The person says... | Check | Example |
|---|---|---|
| "it went out before I approved it" | `file_exists` on an approval mark | `"path": "approved/{campaign}.ok"` |
| "the list was old" | `file_fresh` | `"path": "lists/unsubscribed.csv", "max_age_hours": 24` |
| "there was [name] / a draft mark / an old price in the text" | `regex_absent` (`extract: "html"` for e-mails, `"docx"` for Word, `scope: "text"` for phrases across lines) | `"pattern": ["\\[name\\]", "(?i)draft"]` |
| "the old wording only matters in one context" | `regex_absent` + `only_if` | `"only_if": "(?i)pilot"` |
| "the wrong version of a file was attached" | `regex_absent` with `value` | `"value": "{file}", "pattern": ["archive[/\\\\]", "\\.bak"]` |
| "it was done without today's entry in the log" | `regex_absent` + `negate` + `{today}` | `"pattern": "{today:%d.%m.%Y}", "negate": true` |
| "a check needs a value from outside" | `command_exit_zero` with a **list**; in a string, values with spaces or shell signs are refused | `"command": ["python", "check.py", "{file}"]` |
| "the tests / the health check were not run" | `command_exit_zero` | `"command": ["python", "-m", "pytest", "-q"]` |
| "the numbers did not match our formula" | `python` calling *their* function | `"callable": "checks/prices.py:prices_ok"` |
| "I just want to be reminded" | no `check` (a reminder) | |

Write the rule:

```json
{
  "id": "NEWS-02",
  "severity": "stop",
  "applies_to": ["send-newsletter"],
  "check": { "type": "python", "callable": "checks/mailing.py:nobody_unsubscribed" },
  "why": "<their story in one or two sentences>",
  "text": "<what must be true before the action, as an instruction>"
}
```

- `id`: short prefix per area + number (`NEWS-01`, `DEL-01`).
- `severity`: `stop` only when the action must not happen; `warn` when they
  want to know but decide themselves; `info` for context.
- `applies_to`: action names you invent with them (`send-newsletter`,
  `delete-files`). Use one action per thing that can be missing: e.g. a
  separate `send-attachment` per attached file, instead of a parameter that is
  sometimes absent (a missing parameter fails the check by design). An action
  that no rule names is blocked, so write the names exactly the same everywhere.
- Put `python` checks in `.keptword/checks/`, standard library only, with the
  few values they may change (paths, limits) as CAPITALISED constants at the
  top - see [`examples/mass-mailing-no-code`](examples/mass-mailing-no-code).

Then run `kept-word validate --strict` until it says OK.

## Step 4 - connect the gates to the actions

**Best: in the code that performs the action** (works with any agent):

```bash
kept-word before send-newsletter --param file=mailing/letter.html || exit 1
python send_newsletter.py
```

**Claude Code: hooks.** Merge the `hooks` block of
[`integrations/claude-code/settings.example.json`](integrations/claude-code/settings.example.json)
into `.claude/settings.json` (ask before changing their settings), then map
tool calls to actions in `settings.hook_map`:

```json
"hook_map": [ { "tool": "Bash|PowerShell", "pattern": "send_newsletter", "action": "send-newsletter" } ]
```

**Codex and agents that read `AGENTS.md`:** copy
[`integrations/codex/AGENTS.snippet.md`](integrations/codex/AGENTS.snippet.md)
into the project's `AGENTS.md` and run risky actions through the wrapper
`integrations/codex/gated.sh <action> -- <command>` (Windows:
`gated.ps1 <action> --run <command>`). Make one small launcher per action, so the
command cannot be swapped. See [integrations/codex](integrations/codex/README.md).

**Permissions:** let routine work run without questions and keep risky actions
behind gates - the recipe is in [docs/PERMISSIONS.md](docs/PERMISSIONS.md).
Propose the permission changes to the person; do not apply them unasked.

**Any agent: an instruction** in its system prompt or project notes:

> Before any action listed in `.keptword/rules.json`, run `kept-word before <action>`.
> A non-zero exit means stop: do not proceed and do not work around it; tell me
> what the gate said. Before you call a task done, run `kept-word check-finish`.

## Step 5 - prove that it works (do not skip)

For every rule, show one stop and one pass:

```bash
kept-word before send-newsletter --dry-run          # with the problem present: BLOCKED, exit 2
# fix the problem (or use a copy of the data where it is fixed)
kept-word before send-newsletter --dry-run          # PASS, exit 0
kept-word hook-test --tool Bash --input '{"command": "python send_newsletter.py"}'   # hooks: mapped?
kept-word doctor                                     # nothing to fix
```

`--dry-run` and `hook-test` write nothing, so testing does not fill the review
queue. Run the test suite if you changed KeptWord itself:
`python -m unittest discover -s tests -t .`

## Step 6 - tell the person, in plain words

Report in this shape (their language):

- which actions are now protected, and by which rule (one line each, with the
  `why` in their words);
- what they will see when a gate stops something, and what to do;
- how to add a rule after the next incident: "tell me what happened, I will
  add a rule with your reason";
- once a week: `kept-word blocks list` - each stop is closed only with a note on
  what was improved (`kept-word blocks close B-0001 --how "..."`).

## Keeping it healthy

- After each incident: add or refine a rule; never delete one silently. If a
  rule is wrong, change it with the person and note why in `why` or an `x-`
  field.
- Logs in `.keptword/` (`journal.jsonl`, `blocks.jsonl`, `instructions.jsonl`,
  `snapshots/`) may contain private text: keep them out of public repositories.
- KeptWord sends nothing anywhere. If you add checks that use the network,
  tell the person.
