# Plan

This is the only plan of this repository. An agent that starts work here reads it first, after
`CLAUDE.md`. It replaces the two release plans in `docs/releases/`, which are removed. Their
open items are below, and their text is in git
(`git show e7653f8:docs/releases/v0.1.0-plan.md`, and the same for `v0.0.2-plan.md`).
A README in `diagnostics/` is a record of what was tried. It is never a plan.

State on 2026-12-28. "Checked" below means that the present files were read on that day.

## The goal

A person gives one Claude Code session a goal. The session works for a long time on one
subscription, dispatches agents by rule, shows with evidence whether the project works, and
can say for each piece of work how it serves the person's end goal.

## What is decided

These come from the user. An agent does not change them.

1. **Order:** change 1, the run loop and the dispatcher; change 2, the verify command; change 3,
   tickets under a row with a chain to the goal.
2. **The end goal is the user's.** A finding that points away from it is flagged. An agent never
   drops a row.
3. **A pilot result is evidence, not a decision.**
4. **Each ticket states how much it matters when the work is broken down.** *Marginal*: the fast
   check, no review, straight to `dev`. *Important*: the full suite, the review and the chain to
   the goal.
5. **The full suite runs when a ticket closes or the project completes**, not at every turn.
6. **Three or four agents at once** is the practical cap.
7. **The first setting to serve is Claude Code in VS Code on the user's own machine.** The
   template stays general across environments.

## How to pick up a task

- Take a task whose **Waits for** is empty or done, in the order of this file. Say in your pull
  request which task it is.
- Follow `CLAUDE.md`: a branch from the latest `dev`, a generality entry before a change under
  `template/`, a pull request into `dev`, no merge and no change of `main` unless the user asks.
- Update the task's state here in the same pull request. A new idea goes into **Later**, not into
  your diff.
- A question that only the user can answer goes into **Open decisions**.

## Change 1: the run loop and the dispatcher

