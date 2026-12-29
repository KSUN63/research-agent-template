# The verify command by importance, and the full form before a run is done

Task 2.3 of `plan.md`, 2026-12-28. Until now every ticket ended on `tools/verify.py --fast`,
whatever its row was worth, and `RUN DONE` said only that the rows were settled and merged.

## What was changed

| Part | Before | Now |
| --- | --- | --- |
| `tickets.py end` | The fast form for every ticket | The fast form for a marginal row, and the full form for any other, one that states no importance included. The lead's plan and the plan of the worktree must both say marginal |
| What counts as a pass | Exit code 0 | Exit code 0, a last line that starts with `RESULT  PASS`, and the same clean commit before and after. A run over two hours is a failure |
| `tickets.py verify` | — | Runs the full form in the lead's checkout, and records the commit and the answer in `.local/verified.json` and the output in `.local/verified.txt` |
| `tickets.py check` and `next` | `RUN DONE` once every row is settled and merged | The same, and a recorded pass for the present commit of a clean checkout. Otherwise `RUN CONTINUES` with the reason, or `RUN SPENT` when the budget is used |

**Why `check` does not run the full form itself.** It runs at every turn, and decision 5 of
`plan.md` keeps the full suite away from that. A client also limits how long a command may run
in the foreground, and a `check` that is cut off prints no verdict at all. The recorded answer
lets the lead run the check in the background, and a failure is not run again until something
changed.

## What was run

- `mutate.py` takes the change back one part at a time; `mutate-output.txt` names the tests that
  fail for each part.
- `test_a_ticket_ends_only_when_the_real_verify_command_passes` in `tests/test_generate.py` ends
  a ticket of a generated project with the real full form, merges it, and reaches `RUN DONE` after
  a real `tickets.py verify`. The tests in the template use a stand-in for the command.

## Limits

- **No live run.** That a lead runs `verify` in the background when `next` asks for it was not
  seen, and neither was an agent that follows the recipe of `row-worker.md` for a slow `end`. The
  commands of that recipe are tested by script.
- **A failure that no ticket can correct** keeps the run open until its budget is used, or until
  the user ends the goal. No verdict says that only the user can correct it.
- **The record is a file that an agent can write.** It is in `.local/`, and nothing signs it.
- **The time limit stops `verify.py` and not what it started.** A test that hangs may go on
  after the failure is reported.
- **A commit after the pass needs a new one**, also when it holds only the report of the run.
  The lead therefore checks first and writes the report afterwards.

## Run it again

```bash
uv run --no-project --with pytest python diagnostics/importance-checks/mutate.py
```
