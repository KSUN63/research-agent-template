# The locked checks and the verify command in the worktree of a ticket

Task 2.1 of `plan.md`, 2026-12-28. The lock on committed checks and the check at the end of a
turn both looked at the lead's checkout, and the work of a ticket lies in a worktree of its own.
The agent of a ticket could therefore edit a committed test there without a word, and a ticket
could end while the project did not work.

## What was changed

| Part | Before | Now |
| --- | --- | --- |
| `guard_checks.py`, file tools | A path outside the lead's folders, or below `.claude/worktrees/`, matched no check | Judged in the checkout that holds the file, with `holding_checkout` of `_common.py`, as the other three guards do since `diagnostics/long-runs/`. Its last commit and its step records decide |
| `guard_checks.py`, shell | A relative path was read against the folder in which the shell opens, which is the lead's checkout | Read after the `cd` or the `git -C` of the command. In a subshell or a here-document, where a `cd` may not reach the next part, both folders are judged |
| A ticket reopened for a follow-up | Its record is closed, so nothing was locked | Locked again, with the checks that its registration named still open |
| `verify_gate.py` | Always the lead's checkout | The checkout in which the session works. In the worktree of a ticket it stays with the lead's checkout |
| `tickets.py end` | Record, handoff note and commit | The same, and then `tools/verify.py --fast` in the worktree. A check that fails or cannot run holds the ticket open |

**Why the gate leaves a ticket alone.** The work there is unfinished on purpose while its agent
pauses or asks, and the lead cannot correct it. The hooks documentation of Claude Code names
`SubagentStop`, and not `Stop`, as the event at the end of a subagent, so the gate does not run
for the agent either. `end` is the one place that the ticket passes once, when it claims to be
finished.

## What was run

- `mutate.py` takes the change back one part at a time; `mutate-output.txt` names the tests that
  fail for each part.
- The new `test_tickets.py` against the tools and hooks as they were before: 21 failed and 26
  passed. The 21 are the new tests, and the 26 are the tests that were there.
- `test_a_ticket_ends_only_when_the_real_verify_command_passes` in `tests/test_generate.py` ends
  a ticket of a generated project with the real command. The tests in the template use a
  stand-in for it, because the real one builds an environment.

## Limits

- **No live run.** That a session meets the guard and the gate as described is task 2.2.
- **A `cd` into a variable is not followed**, and neither is a script or `python -c`. `end` reads
  the diff through `check_locks.py`, which catches the change afterwards.
- **The lead's checkout has no lock while only tickets are in work**, because its own records say
  that no step is in work there. An edit of a check there does not reach the worktree of a ticket.
- **`end` builds the environment of the worktree** the first time, which takes a download when the
  cache of `uv` is empty.
- **The fast form runs for every ticket.** Which form a ticket needs is task 2.3,
  since done: `diagnostics/importance-checks/`.
- `stop_gate.py` and `reevaluate_gate.py` still judge the lead's checkout only (`plan.md`, L17).

## Run it again

```bash
uv run --no-project --with pytest python diagnostics/verify-worktrees/mutate.py
```
