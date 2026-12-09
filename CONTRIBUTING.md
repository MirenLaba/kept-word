# Contributing

Thank you for your interest. This is a small project maintained with limited
time, so clear, focused contributions help most.

## Before you start

- For anything larger than a typo, open an issue first and describe the problem
  you want to solve. A short discussion saves rework.
- Ideas for new rules or check types: use the **Rule idea** issue template.

## Principles the code follows

1. **Fail closed.** A broken rule, a missing parameter or a crashing check must
   block, never silently pass.
2. **Every rule has a reason.** `why` is required and is shown on every stop.
3. **Stops are reviewed, not hidden.** Overrides and stops always reach the
   review queue.
4. **Plain files, no required dependencies.** Python 3.9+ standard library only.
   PyYAML stays optional.
5. **Nothing leaves the machine.** The tool itself makes no network calls.

## Making a change

```bash
pip install -e .
python -m unittest discover -s tests -t .
```

- Add or update tests for every behaviour change.
- Behaviour is specified in `docs/SPEC.md` and the rules structure in
  `schema/rules.schema.json`; change them together with the code. The schema
  has a copy inside the package (`agent_gates/rules.schema.json`) - a test
  fails if the two differ.
- New ways to fail must fail closed; add a case to `tests/test_fail_closed.py`.
- Keep functions small and the CLI output readable for non-programmers.
- Update `README.md`, `README.uk.md` and `CHANGELOG.md` when behaviour changes.
  If you cannot write Ukrainian, say so in the pull request - we will translate.
- Examples must use neutral, invented data and `<YOUR_...>` placeholders. Never
  include real names, addresses, tokens or organisation data.

## Licensing of contributions

By submitting a contribution you agree that it is licensed under the Apache
License 2.0, as described in section 5 of the [LICENSE](LICENSE).

## Conduct

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).
