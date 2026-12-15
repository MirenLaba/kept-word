# Set up KeptWord in 10 minutes: your first 3 rules

[Українською](SETUP.uk.md) · For AI agents: [AGENTS.md](../AGENTS.md) · Every detail: [SPEC.md](SPEC.md)

This guide is for people who work with an AI assistant and do not write code.
You will not need to understand the files: your assistant can do the typing.
What it cannot do for you is decide **what must never happen in your work** -
that part is yours, and it is the part that makes the gates work.

## The idea in one minute

You already give your assistant rules: "don't send before I approve", "always
check the unsubscribe list". It knows them. Sometimes, in the middle of a long
task, it breaks them anyway.

A **gate** is a rule that is checked *by the computer, before the action*. If
the check fails, the action does not happen, and you (and the assistant) see
the rule and the reason it exists. Nobody can quietly skip it.

## Step 1 (2 min) - write down three things that went wrong

Take a sheet of paper or a note. Write three short stories from your own work:

> 1. *A newsletter reached two people who had unsubscribed - the list was a week old.*
> 2. *A letter went out saying "Dear [name]".*
> 3. *A contract was sent with blank fields to fill in.*

If nothing has gone wrong yet, write what you are most afraid of.

## Step 2 (3 min) - let your assistant install it

Copy this message to your AI assistant (Claude Code, Cursor or similar):

> Please install KeptWord for this folder. Read its AGENTS.md first and
> follow it. Here are three things that went wrong in my work: (paste your
> three stories). Turn each into a gate with my story as the reason. Then show
> me that each gate stops the problem and lets the fixed version through.

The assistant will ask you a few questions (which action is risky, how a
computer could see that something was checked). Answer in plain words.

Prefer to try it yourself first? Run the ready example in
[`examples/mass-mailing-no-code`](../examples/mass-mailing-no-code) - it takes
two minutes and needs no setup.

## Step 3 (3 min) - see each gate work

Ask the assistant to show you, for each rule:

1. the situation **with** the problem - the result must say **BLOCKED**, with
   your rule and your reason;
2. the situation **fixed** - the result must say **PASS**.

If you only see PASS, the gate is not checking anything yet. Say so.

## Step 4 (2 min) - make it automatic

Ask: *"Make the gates run automatically before these actions, not only when
you remember."* With Claude Code this is done with "hooks"; with any other
assistant, the command that sends or deletes calls the gate first. Then ask:
*"Run `kept-word doctor` and tell me in plain words if anything is missing."*

That's all. From now on:

- **When a gate stops something**, read the reason, fix the cause (or decide
  it is fine and say so explicitly), and run again.
- **Once a week**, ask: *"Show me the stops from this week."* Each one either
  found a real problem or shows a rule that needs to be more precise. Close it
  by saying what was improved - never by deleting the rule.

## How to write your own rule from your own mistake

Every good rule answers four questions. Say them to your assistant:

| Question | Example answer |
|---|---|
| **What happened?** (becomes `why`) | "A newsletter reached people who had unsubscribed." |
| **Before which action must it be checked?** | "Before any newsletter is sent." |
| **What must be true?** (becomes `text`) | "Nobody from the unsubscribe list is among the recipients." |
| **How can a computer see it?** (becomes the check) | "Compare the two lists" / "the list file is from today" / "the text has no [name]". |

Three tips:

- **One story, one rule.** A rule that tries to cover everything stops
  everything, and gets switched off.
- **Keep the reason in your words.** You will read it at the moment you are
  annoyed that something stopped. It should remind you why it matters.
- **Stop or warn?** *Stop* when the action cannot be undone (sending,
  deleting, paying, publishing). *Warn* when you want to know but decide
  yourself.

## What we do not publish, and how to build your own

People often ask: *"Can I have your rules?"* We do not publish them, and they
would not help you much:

- **Our rules are our incidents.** Each one says what went wrong in our work,
  with our people, our files, our wording. Most of them contain private data.
- **Copied rules do not fit.** A rule about our price formula or our letter
  template would stop your work for no reason, and you would switch it off.
- **The value is in the habit, not in the list.** What we share is the method:
  every mistake becomes a gate with its reason, and every stop improves the
  system.

**How to collect your own in one week of normal work:**

1. **Day 1:** install, add your three rules from Step 1.
2. **Every day:** whenever you correct your assistant ("no, not like this",
   "you forgot to...", "never do X again"), say: *"Turn this into a gate."*
   Your assistant writes the rule with your words as the reason.
3. **Every evening (2 minutes):** ask *"Which gates stopped something today?"*
4. **Day 7:** you have 5-15 rules that come from your own work. Ask your
   assistant to group them by action and to remove duplicates - with you, not
   alone.

**What to watch out for, so it really works:**

- The gate must be checked by the computer, not by the assistant's memory -
  that is what "automatic" in Step 4 means.
- Every rule needs a check that can actually fail. A rule that always passes is
  a reminder, not a gate.
- Name your files and folders consistently (e.g. always `approved/...`), so the
  checks can find them.
- Do not let anyone - including the assistant - "fix" a stop by deleting or
  weakening the rule. Fix the cause, or make the rule more precise together.
- Logs in the `.keptword` folder may contain private text. Keep them private.

## If it does not work

See "Why doesn't it work for me?" in the [FAQ](../FAQ.md#why-doesnt-it-work-for-me-11-common-causes).
The fastest first step: ask your assistant to run `kept-word doctor` and explain
the result in plain words.
