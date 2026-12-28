# Long runs: a goal, a dispatcher rule and tickets in worktrees

Tried on 2026-12-28 with Claude Code 2.1.358 and Sonnet 5.6. The question was whether a session
that starts from a goal keeps working over several turns with no message from a person, and
dispatches more than one subagent without being told to each time.

**It did.** From one prompt the session took six turns and started four subagents, three of them
at once. It then stopped for the one decision that only the user could take. After the answer it
finished all four rows.

## The live trial

`make_trial.py` generates a project with an approved plan of four small setup rows: a table, a
table that a 90-second background process writes, a join that waits for both, and a label that
only the user can choose. The prompt was the line that `tools/tickets.py goal` prints.
`trial-output.txt` is what `read_trial.py` reads from the recorded sessions.

| What was asked for | What was seen |
| --- | --- |
| The session starts its own next turn | Run 1: five more turns after the first, each started by background work that had ended. Run 3: three more turns, each started by `/goal` |
| It ends when the checks pass or the budget ends | `RUN DONE` in run 2, `RUN SPENT` at turn 4 of 4 in run 3, `RUN WAITS` in run 1 |
| Agents are dispatched by rule | Rows 1, 2 and 4 at once in the first turn, and row 3 as soon as rows 1 and 2 were merged |
| Agents do not collide | Each worked in its own worktree. The lead resolved one merge conflict, in the plan table |
| A ticket that waits for a job pauses | Row 2 paused, one background `watch` waited, and the same agent was woken at the end |
| A stop becomes a question, and its answer wakes the same ticket | Run 2: the agent of row 4 was woken with the label |
| A follow-up reopens the ticket | Run 2: the agent of row 1 was woken, and no new agent was started |

Run 3 exists because runs 1 and 2 never needed the evaluator of `/goal`: it is skipped while an
agent or a watch runs, and there the end of that work starts the next turn. So run 3 told the
session to run only the check and to start nothing. The evaluator judged the goal as not met
three times, and as met at `RUN SPENT`.

## The checks

- `mutate.py` removes one check at a time from `tools/tickets.py` and the three guards. The
  tests caught 20 of 20 (`mutate-output.txt`). The first round caught 19: no test ended a
  reopened ticket and then edited its code again. That test was added.
- The generation tests found that `tools/outer_folder.py` did not offer the new agent to a
  session opened in the folder around the project. It does now.
- Reading the guards showed that an edit in a linked worktree passed all three of them, because
  each judged a path against the lead's checkout only. Each now judges a file in the checkout
  that holds it.

## What this does not show

- The runs took minutes, not hours, on small setup rows. No usage limit was reached and no
  compaction happened.
- No real scheduler was used. `squeue` is covered by a stand-in in the tests, and the wait of
  the live trial was a shell condition.
- No scientific row, review or load-bearing row was part of this trial. A later one ran an
  exploratory and a load-bearing reportable row with their reviews: `diagnostics/scientific-rows/`.
- The trial was run once for each case, with one model.
- The session was started with `claude -p`. The interactive form was not tried.

## Run it again

```bash
uv run --with copier python diagnostics/long-runs/make_trial.py <new folder>
cd <new folder>
claude -p "$(python3 tools/tickets.py goal)" --permission-mode auto \
    --output-format stream-json --verbose > run.jsonl
python3 <this repository>/diagnostics/long-runs/read_trial.py run.jsonl
uv run --with pytest python diagnostics/long-runs/mutate.py
```
