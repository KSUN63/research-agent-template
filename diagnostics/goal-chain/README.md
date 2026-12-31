# The chain from a ticket to the end goal

Task 3.3 of `plan.md`, 2026-12-28. A row said how it helps the goal in one line, and a ticket did
not say it at all. Now an important ticket states a chain, and `tools/tickets.py` follows it to the
user's words for the end goal.

## The design, and why

| Question | Decision | Reason |
| --- | --- | --- |
| Where does the chain stand? | In the table under `## Tickets`. The Ticket cell says what is produced, and two new columns, `Used by` and `Lost without it`, hold the other two parts | The breakdown is written there. A third column for the product would ask for the Ticket cell twice |
| What may use a ticket? | Any ticket or row of the plan, or a part of the end goal by its name in `## Overview` | These are the names that a plan already has |
| How does a whole row state its chain? | As before: "In plain words" and "Why it is needed" in `## At a glance`, and its part in `## Overview` | `plan_map.py check` already refuses a row that lacks one of them, so `tickets.py start` adds no second refusal |
| Where does the chain end? | At the quoted lines under "The end goal" in `CLAUDE.md`, reached through a part of the Overview | The user confirmed the parts, and only the user changes the sentence |
| Several users? | Each must exist, and one that leads to the goal is enough | A second user that is marginal, and so states no chain, takes nothing away |
| A marginal ticket? | It may leave both cells empty. A user that it does name must exist | The chain is asked of important work, and a wrong name is an error anywhere |
| An earlier plan? | A table without both columns is read as before, and no chain is asked. A plan without a table is not touched | A project that updates in the middle of its work is not stopped |

## What was run

- **By hand, in a generated project.** Row 2 of the plan that Copier writes was broken down into two
  tickets. `by-hand.txt` holds what the tool printed for a good chain, for a user that does not
  exist, for a circle and for a whole row.
- **The mutations.** `mutate.py` takes the check back one part at a time; `mutate-output.txt` names
  the tests that fail for each part.
- **The merge of an update.** `PLAN.md` was merged with `git merge-file`, which stands in for
  `copier update`. A plan without tickets merges cleanly, from v0.0.2 and from the version before
  this change. A plan that holds tickets gets one conflict at the header of the table, and either
  side of it is a table that the tools read once its lines have the cells of that header.

## Limits

- **No live run.** No agent has written a chain at a breakdown, and no plan critic has judged one.
- **A true chain is not checked.** The tool finds names and links. "No result would be recorded"
  passes also when it is wrong. The critic and the user are asked to judge it.
- **A breakdown after the approval is judged by nobody.** It needs no approval, so neither the critic
  nor the user has read its chains. Task 3.4 decides who approves a breakdown.
- **The two columns can be left out.** The table then counts as an earlier one. The critic is told
  to name that in a new plan.
- **The order is not checked.** A ticket may name a user that ends before it starts (L27).
- **A dead end does not stop a chain.** `chain` prints the state of each row on the way, and a
  dropped row does stop it (L28).

## Run it again

```bash
uv run --no-project --with pytest python diagnostics/goal-chain/mutate.py
```
