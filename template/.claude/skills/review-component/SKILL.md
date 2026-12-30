---
name: review-component
description: Dispatch an independent reviewer that did not produce the work and is not told the author's conclusion, then verify the review itself. Use after implementing or changing any endpoint, before closing a step. Required by the Stop gate.
argument-hint: "[path-to-component]"
allowed-tools: Read, Write, Grep, Glob, Bash, Task
---

# Independent review

`docs/rules/working-method.md` 4.4 is the authority.

## Two rules that decide whether this is worth doing

**Dispatch a pass that did not produce the work.** Reviewing your own code checks it against
the model you built it with, and the defects are outside that model.

**Do not tell the reviewer your conclusion.** Handing a reviewer the hypothesis gets the
hypothesis back confirmed. Give the code, the contract and the question — never the
rationale.

## Dispatch

**Wait for the reviewer in the same turn.** A subagent's result returns only inside the turn
that dispatched it; a turn that ends while the reviewer runs loses the review, and waiting
across turns never succeeds. Dispatch it in the foreground and stay in the turn until it
returns. Do not end the turn with the step's work staged and the step not closed: when a
review cannot be obtained, record that as the gap (4.5) and close the step.

Use the Task tool with the `independent-reviewer` agent, supplying the contract from
`contracts/capabilities.json`, the code path, the test path, and the end goal. Add the
question the work was meant to answer. Add nothing about why any choice was made.

Where a claim is **load-bearing, review it from more than one angle.** Correctness, and
whether the evidence supports the claim, are different reads and catch different
things — run both, as separate passes.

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

Fix every CRITICAL. Close or accept every MAJOR **in writing, with a reason**. When a fix
changed behavior, dispatch the reviewer again on the changed files.

A finding that the done-condition of the step does not need, such as a refactoring, a
further case or a feature, is answered "queued as Q<n>". It is added with
`python3 tools/task_queue.py add --found-in "review of <component>"` and is not fixed in this
step (`change-scope.md` 3.7).

Then write the record to `docs/reviews/<component>-<date>.md`. A session that shares the
folder may be refused writes under `.claude/`, so records are not kept there:

```bash
python3 .claude/hooks/stop_gate.py --state
```

In the worktree of a ticket, commit the work first and run the command there. It prints the state of
everything that the ticket changed, as committed, and `tickets.py end` compares the record with it
(`sequencing.md` 5.12). In a linked worktree where a row is worked by hand it prints the state of
everything that the branch changed, committed or not. In the main checkout it prints the state of
the changes that are not committed yet, so write the record before the commit. When there is
nothing to review it prints no state.

The record holds, in this order: the line `reviewed-state: <hash>` that the command prints, a line
`reviewed-by: <id>` for each reviewer, with the id that the subagent tool returned, the files that were reviewed, the question that the reviewer received, each finding with
its severity and its answer, and the list of what the reviewer tried. The Stop gate is
cleared only by a record that holds the hash of the present state of the changed files. An
edit after the record was written changes the hash. Then the reviewer looks at that change too,
and the record gets the new hash. Never copy a new hash into the record of an older review.

The record is committed with the step, so the reader of the pull request can open it.

## Do not

- Soften a finding because you disagree. Argue with it in writing instead.
- Re-run the reviewer until it agrees with you.
- Close a step with an open CRITICAL.
