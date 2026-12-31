---
name: work
description: Implementation session. Take the ready steps of the approved plan, start each ready row that may run beside the others in its own worktree, and run it through the stages that its importance requires, to closure. Use whenever asked to add, build, implement, extend or fix anything beyond a comment, a docstring or formatting. This is the default entry point for implementation work.
argument-hint: "[plan row or what to build]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, Task, Skill
---

# Work item

`docs/rules/sequencing.md` 5.0, 5.1, 5.4, 5.8, 5.10 and 5.12, and `docs/rules/change-scope.md` are
the authority.

## 1. Check the phase

```bash
python3 tools/environment.py check
grep -m1 '^Status:' docs/plan/PLAN.md
```

- `.local/environment.json` is absent or fails the check: stop. `/onboard` is a session of
  its own.
- `docs/plan/PLAN.md` is absent or is not `Status: approved`: stop. `/plan-project` is a
  session of its own.
- The user asked for work that is not a row of the plan: add the row under **Proposed
  steps** and ask the user. Work that has no row does not start (3.1).
- An idea of your own that is not a row: add it to the task queue (3.7) and continue.

## 2. Find the ready rows and start each one (5.1)

```bash
python3 tools/step_record.py ready
```

It lists the rows in work, here and in every other worktree of this repository, and each
ready row with whether it may start now. In a plan without a Touches column one row runs at
a time: take the first ready row and go on to section 3.

When several rows are left and no run is open, offer one in one sentence: with the user's yes,
`python3 tools/tickets.py goal "<goal>"` prints the `/goal` line that the user pastes, and the
session then works through the rows without a message for each (`docs/long-runs.md`). It refuses
while the plan is not approved. Do not hold the work for the answer.

When more than one row may start, or when a run is open (`tickets.py goal`), this session is the
**lead**, and every row is a ticket (5.12). The lead works no row itself in a run. Each turn:

1. Run `python3 tools/tickets.py next`. It states which rows to dispatch, which agents to wake
   and what to ask. Follow it; do not choose other rows.
2. **Dispatch.** `python3 tools/tickets.py start <rows>` makes each worktree, branch, locked
   record and handoff note, and prints one brief per row. Start one `row-worker` subagent per
   brief, in the background, all in one message, with the brief as the prompt. An id such as 3.1 is
   a ticket inside a row and starts in the same way. Then record each
   id with `tickets.py agent <row> <id>`. Do not use the worktree option of the subagent tool:
   it makes a second worktree on another branch. Where the type is not loaded, run it from its file
   (`working-method.md` 4.7). Where the client has no subagents, give the user the briefs.
3. **Wake.** `tickets.py wake`, `answer` and `reopen` print a message for the agent that owns the
   row. Send it to that agent with SendMessage. A new agent gets the row only when the old one
   cannot be reached.
4. **Wait without turns.** While a ticket waits for a job, keep one `python3 tools/tickets.py
   watch` running as a background command, with the longest timeout that the client allows. Do
   not poll, and do not `sleep`.
5. **Ask.** Put the questions that `next` lists for the user in one message, once each. Never
   answer one yourself. An answer that you pass on waits for the user's confirmation, and
   `python3 tools/waiting.py` lists it until then (5.12). When `next` lists work that is marked marginal without the user's approval,
   pass that on and go on: the work gets a review meanwhile (3.2).
6. **Read what ended.** Read the handoff note and the record of each ticket that ended, commit
   nothing of it here, and merge it only where `next` says that the user allowed it. For a ticket
   inside a row, run `tickets.py join <id>`, which merges it into the branch of the row.
7. **Prove the finished state.** When every row is settled, `next` asks for
   `python3 tools/tickets.py verify`, the full verify command on this checkout. Run it as a
   background command, before the report of section 8, because a later commit needs a new pass.
   When it fails, reopen the ticket whose work is the cause; for a row that held several tickets,
   that is the row.
8. In a run, end the turn with `python3 tools/tickets.py check`. When it prints `RUN DONE`,
   `RUN WAITS` or `RUN SPENT`, go to section 8.

A row without a registration in the plan gets its record through `/register-step` instead. Inside
a task that the user approved, that skill locks the record and the work starts; outside the tasks
the record waits for the user's approval. Tell the user in one line which rows run. The tools see the
worktrees of this machine only, so a row that runs elsewhere is tracked through its Branch
cell in the plan.

## 3. Read before building

- The global plan `docs/plan/PLAN.md`. Edit only the row of this step.
- The local plan of the chunk, `docs/plan/local/<plan row>-<short-name>.md`; create it when
  it is absent: goal, done-when, ordered steps, what is out of scope, how to resume. A chunk
  is one step unless the global plan groups several.
- `/recall-attempts` for this step. Cite the ids in the local plan.
- `memory/PROJECT.md` for what the project has established, the entries of
  `docs/plan/prior-work.md` that the plan row cites, and `.local/notes.md` for what is known
  about this machine.

## 4. State the step and its importance

