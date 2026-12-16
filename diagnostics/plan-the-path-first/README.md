# The user agrees on the whole path before any step is worked out

A user of the template said that the agent should first map out the path that they envision, and
then work on each step. They also asked for the budget, the plan on the map and the approval
of the resources in one clear order. This folder records the change to `/plan-project` and its
trial. It is not copied into generated projects.

## What changed

| Before | After |
| --- | --- |
| The agent worked out every step, and the user saw the plan at the end | The agent draws an outline of the path on the map, asks what would change it, and revises it until the user confirms it. The details come after that |
| The plan had two states, `draft` and `approved` | It starts as `outline`. The map then asks whether this is the path, and the approval command refuses |
| The approval covered the plan, and the cost was spread over its rows | The agent shows the estimated total and each run beside the budget, and asks for both together. The map shows the budget |
| The user edited the status line of the plan | One command, `step_record.py approve plan --by "<name>"`, sets it. The guard denies the command to an agent |
| A result was compared with its expectation only | `/reevaluate` also says whether the path to the end goal still holds |

## Trial, 2026-12-15

`make_trial.sh` makes a project in which `/onboard` is finished, for a made-up task: a small
index that searches log files faster than `grep`. A fresh agent ran `/plan-project` on it, and
the session that made this change answered as the user.

| Turn | What the user said | What the agent did |
| --- | --- | --- |
| 1 | `/plan-project` | It drew 8 steps in the user's order, marked two runs, named the two steps that it had added and the idea that it had left out, and asked the one question that could change the path most |
| 2 | An answer that widens the task, one step moved to the end, and a new limit on size | It split one step, moved the other, put the size limit into three steps, said what the move could make out of date, and asked whether this is the path |
| 3 | The path is confirmed | It wrote the full plan with nine steps and five runs, estimated at 27 to 80 minutes against 180, with one run that has no estimate yet. It had the plan reviewed and recommended not to approve it yet, because it could not search the web |

The approval was then run on a copy of that project. Before it, the first step could not start.
The command changed two lines of the plan, the first step started without a second approval,
and the map showed the budget and no request to approve.

## Gaps that the trial found

Fixed in this change:

1. The plan page showed only the first line of a summary that runs over several lines.
2. The page asked for approval while the path was still an outline.
3. The right edge of the steps was cut off at a window width of 1280 pixels.
4. The skill did not say where the two shared first steps belong, or what an outline holds.
5. It did not say that a step which the user asked for stays on the path.
6. The lines of work and the goal from setup went out of date when the path changed.
7. A full reading check ran at each revision. It now runs once, on the finished plan.
8. A choice of the user could be locked by the approval while it was still open.
9. Nothing said what to do when the literature search cannot run, or when the user fixes the
   values that judge a result.
10. The page showed the backquotes and stars of an open decision as plain characters.

Left open, because each is a change of its own:

- Two lines of work cannot run at the same time, because one step is open at a time.
- Step 1 of the template expects a repository with a remote, and the local script that it names
  as the other choice does not exist. `tools/local_ci.py` was added afterwards
  (`diagnostics/local-ci/`).
- A ledger row has no field for the hash of the input data or for a path.
- After the second pass of the critic, nobody checks the fixes of its comments.

## Not tested

- The question prompt itself, and comments on a published map. The trial agent had neither.
- The literature search of step 4. The agent listed six scouts and started none.
- The text after the last fixes, with another fresh agent.
- A revision of a plan that is already approved.
