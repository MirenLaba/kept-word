# Permissions recipe: routine runs on its own, risky goes through gates

[Українською](PERMISSIONS.uk.md)

An AI agent asks for permission before it acts. If it asks about everything,
you click "allow" all day and stop reading what you allow. If it asks about
nothing, one wrong command sends a mailing or deletes a folder. This recipe
splits the work in three:

| Group | Examples | How it runs |
|---|---|---|
| **Routine** - reading, searching, drafting, editing working files in the project, running tests and `kept-word` itself | read a file, edit a draft, `kept-word status` | automatically, no question |
| **Risky** - actions with real-world effect | sending messages, deleting, publishing, paying, changing something people rely on | only through a gate: `kept-word before <action>` or the `gated` wrapper |
| **Never directly** - the same risky actions *without* the gate | `python send_mailing.py` called by hand | denied, so the gate cannot be skipped |

The idea: you do not approve each step - you approve **the rules once**, and
the computer checks them every time.

## Step 1 - list your risky actions

Write down the 3-7 actions that would hurt if they went wrong (see
[SETUP.md](SETUP.md)). Give each one a name (`send-mailing`, `delete-files`,
`publish`) and a script or command that performs it. Each name becomes an
`applies_to` in `.keptword/rules.json`.

## Step 2 - put the gate in front of each one

Either call the gate inside the script:

```bash
kept-word before send-mailing --param campaign="$1" || exit 2
python send_mailing.py "$1"
```

or run it through the wrapper (no changes to the script):

```bash
bin/gated send-mailing --param campaign=spring -- python send_mailing.py spring
```

See [integrations/codex/README.md](../integrations/codex/README.md) for the
wrapper (`gated.sh` and `gated.ps1`).

**Then give each action its own small launcher**, with the action and the command
written into it. For example `bin/send-mailing` (and `chmod +x bin/send-mailing`):

```bash
#!/bin/sh
exec bin/gated send-mailing --param "campaign=$1" -- python send_mailing.py "$1"
```

Why: the wrapper checks the rules of the action it is *given*; it cannot know
whether the command after `--` belongs to that action. An agent that may run
`bin/gated` with anything may run anything. A launcher leaves it one choice: the
campaign.

## Step 3 - Claude Code

In `.claude/settings.json` of your project, combine permissions with the
KeptWord hooks from
[`integrations/claude-code/settings.example.json`](../integrations/claude-code/settings.example.json):

```json
{
  "permissions": {
    "allow": [
      "Read",
      "Edit(./drafts/**)",
      "Edit(./notes/**)",
      "Bash(kept-word before:*)",
      "Bash(kept-word status:*)",
      "Bash(kept-word doctor:*)",
      "Bash(kept-word validate:*)",
      "Bash(kept-word log-instruction:*)",
      "Bash(kept-word snapshot:*)",
      "Bash(kept-word reconcile:*)",
      "Bash(kept-word blocks list:*)",
      "Bash(bin/send-mailing:*)",
      "Bash(python -m unittest:*)"
    ],
    "ask": [
      "Edit(./.keptword/**)",
      "Edit(./bin/**)",
      "Bash(bin/gated:*)",
      "Bash(kept-word check-finish:*)",
      "Bash(kept-word blocks close:*)"
    ],
    "deny": [
      "Bash(python send_mailing.py:*)",
      "Bash(rm -rf:*)",
      "Read(./.env)",
      "Edit(./.keptword/journal.jsonl)",
      "Edit(./.keptword/blocks.jsonl)",
      "Edit(./.keptword/instructions.jsonl)"
    ]
  }
}
```

- **allow** - routine work and your launchers run without a question. A launcher
  is safe to allow because both the gate and the command are fixed inside it.
- **ask** - changing the rules or the launchers always comes to you. So does
  `bin/gated` with a free choice of command, and `check-finish`, because
  `--evidence-cmd` runs any command it is given.
- **deny** - the risky script called directly, and editing the KeptWord logs.

Leave `allow_override` at `false` (the default). If you set it to `true`, whoever
runs the gate - the agent too - can pass a stop by writing a reason.

These lists recognise commands by how they begin, so they are a fence, not a
vault: a script the agent is allowed to write and run can still do anything you
can. For actions that must never happen without you, keep the password or key
where the agent cannot read it.

Then add a `hook_map` to `.keptword/rules.json`, so the `PreToolUse` hook
runs the gate even if a risky command is phrased in a way your `deny` list did
not foresee:

```json
"settings": {
  "hook_map": [
    { "tool": "Bash|PowerShell", "pattern": "send_mailing", "action": "send-mailing" },
    { "tool": "Bash|PowerShell", "pattern": "\\b(rm|del|Remove-Item)\\b", "action": "delete-files" }
  ]
}
```

Two lines of defence: permissions decide *who is asked*, the gate decides
*whether the action may happen at all*. Check the whole setup with
`kept-word doctor`. Every action in `hook_map` needs at least one rule that names
it in `applies_to`; an action no rule names is always blocked.

The exact permission syntax can change between Claude Code versions; check
the current Claude Code documentation on settings if a rule is not applied.

## Step 4 - Codex and agents that read AGENTS.md

1. Copy [`integrations/codex/AGENTS.snippet.md`](../integrations/codex/AGENTS.snippet.md)
   into your `AGENTS.md` and add one line per risky action:
   "Send the newsletter only with `bin/send-newsletter`.
   Never run `send_newsletter.py` directly."
2. In `~/.codex/config.toml` keep the agent inside the project and without
   network unless you approve:

   ```toml
   approval_policy = "on-request"
   sandbox_mode = "workspace-write"

   [sandbox_workspace_write]
   network_access = false
   ```

   Routine work inside the project then runs without questions. Anything that
   reaches the outside world needs your approval. Approve only your launchers
   (`bin/send-newsletter`); if you are shown `bin/gated ...`, read the whole line -
   the gate checks the action's rules, not the command after `--`.

Key names can change between Codex versions; check the current Codex
documentation if one is not recognised.

## Step 5 - review after a week

Once a week, look at:

- `kept-word blocks list` - every stop. Each one is closed only by describing
  how a rule or the system was improved (`kept-word blocks close ID --how "..."`).
- Which questions the agent still asks you. If you approve the same safe
  thing every day, move it to `allow`. If you approved something you should
  not have, make it a gate.

The goal is fewer questions *and* fewer incidents: routine moves to `allow`,
every incident becomes a gate.
