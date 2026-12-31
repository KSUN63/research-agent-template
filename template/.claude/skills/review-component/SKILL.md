---
name: review-component
description: Start an independent reviewer that did not produce the work, is told nothing by the author and files its review itself, then verify the review. Use after implementing or changing any endpoint, before closing a step. Required by the Stop gate.
argument-hint: "[path-to-component]"
allowed-tools: Read, Write, Grep, Glob, Bash, Task
---

# Independent review

`docs/rules/working-method.md` 4.4 is the authority.

## Two rules that decide whether this is worth doing

**Dispatch a pass that did not produce the work.** Reviewing your own code checks it against
the model you built it with, and the defects are outside that model.

**Tell the reviewer nothing.** Handing a reviewer the hypothesis gets the hypothesis back
confirmed. The reviewer reads its brief from the files of the project, and you add no word
to it.

**The reviewer files the review, not you.** A record that the author of the work wrote shows
only that the author wrote it. `tickets.py end` and the Stop gate count a review when the
reviewing agent filed it with its own tool call.

## Dispatch

**Wait for the reviewer in the same turn.** A subagent's result returns only inside the turn
that dispatched it; a turn that ends while the reviewer runs loses the review, and waiting
across turns never succeeds. Dispatch it in the foreground and stay in the turn until it
returns. Do not end the turn with the step's work staged and the step not closed: when a
review cannot be obtained, record that as the gap (4.5) and close the step.

In the worktree of a ticket, commit the work first. Then print the prompt in the checkout
that holds the work:

```bash
python3 tools/review.py prompt
```

Start the agent `independent-reviewer` with exactly the printed sentence as its prompt. A
hook refuses the start with any other prompt, so that no reason and no hint reaches the
reviewer. The reviewer then runs `python3 tools/review.py brief`, which prints the end goal,
the work and its done-condition, the changed files, their state and the locked registration.
What the reviewer needs beyond that belongs in the contract, the registration or the code,
where every later reader finds it too.

Where a claim is **load-bearing, review it twice.** Start a second reviewer with the same
prompt after the first has filed. Two reviewers read differently and catch different things,
and a load-bearing row ends only with the reviews of two different agents.

## A verdict needs a record of what was tried

A pass that returns no findings has either found nothing or looked for nothing, and the two
look the same from outside. Require the same evidence of every finding and of every clean
verdict: the inputs that were tried and the checks that were run. Do not ask a reviewer for
a minimum number of findings.

## Verify the review

A reported defect states **the file, the line, and the concrete input that triggers it.** A
finding that cannot be reduced to those three is not yet a finding — send it back or discard
it. Reproduce at least the CRITICALs yourself before acting on them.

## Close it out

The reviewer has filed `docs/reviews/review-<state>.md` and a line of
`docs/reviews/receipts.jsonl`, and its last message names the record. `python3
tools/review.py status` shows what is filed for the present state.

Fix every CRITICAL. Close or accept every MAJOR **in writing, with a reason**. Write each
answer in the record below the heading `## Answers of the author`. The text above that
heading is what the reviewer filed: a record in which it was changed no longer counts, and a
hook refuses the edit. When a fix changed the work, its state changed too: print the prompt
again and start a reviewer for the new state.

A finding that the done-condition of the step does not need, such as a refactoring, a
further case or a feature, is answered "queued as Q<n>". It is added with
`python3 tools/task_queue.py add --found-in "review of <component>"` and is not fixed in this
step (`change-scope.md` 3.7).

**The state of a review.** `python3 .claude/hooks/stop_gate.py --state` prints the state that
a review is of. In the worktree of a ticket it is the state of everything that the ticket
changed, as committed, and `tickets.py end` asks for a filed review of it (`sequencing.md`
5.12). In a linked worktree where a row is worked by hand it is the state of everything that
the branch changed, committed or not. In the main checkout it is the state of the changes that
are not committed yet, so the reviewer files before the commit. When there is nothing to
review the command prints no state.

The Stop gate is cleared only by a review that a reviewer filed for the present state. An edit
of the work after the review changes the state, and then a reviewer looks at that change too.
Never write a record or a receipt by hand, and never copy one from another state: the check of
the receipts shows each line to the reader of the pull request.

Commit the record and `docs/reviews/receipts.jsonl` with the step, so the reader of the pull
request can open both.

## Do not

- Soften a finding because you disagree. Argue with it in writing instead.
- Re-run the reviewer until it agrees with you.
- File a review, write a receipt or add a word to the reviewer's prompt.
- Close a step with an open CRITICAL.
