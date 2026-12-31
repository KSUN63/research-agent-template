# Handoff notes

One note per row that ran as a ticket, `<row>-<name>.md`, with the same name as its step record
(`docs/rules/sequencing.md` 5.12). `tools/tickets.py start` writes the empty parts, the agent of
the row fills them in while it works, and `tools/tickets.py end` refuses while one is missing.
A row that holds several tickets has one note per ticket, such as `03.1-<name>.md`, and one of
its own, which the agent that closes the row writes.

| Part | Holds |
| --- | --- |
| What was decided, and why | Each decision with its reason and the alternative that was rejected |
| What failed | Each approach that did not work, with the id of its entry in `memory/attempts.jsonl`, or "Nothing failed" |
| What is verified, and what is not | Each claim with what exercised it, and what is `not-verified` |
| First action for whoever continues | One command or one file to open |

A follow-up adds a part "Reopened" with its date and reason. The result itself stays in the step
record; the note does not repeat it.