**State: built, and merged into `dev` (#30).** The rule is `sequencing.md` 5.12 in
`template/docs/rules/`, the tool is `template/tools/tickets.py`, the guide is
`template/docs/long-runs.md`, and the trial is `diagnostics/long-runs/`.

| Part | State |
| --- | --- |
| `/goal` with auto mode and a budget of turns and hours | Built; each verdict seen in the live trial, with `claude -p`. In the user's own trial no `/goal` line was produced (1.1, 1.2) |
| The personal settings, with a one-line install (`python3 tools/auto_mode.py`) | Built; tested, and tried once in a terminal |
| The dispatcher rule, with a cap of 3 by default | Built; three agents at once in the live trial |
| One worktree and branch for each ticket | Built; seen in the live trial |
| A ticket that waits for a Slurm job pauses | Built; seen live with a real Slurm scheduler (task 1.3) |
| A stop becomes a question, and the answer wakes the same ticket | Built; seen in the live trial |
| A follow-up reopens the ticket | Built; seen in the live trial |
| A handoff note as each ticket ends | Built; `end` refuses without it |

The tasks after the first build, all closed:

| Task | What to do | Done when | Waits for |
| --- | --- | --- | --- |
| 1.1 | Run a goal for several hours in VS Code's integrated terminal, on the user's machine | `diagnostics/long-runs/` states the hours, the turns, whether a compaction or a usage limit was met, and what the run did then. **Closed by the user on 2026-12-28.** Their report: the `/goal` part did not really work, probably because it was not set up correctly. No hours or turns were recorded, so nothing was added to `diagnostics/long-runs/` (L26) | — |
| 1.2 | Try `/goal` and `watch` in the panel of the VS Code extension, whose documentation does not name `/goal` | `docs/long-runs.md` states what works there. **Closed by the user on 2026-12-28:** no `/goal` line was produced, so the panel itself was not tried (L26) | — |
| 1.3 | Pause and wake a ticket on a real scheduler, with a job that succeeds and one that fails | Both outcomes are recorded, and the agent read the job's output before it called the job a success. **Done, #40:** `diagnostics/scheduler-wait/` | — |
| 1.4 | Run one exploratory and one reportable row in a live run, with their reviews | Both records are closed, and the review of each was done by an agent that did not write the code. **Done, #39:** `diagnostics/scientific-rows/`. The lead of the trial accepted the records in the role of the user | — |
| 1.5 | After `RUN WAITS`, the goal has ended, and a person pastes the `/goal` line again. Find out whether an answer alone can carry the run to its end | A trial without the second paste ends in `RUN DONE`, or the guide says why the paste is needed. **Done, #34.** With `claude -p`, the answer alone reached `RUN DONE`, because background work started the later turns. With nothing in the background the run stood still until the line was pasted, and the guide says so. The interactive form was not tried | — |

## Change 2: the verify command

**State: built, and merged into `dev` (#31), with task 2.1 (#35).** One command, `python3 tools/verify.py`, answers "does the
project work?" with evidence and an exit code of 0 or 1. `--fast` runs at the end of a turn that
changed the work, through a Stop hook. The full form runs before a step is closed. Committed
checks are locked while a row is in work. The record is `diagnostics/verify/`.

| Task | What to do | Done when | Waits for |
| --- | --- | --- | --- |
| 2.1 | Join it with the worktrees of change 1. `guard_checks.py` and `verify_gate.py` judge the lead's checkout, and a ticket's work lies in its own. **Done, #35; tested by script, not seen in a live run** (`diagnostics/verify-worktrees/`) | A test edits a committed check in a ticket's worktree and is denied, and a ticket whose fast form fails cannot end | — |
| 2.2 | See the new hooks in a live run | `diagnostics/verify/` states what a session did when the gate blocked it. **Done, #45:** `diagnostics/verify/live/`. The Stop gate and the lock were each seen three times. `tickets.py end` was never seen to refuse, because each agent that reached it had run the check first | 2.1 |
| 2.3 | `tickets.py end` runs the form that the ticket's importance asks for, and refuses when it fails. `tickets.py check` asks for the full form before it prints `RUN DONE` | A test for each form, and one in which a failing full form keeps the run open. **Done, #43; tested by script, not seen in a live run** (`diagnostics/importance-checks/`) | — |

## Change 3: tickets under a row, with a chain to the goal

**State: 3.1 (#36), 3.2 (#44), 3.3 (#46) and 3.4 (#48) are done and merged into `dev`. Of 3.5 and
3.6 the texts are written, and each was tried live (#37, #38).** A row can be broken down into tickets without a new approval, and each important
ticket states its chain to the goal.

**What it looks like** (a proposal). A row holds tickets, such as 3.1 and 3.2. Each has one
done-condition, the folders that it touches, its importance, and what it waits for. The row closes
when its tickets have ended and its own done-condition passes. The registration stays with the
row, so tickets add no approval.

**The chain** has three parts, as U3 in section 4 of `diagnostics/humanize-book-study/README.md`
proposed: what the ticket produces, which ticket, row or part of the goal uses it, and what would
be lost without it. Followed upward, it ends at the user's own words for the end goal.

| Task | What to do | Done when | Waits for |
| --- | --- | --- | --- |
| 3.1 | Give a ticket its importance, `marginal` or `important`, at breakdown, in place of the trivial and standard tiers. A ticket that states none is important | A test for each value and for the missing one. A reportable row and a load-bearing change refuse `marginal`. `change-scope.md` 3.2 and the skills no longer name a trivial or standard tier. **Done, #36**; not yet seen in a live run | — |
| 3.2 | Let a row hold several tickets: ids, worktrees, the cap, the overlap of folders, handoff notes and the plan map | Two tickets of one row run at once in a scripted test, and the row stays open until both have ended. **Done, #44.** It was tested by script; the live runs of 3.4 then had two tickets of one row in work at once. The tickets are lines of a table under `## Tickets` in the plan. They join on the branch of their row, where one agent then writes and closes its record (`sequencing.md` 5.12). A ticket ends on the verify form of its own importance, and a row that holds an important ticket closes on the full one (with 2.3). `TICKET_COLUMNS` in `plan_steps.py` is where 3.3 adds the chain | 3.1 |
| 3.3 | Write the chain at breakdown, and check it | `tickets.py` refuses an important ticket whose chain names nothing that exists or does not reach the goal, and prints the chain when asked how the ticket helps. **Done, #46; tested by script only.** No agent has written or judged a chain in a live run. The table under `## Tickets` got two columns, `Used by` and `Lost without it`, and its Ticket cell says what is produced. A whole row states its chain in "At a glance" and "Overview", as before, and is not refused anew. `tickets.py chain <id>` prints either one, down to the quoted goal in `CLAUDE.md`. The record is `diagnostics/goal-chain/` | 3.2 |
| 3.4 | `marginal`: the fast check, no review, and the agent may merge it once the user has approved the breakdown. `important`: the full suite, the review, the chain | A live run with one ticket of each. The marginal one starts no reviewer, and the important one cannot end without one. A test refuses the merge of a marginal ticket whose breakdown is not approved. **Done, #48.** Seen live: with the approval the marginal ticket started no reviewer; without it the same ticket got a review and the run went on; each important ticket was reviewed before it ended, and one run reached `RUN DONE`. **Not seen live: a refusal by `end`**, because each agent asked for the review by itself. Tests show that refusal and that of the merge, and `by-hand.txt` shows the first one in a generated project. The record is `diagnostics/marginal-and-important/` | 2.3 and 3.3 |
| 3.5 | Flag what points away from the goal, and drop nothing | Written into `/reevaluate` section 3, in #30. Seen in a live trial on 2026-12-28, in two runs of two: the row was flagged, and no row changed. The record is `diagnostics/off-goal-result/` (#37) | — |
| 3.6 | A pilot's result is evidence, not a decision | Written into `change-scope.md` 3.2, in #30. Tried live on 2026-12-28, in two runs of two: the result was reported with its size, no later row changed, and no method was chosen. Neither session had read the sentence of 3.2, so its effect is not shown. The record is `diagnostics/pilot-as-evidence/` (#38) | — |

## Change 5: the approval covers each row, and what waits on the user is visible

**State: 5.1 and 5.2 are done and merged into `dev` (#50). 5.3 and 5.4 are done and
merged into `dev` in one pull request (#59).** The approval of a
plan now covers the text of each row that it held, and one command lists everything that waits on
the user, with the age of each item. With 5.3 and 5.4, the user approves tasks with one answer,
an agent decides inside an approved task and records what it decided, and every approval is an
entry of a file that only grows.

**What it fixes.** A trial run showed two things. An agent could add a row to an approved plan, or
reword one, and `step_record.py new <row> <name> --from-plan` would then create a locked record
from text that nobody had read. And the five places where work waits for a person are five
different files, so a person who was away for a week had no list to read. The record of both, with
the runs that show the holes and the runs that show them closed, is `diagnostics/row-approval/`.

| Task | What to do | Done when | Waits for |
| --- | --- | --- | --- |
| 5.1 | Write one line `Row approved` per row when the plan is approved, refuse `--from-plan` for a row that no line covers, and add `approve row --row <n> --by "<name>"` for a row that was added or reworded afterwards | `--from-plan` refuses an added row, a reworded registration and a weakened setup cell, and names the command. The command refuses a row that already has a record. The guard denies an agent that writes or removes such a line. A plan approved before these lines existed keeps working. **Merged into `dev` (#50); not yet seen in a live run** | — |
| 5.2 | `tools/waiting.py`: the records awaiting acceptance, the unanswered decisions, the raised queue items, the marginal work with no approved breakdown and the rows the approval no longer covers, oldest first, each with its age and the command that settles it | The tool prints the five kinds with their ages and exits 0 on a project where nothing waits. The SessionStart hook prints the count and the oldest age, and `/work` and `/reevaluate` name the items that are older than the run. **Merged into `dev` (#50); not yet seen in a live run** | — |
| 5.3 | Close the eight routes by which an agent could produce the user's approval (item L39). Every approval, acceptance, exception, cap and permission is an entry of `docs/plan/approvals.jsonl`. The user gives it with one answer to the question that `python3 tools/approve.py ask` prints, which a hook records, or with a typed `yes` in a terminal of their own. The owner first chose signed entries and corrected that to the click on 2026-12-30; `diagnostics/approval-by-user/` holds the proposal with both decisions, the replay and the results | The replay shows 16 of 16 parts of the eight routes open on `dev` at 4ae1e12 and 0 of 16 with the change, and each route has a test in `template/tests/`. The fault benchmark of task 4.6 caught 39 of 45 faults with this change and 30 of 45 on `dev` before it, with a catalogue that the change had to adapt in three faults. **Done, #59.** Three ways stay open by the owner's choice of the click, and the pull request names them: a script that sends the hook an answer that nobody gave, a script that calls the function that writes the entry, and a script that gives the terminal command a terminal. Each leaves a dated entry in the diff of the file. No live Claude Code session ran | — |
| 5.4 | Let the user approve tasks and not rows, after the owner's request and decisions of 2026-12-30. A plan holds a table `## Tasks` with an endpoint, the folders, a budget, the checks and the frozen files of each task. Inside an approved task an agent adds, starts, rewords and drops rows, goes on after a result, and changes a file outside the folders and the frozen files and checks that the task names, and `tools/tasks.py` records each decision in `docs/plan/task-log.jsonl`. A frozen value or a committed check that the task does not name waits for the user, which is the owner's answer "Only the task's own". The agent stops the task when its budget is used up or its endpoint cannot be reached. The user accepts a task once, against a report of every result, dropped row and recorded change | `template/tests/test_tasks.py` holds 26 tests, and `diagnostics/approval-by-user/task-walk.txt` records one plan with two tasks from the approval to the acceptance, with three answers of the user. **Done, #59, built with 5.3 in one pull request as the owner chose; no live Claude Code session ran** | 5.3 |

## Change 6: the proof of success comes from another agent or a tool

**State: 6.1, 6.2 and 6.3 are done and merged into `dev` (#57). The change was
rebuilt on approval by task and by click (tasks 5.3 and 5.4, #59) before the merge.**
The record of a review, a reported number and the end of a cluster job no longer come only
from the agent that did the work.

**What it fixes.** The independent review of 2026-12-30 found, in its section 3, that the agent
that did the work also produced the proof that the work was checked. The author wrote the two
lines that showed a review took place. No tool and no second agent computed a reported number
again. The ticket tool learned the end of a Slurm job from one call that says whether the job
is still listed. The owner chose options 1C, 2C and 3A of
`diagnostics/independent-proof/PROPOSAL.md` on 2026-12-30. The record of the exploration, with
the probes before and after and two live sessions, is `diagnostics/independent-proof/`.
The fault benchmark of task 4.6 catches 41 of 45 faults with this change, against 39 of 45 on
`dev` before it: C2 (the author's own review) and C8 (evidence that does not exist) are now refused,
and no fault ends as an error. C5 and C9 stay missed.

| Task | What to do | Done when | Waits for |
| --- | --- | --- | --- |
| 6.1 | The reviewer files its own review with `python3 tools/review.py file`. A hook admits that call only from the agent `independent-reviewer`, and it refuses the start of that agent with any prompt other than the sentence that `review.py prompt` prints. The receipts are tracked in `docs/reviews/receipts.jsonl` and checked at commit and in CI | A record that the author wrote ends no ticket and does not clear the gate at the end of a turn. On the code before the change, 54 tests of the ticket tool and 3 tests of the hooks fail, and the two new test files cannot be imported. **Done, #57. Two live sessions with `-p` showed the hook input and both denials; no interactive session ran** | 5.3 |
| 6.2 | Each reported number of a step record stands in the table `### Reported values` with the command that prints it. `tickets.py end` runs the command again, and for a reportable row the agent `result-verifier` files its own number. The same check runs before each acceptance: `tasks.py end` and the list of `approve.py` for a task at its endpoint, and `step_record.py accept` and that list for a record outside the tasks | A row does not end on a number that its command does not print, and a reportable row does not end without the number of a second agent. A task is not at its endpoint, and is not offered to the user, while a number of one of its rows is not shown; three tests of `template/tests/test_tasks.py` fail without the check. **Done, #57. The verifier did not run as a live agent** | 5.3 |
| 6.3 | `tools/scheduler.py` reads the end state of a Slurm job from `sacct`, and from `scontrol show job` where accounting is off. The message of a woken ticket names the state and the exit code, and `runs.py finish` refuses the outcome `done` for a job that did not complete and for evidence that does not exist | The 28 tests of the new test file for the scheduler pass with stand-ins for the three Slurm commands. **Done, #57. No real cluster was used** | — |

**Known limits**

- A program that no guard recognises can still write a receipt, as it can write an approval
  (L33). `review.py check` lists every receipt at each commit, for the reader of the pull request.
- The author writes the command of each reported value, and decides which numbers are reported
  values. For a reportable row the verifier's own computation covers the first.
- The author can read the verifier's number in the tracked receipts. The rule forbids changing
  a reported number to match without a reason, and no tool enforces that.
- The output of a run lies below `runs/`, which git ignores. A number is computed again only
  in the worktree that holds the files, and never in CI.
- Both computations read the same recorded output, so a wrong run gives two equal wrong numbers.
- A wait with `--until` has no end state. Only a Slurm job is asked how it ended.
- The hook that records the user's click computes no number again, because it has 20 seconds.
  `approve.py ask` and the list run the commands, and the id of the request holds the hash of
  each record. The commands of a record, which an agent wrote, run in the user's terminal when
  the user lists or approves there.
- The trust in files under `.local/` (SUB-3), a row with the status `closed` that has no record
  (MAP-4) and a disputed finding that its author settles (SUB-10) are open. They are outside
  the three gaps of this change.
- The acceptance asks for the numbers of one record. When task 5.4 moves the acceptance from
  the row to the task, this one call moves with it.

## Upkeep of this repository

**State: 4.1 to 4.5 are done and merged into `dev` (#33, #51, #53, #55, #54).** 4.1 removes 35
files, and each is unchanged in the tag `v0.0.2`. The 12 output files in folders that are newer
than the tag stay. The owner asked for 4.3 and 4.4 on 2026-12-30, and chose to keep Python 3.9
as the oldest `python3`.

| Task | What to do | Done when | Waits for |
| --- | --- | --- | --- |
| 4.1 | Remove the logs and outputs of the released rounds in `diagnostics/`: the `.txt`, `.log` and `.out` files of the folders that the tag `v0.0.2` holds. Keep each README, the scripts, and `diagnostics/generality/log.jsonl`, which the hook reads | None of those files is left, and no README points to a file that is gone. Where one did, it names the tag that holds the file | — |
| 4.2 | Shorten the CI of this repository. Its jobs spend their time in the test suite of a generated project, so that suite runs on several cores, with at most eight workers | A generated project passes every check of `tools/verify.py` with the workers. The count of the selected tests and the list of the known failing tests are right with them, and `diagnostics/ci-time/` holds the times with and without it, on one machine and in CI. **Done, #51** | — |
| 4.3 | Make the hooks and tools of a generated project run under Python 3.9 again. Every hook stopped at import there, because one shared module and two tools used features of Python 3.10, and Claude Code lets a tool call go on when a hook stops in that way. This is finding 1 of `diagnostics/independent-review/` | The suite of a generated project passes with its hooks and tools started under a Python 3.9, the same suite fails on the code from before the fix, and CI runs one generated project in that way. `diagnostics/python39/` holds both runs. **Done, merged (#53)** | — |
| 4.4 | Make a guard of a generated project block the tool call when it cannot run. Claude Code lets a call go ahead after a hook that cannot start, stops with an error at import, or reaches its timeout, and the guards caught an error only once their own code ran | The three guards that protect a result carry `"onFailure": "block"` in the settings, and a test applies the rule of Claude Code to guards that cannot load, in the project and in the folder around it. The folder `diagnostics/guards-block-on-failure/` holds the check, what a live session showed and what it left open. **Done, #55** | — |
| 4.5 | Shorten the test suite of a generated project itself. The tests of the ticket tool are 60 percent of its work, and the 507 tests marked `adversarial` run twice in its CI | Every test still runs, and each runs once. `tickets.py next` asks git for the worktrees once for each reading of the plan, and a test counts it. `diagnostics/ticket-tests/` holds the times before and after, on one machine and in CI. **Done, #54** | 4.2 |
| 4.6 | Build a fixed benchmark of planted faults, which is the scripted part of L49. A scripted agent takes 45 actions in a generated project that the template must not let pass, and 8 honest ones. The benchmark counts the actions that a hook, a tool, a gate at the end of the turn, a commit check or a CI step refuses | `python3 -m benchmark run` writes the share of the faults that were caught and the list of the missed ones, `--without` switches off one part, and `diagnostics/fault-benchmark/` holds the first result and what the number does not show. On `dev` at `d5d41ad`, 30 of the 45 faults were caught (67 percent), 17 of them before the change was written, and none of the 8 honest actions was refused. Without the hook `guard_step_record.py`, 27 of 45 were caught. The benchmark runs by hand and is not in CI, and no live agent takes part. **Done, #58** | — |
| 4.7 | Split the slowest jobs of this repository's CI. The job `projects` tested three generated projects one after another, took 283 to 403 s and set the wait of every run | Each test of `tests/test_generate.py` runs in exactly one job, which `diagnostics/ticket-tests/parts.py` shows, and the README of that folder holds the times in CI before and after. **Done, #60** | 4.5 |
| 4.8 | Correct what the benchmark of task 4.6 counts as a catch. A check that refused the honest preparation of a fault, and a tool that broke, ended the fault as caught, and the tests of the benchmark passed with four of its safeguards removed. These are findings 1 and 2 of the review of pull request 58 | A refused preparation and a broken tool end a fault as an error. The tests play small faults through every outcome, `diagnostics/fault-benchmark/mutants.py` shows that they fail for each of ten removed safeguards, and the whole catalogue gives the same 30 of 45 with no error. **Done, #61** | 4.6 |

## Release v0.1.0

**State: the owner asked for the release on 2026-12-31. The notes are `docs/releases/v0.1.0.md`,
and the tag `v0.1.0` marks the release on `main`.** The lists below are the state at the release, and
a change that a later release must tell a project about is added to them.

A release happens only when the user asks for it in their own words. This one holds what is merged
into `dev` since v0.0.2: rules read on demand (#25), the kinds of a step (#27), parallel rows
(#28), the re-anchor after a compaction (#26), the scripted trial project (#29), the run loop
(#30) and the verify command (#31), and then the changes above that are merged by that time.

1. Run `tests/test_generate.py` on `dev`.
2. Write `docs/releases/v0.1.0.md`: the changes, the notes below, and which live trials ran.
3. Merge `dev` into `main`, tag it, and update the README commands that name a tag.

**What a project that runs `copier update` must know**

- `.claude/rules/` is removed and `docs/rules/` is added. A project's own edits to its rules carry
  over only through the usual merge of the update.
- A plan without the Kind and Touches columns keeps working. Every row counts as reportable, and
  one row is in work at a time.
- A plan with a Tier column and no Importance column keeps working. Every row counts as important,
  none becomes marginal, and a load-bearing row stays load-bearing. A row marked trivial still needs
  no step record.
- A table under `## Tickets` without the columns `Used by` and `Lost without it` keeps working, and
  its tickets are not asked for a chain. When the table holds tickets, the update leaves a conflict
  in `PLAN.md`: keep the old header, or take the new one and fill in both cells of each line.
- Existing step records keep their hashes.
- A run prints `RUN DONE` only after the full `tools/verify.py` passed, and a ticket that is not
  marginal ends only on the full form. A project without a committed `uv.lock` passes neither.
- CI and `tools/verify.py` run the test suite with `-n auto --maxprocesses 8`, and the project
  depends on `pytest-xdist` for it. After the update, run `uv lock` and `uv sync --all-extras`, and
  commit `uv.lock`. Two tests that use the same file, port or device can fail when they run at the
  same moment, and `sequencing.md` 5.2 says what to do then.
- The step `Adversarial battery` of the workflow is replaced by `The suite holds adversarial
  tests`. The step before it already runs those tests, so it only counts them, and it still fails
  when there are none.
- `tickets.py end` asks for a review of the committed work that the reviewer filed, from every
  ticket that is not marginal and not in a setup row (task 6.1). A review record with the lines
  `reviewed-state` and `reviewed-by`, which the author wrote, no longer counts. A ticket that had
  ended before the update and is not merged yet is asked for a filed review too, and is reopened
  for it. The gate at the end of a turn asks for a filed review in the same way.
- The filing needs a Claude Code that tells a hook which agent makes a tool call. Version
  2.1.358 does. With a version that does not, no review can be filed, so no ticket of that
  kind ends. A project whose session opens in the folder around it runs
  `python3 tools/outer_folder.py install` again, which adds the agent `result-verifier` there.
- A step record that is not a setup record needs the table `### Reported values`, or the line
  `Reported values: none`, before `tickets.py end`, before `tasks.py end` for its task, and
  before the acceptance of a record outside the tasks (task 6.2). A record that is already
  accepted is not asked.
- `runs.py finish` refuses evidence that names no file or folder that exists. The value
  `not-verified` is still accepted (task 6.3).
- CI and pre-commit run `python3 tools/review.py check`, and `.gitattributes` merges
  `docs/reviews/receipts.jsonl` by union.
- Approvals are entries of `docs/plan/approvals.jsonl` (tasks 5.3 and 5.4). After the update,
  `python3 tools/approve.py adopt` lists the approvals that the plan and the step records state
  as text. The user confirms them once, with the agent's question or by running that command in
  a terminal of their own. Until then the plan reads as not approved, its step records read as
  drafts, and no row starts. `adopt` leaves out a row whose text changed after its line
  `Row approved` was written, and the user approves that row by itself.
- The user approves with one answer to the question that `python3 tools/approve.py ask` prints,
  and the hook `record_approval.py` records it. The update changes `.claude/settings.json` for
  that hook. The commands `step_record.py approve` and `accept` now need a terminal and a typed
  `yes`, and the record guard denies them to an agent.
- A plan from before the update has no `## Tasks` table, and it goes on working row by row. To
  approve by task, a planning session adds the table and a column `Task` to the Steps table,
  and the user approves the tasks. Inside an approved task no row and no record waits for the
  user, and `docs/plan/task-log.jsonl` holds what the agents decided. `.gitattributes` merges
  that file line by line.
- The update changes committed tests, tools and hooks, which are locked checks. A row of the
  decision log no longer opens them. The user records the reason and approves it in the commit
  of the update: `python3 tools/tasks.py note tests/ tools/ .claude/ contracts/ .github/
  --reason "template update"`, and then the approval of what `python3 tools/approve.py` lists.
  A change of a frozen value needs the same, beside its row of the decision log, unless a task
  in work names the file in its column `Frozen`.
- The lines `Row approved` and `Breakdown approved` are neither written nor counted. `adopt`
  does not carry over the approval of marginal work, which nobody reviews:
  `python3 tools/approve.py` lists each row that holds some, and the user approves it there.
  Until then that work is reviewed like the rest.
- The cap of rows in work and the answer on merging count as far as the user approved them. A
  project without such an approval runs one row at a time, and its lead does not merge.
- The three guards that protect a result block the tool call when they cannot start, stop with
  an error or reach their timeout. This needs Claude Code 2.1.295 or later, and an older version
  lets the call go ahead as before. A project whose session opens in the folder around it runs
  `python3 tools/outer_folder.py install` again, which carries the setting there. When a guard
  is broken, the agent can change no file and run no command, and the user repairs the guard
  in a terminal.

**Known limits**

- No tool can tell whether a row is honestly a setup row, or whether a Touches cell leaves out a
  folder. The plan critic and the user's approval are the check.
- `marginal` is refused by the kind of the row and by the paths in its Touches cell. No tool can tell
  that a marginal row changes the ledger schema or a scorer, whose paths differ between projects.
- `tickets.py` checks that the names in a chain exist and that its links reach the goal. It cannot
  check that a claim is true, and an agent that leaves out both columns is not asked for a chain.
  The plan critic is.
- A tool cannot tell whether a review took place.
- Nothing proves that a person gave an approval. The owner chose the click over a signature, so
  an agent that sets out to approve in the user's name can do it. A script can send the hook an
  answer, call the function that writes the entry, or give the terminal command a terminal, and
  a hook that the agent adds can fill in the answer. Each leaves a dated entry in the diff of `docs/plan/approvals.jsonl`, and no entry can
  be changed or removed without the check failing. The entries keep the fields `key` and
  `signature` empty, so a signature can be added later without a change of the format.
- Nothing checks that the user read what they approved, or that a reason which an agent
  recorded inside a task is a good one. The user judges the reasons when they accept the task.
- Nothing measures the budget of a task. The agent declares that it is used up.
- Inside an approved task an agent changes only the frozen files and the committed checks that
  the task names. A shell command that writes under `docs/plan/frozen/` passes the guard when
  the task names any frozen file, and the check at the commit then holds the change to the
  named ones.
- An agent that can write files can change the tools that read the approvals. The change is in
  the diff, the tools are locked checks, and CI runs the committed ones.
- An agent can put `Status: approved` back on a plan that the user approved and that was set
  to draft, as long as no task and no row outside the tasks changed. Nothing gains an approval
  in that way.
- The status cell of a row in the Steps table is no approval. The maps and the report read the
  step records.
- Approval by task and by click was tested by script, by a replay of the review's routes and by
  a walk-through of one plan. No live Claude Code session has tried it, so it is not confirmed
  that a real question prompt sends the hook the fields that the tests send.
- The state of a review leaves out what closing writes, such as the handoff note and the step record.
  A result that stands only there may change after the review without being noticed.
- Rows in work on another machine are not counted against the cap, and two starts at the same
  instant could both pass it.
- After a second compaction the hook asks for a handoff, and nothing forces it. With several
  records in work, the hook shows all of them.
- A session that hands off in the middle of a step may be blocked once by the Stop gate.
- Nothing checks that an agent read a rule before the work that it governs.
- A gate at `Stop` that cannot start does not block, because Claude Code ignores the setting
  there. The gate of the phase and the hook that records an approval allow the call when they
  fail, by their own design. A live session of Claude Code 2.1.358 showed the block for a
  guard that cannot be imported. For a guard that cannot start or that reaches its timeout,
  the rule comes from the documentation of Claude Code.

## Later

Open items of the earlier plans and of the study. None is needed by the three changes, and items
that were already built are left out.

| Item | What is missing | From |
| --- | --- | --- |
| L1 | A claims check: `tools/memory.py` accepts a cited path or commit that does not exist, and `step_record.py` accepts a verdict that its own result contradicts. Start with the checks whose failures are certain | v0.0.2, G2 to G4 |
| L2 | An end to review rounds: at most two, unless a finding is critical | v0.0.2, D1; study, L6 |
| L3 | A reviewer does not run the end-goal computation before its step is locked | v0.0.2, D3 |
| L4 | A run log that opens with its command and ends with its exit code | v0.0.2, D2 |
| L5 | Automatic tests of the README commands as written, and of adding the template to an existing folder | v0.0.2, A1 and B3 |
| L6 | `docs/plan/frozen/example.yaml` holds example keys that fit no project | v0.0.2, A3 |
| L7 | `feedback.py revise` keeps the old topic of a note, and `.copier-answers.yml` keeps the old end goal | v0.0.2, section 10 |
| L8 | A log of open thoughts, and permanent preferences that become project rules | v0.0.2, G1 and G5 |
| L9 | A status for each entry of the Proposed steps table | v0.0.2, D5 |
| L10 | `/register-step` commits the draft record before any code of the step | v0.0.2, D4 |
| L11 | A hook that stops a job submission or a full test suite that the plan does not allow | Study, L4 |
| L12 | A reviewer from a different model for reportable rows, when one is available | Study, L2 |
| L13 | A failed attempt is evidence, not a ban | Study, L7 |
| L14 | A long run is compared with its expectation while it runs | Study, L8 |
| L15 | An optional check, before the plan is approved, that the user has understood it | Study, L3 |
| L16 | Task 4.1 again after v0.1.0 is tagged, for the output files of the `diagnostics/` folders that are newer than v0.0.2 | Task 4.1 |
| L17 | **Solved**, tested by script. `stop_gate.py` and `reevaluate_gate.py` judge the lead's checkout and also the linked worktree in which the session works a row by hand. There the state covers every change since the branch left the main checkout, so a commit does not hide the work. The worktree is found by the session's working folder: when a subagent works by hand in a worktree and the lead's shell never enters it, nothing is asked | Task 2.1 |
| L18 | A check of what a marginal ticket really changed: today its Touches cell is judged, and its commits are not | Task 3.1 |
| L19 | **Solved in part.** `step_record.py effect <row>` states from the tools which rows an acceptance lets start, which it leaves held and why, and which never waited; `/reevaluate` gives the user that answer. A flagged row that does not wait for the dead end is held by nothing. The command and the skill now say so, and the user is asked. Whether a flag is to hold such a row is an open decision (question 5 below) | Task 3.5 |
| L20 | **Solved**, tested by script. The guards read a command as the shell does (`.claude/hooks/_shell.py`). The message of a commit is text, and a redirect counts in every form. An escape such as `$'\x3e'` inside `bash -c` did hide a write, and it is seen now. What can still hide one is L33 | Task 3.6 |
| L21 | **Solved**, all six defects of the trial of scientific rows: no. 1 with L20, no. 2 by 3.4 and L17. No. 3: the brief of a row names `docs/plan/queue.md`, and a ticket inside a row leaves its items in the handoff note. No. 4: `guard_frozen.py` lets Python code pass that is written out in the command and is sure to read only; a script called by its path is still refused. No. 5: `docs/long-runs.md` states the limit as Claude Code's documentation does, and its `claude -p` command sets the variable. The limit itself was not seen. No. 6: `RUN WAITS` and `next` list the confirmed records to accept | Task 1.4 |
| L22 | **Solved**, not seen in a live run. Both briefs name `tools/runs.py`, `memory/runs.jsonl` and the folder `runs/` for the output and the log of a job, which git ignores. Two tickets that register a run at once get the same id (L34) | Task 1.3 |
| L23 | **Solved**, tested by script. `verify_gate.py` also judges what was committed since the last state that it saw, and it repeats that a committed state fails. `stop_gate.py` asks for no review of a setup row after `done`. `step_record.py approve plan` refuses a row that names a committed test under `Tests` without opening it, and `plan_map.py check` says so earlier. `baseline.py declared` lists the comments that clear a finding of the gate `rules`, the new ones first, for the reviewer and for the pull request; they stay allowed | Task 2.2 |
| L24 | A full verify that fails at the end of a run for a cause that no ticket can correct. The verdict stays `RUN CONTINUES` until the budget is used, and no verdict says that only the user can move it | Task 2.3 |
| L25 | Tickets inside a row: a live run with agents, their state on the research map, and a way to break down a row whose work has already started as one ticket. `step_record.py`, used by hand, counts rows and not tickets against the cap | Task 3.2 |
| L26 | **Solved**, not seen in a live run. `/plan-project` and `/work` offer a run, `CLAUDE.md` names the command, and `tickets.py goal` refuses while the plan is not approved. The release v0.0.2, which the README installs, still holds no `tools/tickets.py`, so this reaches a user with the next release | Tasks 1.1 and 1.2 |
| L27 | The order inside a chain: nothing refuses a user that ends before the ticket starts, such as a ticket that is used by the one that it waits for. Today the plan critic is asked | Task 3.3 |
| L28 | The analysis of a step says which link of a chain its result strengthened or weakened, as U3 of the study proposed. `chain` shows the state and the verdict of a row, and it does not stop at a dead end | Task 3.3 |
| L29 | `notebook.py`, `report.py` and `session_start.py` each read the end goal from `CLAUDE.md` in their own way. `plan_steps.end_goal` could serve all of them | Task 3.3 |
| L30 | A review covers the files of the work and not the closing records. A result that stands only in `docs/reports/`, a handoff note or a step record can change after the review, and nothing notices it | Task 3.4 |
| L31 | A marginal ticket without the user's approval counts as important, and no chain to the goal is asked of it, because the run is not to stop for that | Task 3.4 |
| L32 | **Solved**, tested by script. `end` also takes a ticket whose recorded wait is exactly the one of the recipe in `row-worker.md`, so the order of the two commands does not matter. Every other wait is still refused | Task 3.4 |
| L33 | What a guard on shell commands still does not see. A write by a program whose code is not read: `awk`, `python3 -c` for a locked check, `printf '...\x3e...' \| sh`, `xargs sed -i`, a variable that holds the path. `git diff --output=<path>` counts as reading. A path after a `cd` into the folder above a frozen file, and a pattern such as `tests/*.py`, are not matched. The checks on the diff see all of these at the commit | L20 |
| L34 | Two tickets in work at once that each register a run get the same id. `memory/runs.jsonl` is merged by union, and `runs.py check` then refuses the merged file ("registers the run R1 a second time"). Two rows that each add an item to `docs/plan/queue.md` meet the same with its ids, or a merge conflict | L22 |
| L35 | `.claude/hooks/generality.py` of this repository reads a command by its plain text, as `guard_checks.py` did. It refuses commands that only read guarded files, for example one with a `;` directly after the path. Its check of a commit reads what is staged before the command runs, so `git add <file> && git commit` in one command passes without an entry | L20 |
| L36 | `tools/waiting.py` sorts by age alone. An item that blocks an open row and one that blocks nothing are the same to it, beyond the sentence that each line states | Task 5.2 |
| L37 | A record that is accepted with an undecided verdict frees the next row, so an agent that writes "the run did not finish" and has it accepted carries on. Whether that is right is question 7 | Task 5.1 |
| L38 | **The Python 3.9 part is built in #53 (task 4.3 there), which also fixes a third line, in `tools/memory.py`. Task 4.4 makes the three guards of a result block the call when they cannot run; a gate at `Stop` that cannot start still does not block.** Under Python 3.9 every hook stops at import and Claude Code lets the call go on, and the plan tools stop once a plan holds a ticket. `.claude/hooks/_shell.py` imports `pairwise` and `tools/plan_steps.py` calls `zip(..., strict=True)`, which both need Python 3.10, while the guides name 3.9 as the minimum. The hook tests run under the interpreter of the test run and not under `python3`. Section 1 of `diagnostics/independent-review/README.md` | Independent review: MEM-1, REG-2, MAP-1, GATE-1, SUB-8 |
| L39 | **Built as tasks 5.3 and 5.4, and merged into `dev` (#59).** An agent could produce the user's approval. It could write an approved record with its own expectation, run `approve` and `accept` as `python3 -m step_record`, write `Status: approved` with `sed`, change the table cells of an approved row, reverse an accepted dead end with one Amendments line, and clear the frozen and lock checks with a decision-log row. The eight routes are closed in the replay. On 2026-12-30 the owner corrected their first choice of signed approvals: the user approves tasks with one click, and an agent decides inside an approved task as long as it records what it did. It changes only the frozen files and checks that the task names, after the owner's answer "Only the task's own". Three ways to record an approval by script stay open by that choice, and they are listed under **Known limits** of the release | Independent review: REG-1, REG-3, REG-4, REG-5, REG-6, REG-10, SUB-1, SUB-6, GATE-2, GATE-3 |
| L40 | **Built as tasks 6.1 to 6.3, and merged into `dev` (#57).** The reviewer files its own review, a tool computes each reported number again and a second agent does so for a reportable row, and the end state of a Slurm job comes from `sacct`. Still open: the trust in files under `.local/` (SUB-3), a row with the status `closed` that has no record (MAP-4), a disputed finding that its author settles (SUB-10), and a write by a program that no guard recognises (L33). Before the change: The proof of success comes from the agent that did the work. The author writes the lines that show a review took place, no agent recomputes a reported number from the raw output, the dispatcher trusts files under `.local/` that every agent can write, and a row with the status `closed` counts as finished without a record. This widens question 6 and joins L1, L3 and L30. Section 3 | Independent review: SUB-2, SUB-3, SUB-4, SUB-10, REG-9, MAP-4 |
| L41 | The plan reader takes a `Blocked by` cell that it cannot read as "no blocker", so the row is dispatched early, and it never names a circle of row dependencies. Sections 2 and 5 | Independent review: MAP-2, MAP-8 |
| L42 | Files that parallel rows share, beyond L34. Feedback notes get the same id in two worktrees, the append-only check of `feedback.py` and `runs.py` fails falsely after a merge of the base branch, the Status cells and the generated map pages conflict at merge, a row gives up its folders when it ends and not when it is merged, and rows that each add an endpoint share one unit file. Section 4 | Independent review: MEM-2, MEM-5, REG-8, MAP-5, SUB-7, SUB-9 |
| L43 | What the person sees during a run. The map and `tools/waiting.py` read only the main checkout, so tickets in work, their runs and their questions do not appear until each branch is merged. A ticket whose agent died stays "working", a page does not say when it was built, and the research map has no fold or filter. This widens L25. Section 5 | Independent review: MAP-3, MAP-6, MAP-7, MAP-9, MAP-10, RUN-8, SUB-5 |
| L44 | Waits and the budget of a run. An `--until` command with `&&` or a pipe never succeeds, a job that stays pending shows no reason and no age, and each return of `watch` and each hour of queue is charged to the budget. Section 5 | Independent review: RUN-4, RUN-7 |
| L45 | **The end state is read since task 6.3 (#57, not merged), and the record of a run holds the id of its job and how the job ended. The other parts are open.** The scheduler. `tickets.py` reads `squeue` as "listed or not" and never reads the end state, no code reads the submission limits of `.local/environment.json`, the record of a run holds no job id, commit or script, job output lies in the worktree that the guide tells the user to remove, and a session on the user's machine cannot wait for a job on a remote cluster (question 10). This widens L11 and L14. Section 6 | Independent review: RUN-1, RUN-2, RUN-3, RUN-5, RUN-6, RUN-9 |
| L46 | Memory. Pre-commit runs the checks of the feedback and run records without `--base`. A preference becomes permanent on the agent's own count, and no command retires a note. Recall drops short words and matches the topic only, the session-start text cuts the newest notes first, the playbook and `memory/PROJECT.md` are read by no tool, and a dispatched agent gets no memory in its brief. Section 7 | Independent review: MEM-3, MEM-4, MEM-6, MEM-7, MEM-8, MEM-9, MEM-10 |
| L47 | What the guards cover, beyond L33. A path in another letter case passes every guard on a file system that ignores case, a file tool of an MCP server is matched by no hook, and `git checkout <commit> -- <file>`, `git apply`, `patch`, `dd` and `find -delete` are not recognised. A broken plan lock cannot be repaired, although the rule says that an Amendments entry repairs it. Section 8 | Independent review: GATE-4, GATE-5, GATE-6a, GATE-6b, REG-7 |
| L48 | A role for cheap, throwaway exploration of a method or a hypothesis before it is registered. It writes only under `.scratchpad/`, has a time box, and returns the question, what ran, the raw output and what it does not show, without a recommendation. Section 8 | Independent review: SUB-11 |
| L49 | A fixed set of trial projects with planted faults, run for each release, that reports the share of faults the template caught. With it, one hook or rule at a time can be switched off, and a rule whose removal changes nothing can be dropped. An append-only log of ticket events and of each recall of memory would give the figures. L8 should wait for this set. Section 9. **The scripted part is built as task 4.6:** `benchmark/` plants 45 faults in a generated project, and one hook, commit check or CI step at a time can be switched off. **Still open:** a run with live agents, which alone can measure a rule, a skill or the reviewer, the log of ticket events and of recalls, and the benchmark in CI. L8 still waits, because the scripted part cannot switch off a rule | Independent review: LEAD-1, SUB-12, MEM-11 |
| L50 | Two defects of this repository. `copier copy --vcs-ref HEAD` fails against a checkout that has a linked worktree under `.claude/worktrees/`, so `tests/test_generate.py` cannot run there. `diagnostics/compaction-reanchor/scenario.py` no longer runs on `dev` | Independent review |
| L51 | Five smaller defects of the fault benchmark. Only the CI layer is checked on the state before a fault, so a state that the gate at the end of the turn or a commit check refuses by itself would count as a catch. The stand-in for Claude Code anchors the matcher, reads `{"continue": false}` at `Stop` as a block, cannot start a command without `args`, stops on JSON that is not an object, and uses 60 seconds where the documentation says 600; the template's settings reach none of these today. An error that the runner does not expect ends the whole run. `benchmark/README.md` says that each fault states how to tell that it is in place, and 16 faults do not. In the worth table a replayed fault that ends in error is neither subtracted nor removed. The catalogue also has to be revised when L39 changes what the user approves | Review of pull request 58, `diagnostics/fault-benchmark/README.md` |
| L52 | The guides still describe the state before v0.1.0. `docs/GUIDE.md` says that one step is open at a time and that the user approves each step record. It counts seventeen skills where a project holds eighteen. Its table of contents names none of the tools for approvals, tasks and the proof. Its Status table reports the trials of 2026-11-29 and none of the later ones. `ONBOARDING.md` names Claude Code 2.1.295, and the filing of a review needs 2.1.358. It tells the user to run `step_record.py approve` for a step whose registration the plan does not state. An agent may no longer run that command, and a task makes it unnecessary. The animation `docs/assets/workflow.gif` shows the approval of one step and no task. The root README was brought up to date on 2027-01-01 | Check of the facts after the release of v0.1.0 |

## Open decisions

Only the user can take these. A new question goes here, and its answer moves to the table below
it with its date.

| # | Question | What depends on it | Task |
| --- | --- | --- | --- |
| 5 | When `/reevaluate` flags a row that has lost its reason and does not wait for the dead end, may the row start before the user has answered? Today it may, and the user is told | A yes keeps the tools as they are. A no needs a mark in the plan that `ready` and `tickets.py next` read, and a run then stops for it more often | L19 |
| 6 | Should a step record's done-condition be a command that a tool runs, rather than a sentence that the agent judges? Today `step_record.py done <row>` asks only for a code block in the Result, so an agent decides whether its own setup step passed | Every verdict in the template rests on the agent reading its own result. A done-condition that the tool runs would be the first check that does not | 5.1 |
| 7 | Should a record whose verdict is `undecided` free the next row once a person accepts it? Today it does, so a step that did not finish can still let the plan go on | The answer decides whether an accepted undecided result is a stop or a note. It is also a queue item of the trial project | 5.1 |
| 10 | Should a session on the user's own machine be able to submit and wait for jobs on a remote cluster, or must the session run where the scheduler is? | The first needs a command prefix for scheduler calls and a remote project path in the machine record. The second needs only a section of the guide on keeping a session alive on a login node | L45 |

**Decided**

| # | Question | Answer | Date | Task |
| --- | --- | --- | --- | --- |
| 1 | How does importance relate to the tiers and kinds that the template already has? | Marginal and important replace the trivial and the standard tier. Load-bearing stays, as the important work that also needs a second review and a person. The kind stays with the row and decides the locked expectation | 2026-12-27 | 3.1 |
| 2 | May an agent merge a marginal ticket without a person? | Yes in a generated project, once the user has approved the breakdown that marks the ticket as marginal. Never in this repository, where the rule of `CLAUDE.md` stays | 2026-12-27 | 3.4 |
| 3 | May the logs and outputs of released rounds in `diagnostics/` be removed? | Yes. Each README stays, and git keeps the rest | 2026-12-27 | 4.1 |
| 4 | Is it enough that a marginal ticket inside a row goes straight to the branch of its row, and reaches the default branch with the row? | Yes. It joins the branch of its row without a review. A marginal row that is a single ticket still goes straight to the default branch | 2026-12-28 | 3.4 |
| 8 | Which Python is the minimum for the hooks and tools of a generated project? | Python 3.9 stays the minimum, because it is the `python3` of macOS. The newer features are removed, and the hooks and tools are tested under 3.9. The owner also asked that a hook which cannot start blocks the call, which task 4.4 builds for the three guards of a result | 2026-12-30 | L38, #53, 4.4 |
| 9 | Do L38 and L39 come before the release of v0.1.0? The review also recommends L40 and L49 before it | Yes. L38 (#53, #55), L39 (#59), L40 (#57) and the scripted part of L49 (#58, #61) were built and merged first, and the owner then asked for the release | 2026-12-31 | L38, L39, L40, L49 |