One sentence, a done-condition that is a command with its expected result, and the importance
that its plan row states (3.2). A row that states none is important. Do not lower it; when the
work turns out to matter more than the row says, use the stages of the higher one and say
so. When the step does not fit the limits of one pull request (3.4), split it and update
the plan before any code. When it is one question with one result and only its work is too large
for one agent, break it down into tickets instead: write them under **Tickets** in the plan
before its work starts, each important one with its chain to the end goal, and commit the plan.
The work starts without a new approval (5.12). Inside a task that the user approved, a ticket that
you mark marginal counts at once, and the acceptance of the task lists it. Outside the tasks it
counts as important until the user approved the breakdown, so tell the user which ones you marked.

When the user asks how a row or a ticket helps the end goal, answer with what
`python3 tools/tickets.py chain <id>` prints and the latest evidence from its record (5.12).

For a step that needs a scheduler, an accelerator or a data file: run
`python3 tools/environment.py check --compute`, derive the submission script from the
reference script in `.local/submit/`, and submit only when `scheduler.agent_may_submit` is
true. Otherwise prepare the script and give the user the command.

## 5. Lock the registration (5.8)

When the plan row is a **setup** row (its Kind cell), run
`python3 tools/step_record.py new <row> <short-name> --from-plan`, do the work, put the
output of the done-condition command into the Result in a code block, and run
`python3 tools/step_record.py done <row>`. A setup row runs only lint and its done-condition:
no contract, no battery, no review and no `/reevaluate`. As a ticket it also needs the pass that
`tickets.py end` asks for (5.12). Tell the user in one line that it is
finished, and go on to the next row (5.8). A setup row that would change the code that
computes a reported number is mis-kinded; stop and put that under **Open decisions**.

When the plan row states its registration, which is a `### Row <n>` section with the five
`#### ` parts, run

```bash
python3 tools/step_record.py new <row> <short-name> --from-plan
```

The user's approval of the task, or of the plan and the row, locks the record, the turn does
not end, and the work starts. The tool refuses when the task or the plan is not approved, when
the task is stopped or accepted, or when the row states fewer than five parts.
**That refusal is a stop for the user** (5.10, the second edge), and never a thing to work
around by editing the plan or the record. It also refuses a row that is not ready, a row past
the cap of rows in work, and a row whose folders overlap a row in work. That row waits, and
another ready row may start (section 2).

When the row has no registration, because the step was added after the plan was approved,
run `/register-step` instead. It writes the record. Inside a task that the user approved it
locks the record with `step_record.py register <row>` and the work starts; outside the tasks
the turn ends, and the user approves it. Run `/plan-feature` first in that case, because the registration states what will be
built and the inventory decides that. The step gate denies an edit in the code folders until the
record is locked, and no run and no job submission starts before it either.

Set the Status cell of the plan row to `in progress` once the record is locked;
`/ship-slice` sets it to `closed`.

Run a skill through the Skill tool where the session has it. Otherwise read its `SKILL.md`
and follow it, and say so in the handoff.

## 6. Run the step to closure

| Importance | Stages |
| --- | --- |
| marginal, and the user approved that mark (3.2) | Implement with tests (3.5) → `python3 tools/verify.py --fast` → `/record-attempt` → `/reevaluate` → `/ship-slice`, which skips the review and the gap analysis; the user accepts the record (5.8) |
| important | `/contract-first` → implement with tests (3.5) → `/stress-fixtures` → `/review-component` → `/gap-analysis` → `/record-attempt` → `/reevaluate` → `/ship-slice`; the user accepts the record (5.8) |
| important, load-bearing | The stages of important work, a second review from a different angle, a run against real inputs, and approval of the pull request by a person. |

**Start no row that waits for an unsettled one.** A row waits for each row of its `Blocked
by` cell until that row is committed with its analysis. When its verdict is `contradicted` or
`undecided`, a row outside the tasks also waits until the user has accepted that record (5.8). A
`confirmed` record waits for the user's acceptance at the end of the run and holds up nothing.
Inside a task that the user approved, the rows of the same task start whatever the verdict, unless
the result is a dead end. A row of another task starts after a `confirmed` result and otherwise
waits until the user has accepted the task. Inside one
step, work in parallel only where the parts have disjoint files and independent verification
(5.6).

**Register every run before it starts** (6.12). A run is work that spends computing time,
money or a shared machine. Run `python3 tools/runs.py plan` when the plan did not list it yet,
then `start`, build the map, and commit. Run `finish` when it ends, also when it failed, and
build the map again. Tell the user in one line when a run starts, with its estimated cost, and
when it ends, with its result.

**A committed check stays as it is.** The Stop hook runs `python3 tools/verify.py --fast` at
each turn that changed something. When a check fails, correct the code. A test that the
registration does not name under `Checks that change`, and the task does not name under
`Checks`, is not edited. When such a test is itself wrong, stop and report it. Record the
request with `python3 tools/tasks.py note <path> --reason "<why>"`, and change the test once
the user has allowed it (`working-method.md` 4.10).

