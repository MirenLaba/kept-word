# Example: sending a mailing

A neutral example of kept-word before an email campaign is sent. Replace every
`<YOUR_...>` placeholder with your own paths, commands and reasons.

What each rule protects against:

| Rule | Severity | Check | Protects against |
|---|---|---|---|
| MAIL-01 | stop | `file_exists` | sending text the owner has not approved |
| MAIL-02 | stop | `file_fresh` | an outdated recipient list |
| MAIL-03 | stop | `regex_absent` | unfilled placeholders in the message |
| MAIL-04 | stop | `command_exit_zero` | sending while the provider limit is reached |
| MAIL-05 | info | (reminder) | reporting from your own log instead of reality |

`allow_override` is `false`: nobody, including the agent, can pass a failed
stop with `--override`. Use this for actions that cannot be undone.

Run it:

```bash
cp -r examples/send-mailing/.keptword  <YOUR_PROJECT>/
cd <YOUR_PROJECT>
kept-word validate
kept-word before send-mailing --param campaign=<YOUR_CAMPAIGN_NAME>
```

`{campaign}` in a rule is filled from `--param campaign=...`. If you forget the
parameter, the check fails - a gate never guesses.
