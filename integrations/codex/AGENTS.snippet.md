## House rules (KeptWord)

This project uses KeptWord. Its rules are in `.keptword/rules.json`; each rule
says why it exists.

1. Before any action listed under `applies_to` in `.keptword/rules.json`, run
   `kept-word before <action>` - or run the action through its launcher in `bin/`,
   or the wrapper: `bin/gated <action> [--param k=v] -- <command>`.
   Any non-zero exit means **stop**: do not proceed, do not retry another way,
   do not edit the rule or add `--override`. Tell the person what the gate
   said and what is missing.
2. When the person gives an instruction, record it word for word:
   `kept-word log-instruction "<their exact words>"`.
3. Before you report a task as done, run
   `kept-word check-finish --task "<task>" --evidence <file> --instruction latest`
   (or `--evidence-cmd "<command that proves it>"`). Without a pass, say what
   is missing instead of "done".
4. At the start of a session, and whenever earlier context may be lost, run
   `kept-word status`. If it says a snapshot waits for reconciliation, read
   `.keptword/snapshots/latest.md`, check it against the files, then run
   `kept-word reconcile --note "<what you checked>"`. Before a long task that
   may be summarised, run `kept-word snapshot --reason "<why>"`.
5. Every stop is in the review queue (`kept-word blocks list`). Do not work
   around it; propose how to improve the rule or the system, and let the person
   decide.