When an approach is abandoned for another inside the step, run `/record-attempt` before the
next approach starts, and add the approach to the Result section of the step record.

`/reevaluate` writes the result, the analysis and the proposals for the remaining plan, and
then `/ship-slice` commits the step. Inside a task that the user approved, the next row of the
task starts, and the user accepts the task once at its endpoint: when every row has a result or
is dropped, run `python3 tools/tasks.py end <task>`. Outside the tasks, a `confirmed` record
waits for the user's acceptance without holding up the next step. For `contradicted` or
`undecided`, the rows that wait for it do not start until the user has accepted the record, and
any other ready row goes on (5.8). In a plan without a Touches column, the turn ends there.

## 7. Keep the step at its planned size (3.7)

Before the first edit, list the files and the functions in them that the done-condition
needs, with one line of reason each (`change-scope.md` 3.1). Edit only those, and choose the
plainest change that meets the done-condition. A file that turns out to need a change is
added to the list with its reason.

Something outside the done-condition may come up, such as a review finding, a cleaner
design, a test that would be nice, or a question that the result opens. Each time, add it
with `python3 tools/task_queue.py add` and return to the step. Tell the user only about an item
that blocks the step or that shows something broken that worked before. End each turn that
added items with the line from `python3 tools/task_queue.py summary`, and nothing more about
them.

## 8. Hand the user the report of the run (5.11)

When no row is ready or in work any more, or when every row that is left waits for an answer
of the user (5.10), write the report before the turn ends:

```bash
python3 tools/report.py write
```

It is generated from the records, so there is nothing to draft. Read its Summary before you
report to the user, and give the user the path and what the report asks of them. A refusal
from `report.py check` names a record that would make the report untrue: fix the record,
never the report.

Then run `python3 tools/waiting.py`, which lists everything that waits on the user with the
age of each item, oldest first (5.8). Give the user the items that are older than this run,
with their age, and not only what this run produced. A run that stopped because every row
waits for an answer makes this list the first thing in the report to the user.

## 9. Leave a handoff (5.5)

At the end of each chunk, write a handoff for a reader who has none of this conversation. It
states what exists, and what is verified and what is `not-verified`, with numbers and their
source. The row of a ticket has its note in `docs/plan/handoffs/`, and `tickets.py end` refuses
without it (5.12). It also states the exact commands including the interpreter, the traps with the ids
of their attempt entries, and the first action of the next step.

## Where the step stops (5.10)

The Discretion part of the approved step record states what this step decides alone. Decide
those things, write each one into the choices table of the Investigation part with its
reason and the alternative that was rejected, and continue. Do not ask.

**Close the step when the done-condition is met, and ask nobody.** The done-condition is a
ceiling (`change-scope.md` 3.1). Every improvement that is visible from there goes into the
task queue (3.7), and the agent reports it only as the count that `task_queue.py summary`
prints.

**Inside a task that the user approved, decide at the three edges below and record it** (5.10).
A spent row budget ends the row or is written into the Result. A frozen file that the task
names, or a file outside the folders of the task, changes with `python3 tools/tasks.py note
<path> --reason "<why>"`. A frozen value or a committed check that the task does not name
waits for the user: record the request with the same command, and ask. A row of the task is added, reworded or dropped
(`python3 tools/tasks.py drop <row> --reason "<why>"`). A false assumption in a reportable row is
recorded as not held, and the number is reported with that statement or the row is dropped. Stop
the task and tell the user only when its budget is used up or its endpoint cannot be reached:
`python3 tools/tasks.py stop <task> --because budget|endpoint --reason "<what was found>"`. The end
goal, the text of a task and a resource that `.local/environment.json` does not allow stay the
user's.

**For a row outside the tasks, stop and ask at these three edges, and at no other:**

- **The budget** of the Discretion part is spent. Report what exists and what continuing
  would cost.
- **A decision would change something that the step does not own.** That is a frozen value,
  the end goal in `CLAUDE.md`, a plan row, a number that has been reported, a resource that
  `.local/environment.json` does not allow (6.6), or anything that another step depends on.
  The finding that this step does not serve the end goal belongs here too. The decision goes
  to **Open decisions**.
- **An assumption of the locked registration turned out false, in a reportable row.** The
  expectation no longer applies, so stop and let `/reevaluate` record that assumption as not
  held. In an **exploratory** row, write the assumption into the Result as not held, with the
  date and what it changed, and continue to the done-condition or the end of the budget. An input that
  is absent and that neither the plan row nor the Discretion part anticipated is this edge,
  because every assumption states its source. It is not a license to continue with
  `not-verified`.

**A stop holds up its own row, not the run.** Write the question under **Open decisions** of
the plan, with the row that it blocks, and go on with the next ready row, up to the cap. At
the end of the turn, ask every open question in one message, so that the user answers them
together. The agent of a ticket runs `python3 tools/tickets.py ask <row> "<question>"`, commits
and ends its turn; the lead asks the user, and the answer wakes that same agent (5.12).
