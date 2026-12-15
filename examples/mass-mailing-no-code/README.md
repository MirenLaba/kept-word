# Example: a newsletter, for people who do not write code

This example is for anyone who asks an AI agent to send a newsletter, a
reminder or any message to many people. It runs as it is: the folder already
contains an invented recipient list, an unsubscribe list and a letter, with two
mistakes left in on purpose, so you can see a gate stop them.

## What the gate checks before every newsletter

| Rule | In plain words | Why it exists |
|---|---|---|
| NEWS-01 | The unsubscribe list was downloaded in the last 24 hours. | An old list let a newsletter reach people who had said "stop". |
| NEWS-02 | Nobody from the unsubscribe list is among the recipients. | Writing to them breaks trust (and often the law). |
| NEWS-03 | Messages already sent today + this newsletter stay within the provider's daily limit. | Going over the limit can block the mailbox for a day. |
| NEWS-04 | The letter people will see has no `[name]`, no `{{field}}` and no "draft". | A letter once went out saying "Dear [name]". |
| NEWS-05 | Reminder: count what was sent from the mailbox's "Sent" folder. | Our own notes once disagreed with reality. |

`allow_override` is `false`: sending to many people cannot be undone, so no one,
including the agent, can skip a failed check "just this once".

## Try it (2 minutes)

From the folder where you downloaded KeptWord:

```bash
python -m keptword --root examples/mass-mailing-no-code before send-newsletter
```

You will see two stops: `bohdan@example.org` unsubscribed but is still a
recipient, and the letter still says `[name]`. Fix both in a text editor:

1. remove the line `bohdan@example.org` from `mailing/recipients.csv`;
2. replace `Dear [name],` with `Dear friends,` in `mailing/letter.html`.

Run the same command again: `RESULT: PASS`.

If a day has passed since you downloaded KeptWord, you will also see NEWS-01: the
unsubscribe list is now older than 24 hours. That is the gate doing its work. Open
`mailing/unsubscribed.csv` and save it again, as if you had just downloaded it.

## Make it yours

1. Copy the `.keptword` folder into the folder where your mailing files live.
2. Open `.keptword/checks/mailing.py` and change only the four lines in CAPITALS:
   where your recipient list, unsubscribe list and sent log are, and your
   provider's daily limit.
3. In `.keptword/rules.json`, rewrite each `why` with what happened to **you** -
   the gate shows this reason every time it stops, so it should be yours.
4. Tell your agent once: *"Before any newsletter run
   `kept-word before send-newsletter`; if it says BLOCKED, stop and tell me why."*
   With Claude Code you can make this automatic: see
   [the integration guide](../../integrations/claude-code/README.md); the
   `hook_map` line already maps any command containing `send_newsletter`.

Lists here use one column named `email`; the sent log has `date` (YYYY-MM-DD)
and `email`. All addresses are invented (`example.org` is reserved for
examples).
