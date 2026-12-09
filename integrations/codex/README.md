# Codex and any agent that reads AGENTS.md

KeptWord does not depend on one agent. Codex, Cursor, Aider and many other
agents read an `AGENTS.md` file in the project root. Two pieces make KeptWord
work with them:

1. **An instruction in your `AGENTS.md`** - copy
   [`AGENTS.snippet.md`](AGENTS.snippet.md) into the `AGENTS.md` of your
   project (or create the file). It tells the agent to run the gate before
   listed actions, record your instructions word for word, finish only with
   evidence, reconcile after lost context and never work around a stop.
2. **A wrapper that enforces it** - an instruction can be forgotten; a wrapper
   cannot. Run every risky action through [`gated.sh`](gated.sh)
   (macOS / Linux / Git Bash) or [`gated.ps1`](gated.ps1) (Windows
   PowerShell). The command runs only if its gate passes:

```bash
# copy the wrapper into your project once
mkdir -p bin && cp <path-to-kept-word>/integrations/codex/gated.sh bin/gated && chmod +x bin/gated

bin/gated send-mailing --param campaign=spring -- python send_mailing.py spring
# gate BLOCKED -> exit 2, send_mailing.py is not started
```

```powershell
.\bin\gated.ps1 send-mailing --param campaign=spring --run python send_mailing.py spring
```

Any non-zero exit of the gate stops the wrapper with the same code. If
`kept-word` is not on PATH, set `KEPTWORD` (for example
`KEPTWORD="python -m keptword"`).

## Worked example

Project layout:

```
my-newsletter/
  AGENTS.md                 <- contains the block from AGENTS.snippet.md
  bin/gated                 <- the wrapper
  .keptword/rules.json      <- your rules
  mailing/letter.html
  send_newsletter.py
```

`.keptword/rules.json` (one rule from a real incident):

```json
{
  "format": 1,
  "rules": [
    {
      "id": "MAIL-01",
      "severity": "stop",
      "applies_to": ["send-newsletter"],
      "check": { "type": "regex_absent", "path": "mailing/letter.html",
                 "pattern": "\\[name\\]", "extract": "html" },
      "why": "A newsletter once went out with [name] instead of the person's name.",
      "text": "No placeholder may remain in the letter."
    }
  ]
}
```

Add to `AGENTS.md`, under the snippet:

```markdown
Send the newsletter only with: bin/gated send-newsletter -- python send_newsletter.py
Never run send_newsletter.py directly.
```

Now when you ask Codex "send the newsletter", it runs the wrapper. If
`[name]` is still in the letter, the gate prints the rule and its `why`, exits
with 2, and the script never starts. The stop is in `kept-word blocks list`
until someone records how the system was improved.

## Approvals and sandbox in Codex

Let Codex do routine work inside the project without asking, and keep actions
with real-world effect behind the wrapper. Codex CLI reads its settings from
`~/.codex/config.toml`; at the time of writing the relevant keys are:

```toml
approval_policy = "on-request"   # ask only when the agent needs more than the sandbox allows
sandbox_mode = "workspace-write" # edit files in the project, nothing outside

[sandbox_workspace_write]
network_access = false           # sending mail needs the network -> Codex must ask you
```

With this, sending anything to the outside world needs your approval, and the
only command you approve is `bin/gated ...` - the gate has already checked it.
Setting names can change between Codex versions: check the current Codex
documentation if a key is not recognised. The full recipe, also for Claude
Code, is in [docs/PERMISSIONS.md](../../docs/PERMISSIONS.md).

## Compaction and "done"

Codex has no hook for "before the context is summarised", so the snippet asks
the agent to run `kept-word snapshot` before long tasks and `kept-word status`
at the start of each session. `kept-word status` reports a snapshot that waits
for reconciliation; until `kept-word reconcile --note "..."` is run, every gate
stays closed - including the ones inside the wrapper. So a forgotten
reconciliation cannot lead to a risky action: it only leads to a stop.
