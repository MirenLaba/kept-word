# Security policy

## Supported versions

Only the latest released version receives security fixes.

## Reporting a vulnerability

Please **do not** open a public issue for security problems.

Report privately to `<SECURITY_CONTACT>` (or through the repository host's private
vulnerability reporting, if enabled). Include:

- what the problem is and how it can be used;
- steps to reproduce (a minimal rules file and command);
- the version of KeptWord and Python, and your operating system.

We review reports weekly and aim to answer within 7 days. We will tell you
whether we accept the report and when a fix is expected, and credit you if you
wish.

## What is in scope

- A gate that passes when it should block (fail-open behaviour).
- Overrides or stops that do not reach the review queue.
- Unsafe handling of files in `.keptword/`.

## What is out of scope

`command_exit_zero` and `python` checks run code that **you** put in your rules
file, with your permissions. That is by design. Treat a rules file like a script
and do not use rules files from sources you do not trust.
