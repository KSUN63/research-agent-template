# Sequencing, Closing and Handoff

Rule 5. How a body of work is cut into pieces, in what order, and what each piece leaves
behind. It exists because the failure mode of a long session is not a bad step. It is a
large, half-finished, unversioned one that the next agent cannot pick up.

## 5.0 — three phases, three sessions

Work on a repository has three phases. Each phase runs in its own session, and a file
carries the result from one session to the next. A later session never depends on the
conversation of an earlier one, because that conversation cannot be reproduced.

| Phase | Session | Skill | Ends when |
| --- | --- | --- | --- |
| Setup | 1 | `/onboard` | The user has confirmed the goal, its parts and the path on the plan map (`docs/plan/PLAN.md` at `Status: outline`), and `.local/environment.json` passes `tools/environment.py check` |
| Planning | 2 | `/plan-project` | `docs/plan/PLAN.md` has `Status: approved`, set by the user |
| Implementation | 3 and later | `/work` | One step per session is the normal size |

The repository is the user's own copy, generated from the template or forked, before the
first session. The SessionStart hook states the phase. Until the plan is approved, the phase
gate denies an edit in the code folders; exploratory code goes in `.scratchpad/`. The code
folders are those that `pyproject.toml` lists under `[tool.research-agent]` as `source`, and
`src/` when it lists none. An adopted project whose package is elsewhere lists that folder
(`/adopt`), because a gate does not watch a folder that is not listed.

Setup starts with a conversation, on a new project and on an existing folder alike. The
agent asks for the end goal and for how the user would approach it, draws the path on the
plan map as they talk, and starts no agent until the user is happy with the map. In an
existing folder, what the folder holds then fills in that path; it does not set it
(`/onboard`, `/adopt`). The map is drawn again with what the reading found, and a step that
the user was unsure of is marked "To revisit" until a finding or a result settles it. A
planning session starts from that map, agrees with the user on the whole path, and works out
the steps only after the user confirmed it (`/plan-project`). The user approves
the plan with one answer in the question prompt. The agent shows them what
`python3 tools/approve.py` lists and then asks the one question that
`python3 tools/approve.py ask` prints, and a hook records the answer `Approve` (5.8). A
question in other words approves nothing, and the hook refuses it before it is shown. A
typed instruction to write `Status: approved` is not a route either, also when it comes from
the user, because a typed message can also come from a subagent or another session. The
agent says so once, in one sentence, and asks the question.

A revision of the plan is a planning session. The user sets `Status: draft`, the plan is
revised, and the user approves it again.

## 5.1 — one step at a time, and ready rows side by side

Define the next step as the smallest piece that can be finished, tested, reviewed and merged
on its own. **If it cannot be stated in one sentence with a done-condition, it is two
steps.** Before its work starts, a step states what it expects, and that statement is locked:
by the user's approval, or by the tool inside a task that the user approved (5.8). A row that lists another under `Blocked by` does not start until that row
is settled.

Rows that do not wait for each other may run at the same time, when the plan allows it:

- A row is **ready** when every row in its `Blocked by` cell is settled. A row is settled
  when its record is closed, when its setup record is done, or when it awaits the
  acceptance of a `confirmed` result (5.8). For a row of the same task, a row is also settled
  once it has a result, whatever the verdict, unless the result is a dead end.
- The **Touches** cell of each row lists the folders that the row changes, and the user
  approves it with the plan. Two rows may be in work together only when no folder of one is
  the same as, or lies inside, a folder of the other. A row's own step record and its own
  cells of the plan are not listed, because every row changes them. An empty Touches cell
  overlaps every folder, so its row runs alone.
- At most as many rows are in work as the line `Rows in work at once:` of
  `docs/plan/README.md` states, three by default. The line stands beside the budget, because
  every row in work spends from it. Tickets inside a row count one by one (5.12). The line
  counts up to the number that the user approved, and the approval of the plan covers it as
  it reads then. A higher number counts once the user approved it, for which
  `python3 tools/approve.py` lists it. A lower one counts at once.
- Each parallel row has its own worktree, branch, step record, budget and brief, and it ends
  as its own pull request (`change-scope.md` 3.4). The lead writes the brief from files: the
  plan row, its registration, the attempts that it cites and the handoff rules (5.5).
- The agent of a parallel row does not message the other agents, makes no worktree of its own, and
  changes only the folders of its Touches cell. A change outside them is a stop at the
  second edge of 5.10.

`python3 tools/step_record.py ready` lists the rows in work, in this checkout and in every
other worktree of the repository, and the ready rows that may start beside them. The lead
creates each row's worktree with `python3 tools/tickets.py start <row>` (5.12), which runs
`step_record.py new <row> <name> --from-plan` inside it, one row after the other, so that each
start is checked against the rows already started. That command refuses a row that is not ready, a row past the cap, and a row whose folders
overlap a row in work. `step_record.py check` refuses records in work that break the cap or
overlap. **A plan without a Touches column keeps one step in work at a time.** The tools see
the worktrees of this machine only, so the lead also records each row's branch in the plan.

## 5.2 — step 1 of every plan is tests and CI, for every repository the plan touches

Before any feature work. An adopted folder has a row 0 before it that only cleans up
(`/adopt`). That row archives the superseded documents and installs pre-commit. It also
makes CI pass from the first push against a committed baseline of the findings that already
exist (`tools/baseline.py`), and that baseline may only fall. It changes no behavior of the
project's code. For each repository, inventory what tests exist and what each needs (an
accelerator, weights, a private dependency, a shared filesystem). Then define the **CI-safe
subset**, which is what needs none of those, and run exactly that on every pull request and
every push to the default branch. Label everything else "runs on the compute node, not in
CI" and record where its result lives.

CI runs the suite with `-n auto --maxprocesses 8`, which starts one worker process per core
and at most eight, so a long suite finishes several times sooner. The limit is there because
`tools/verify.py` runs the same steps on a machine that other people may share. Two tests
that use the same file, port, device or database can now run at the same moment and fail.
Give each test its own temporary folder or its own name. When that is not possible, drop both
flags from `.github/workflows/ci.yml`, and the tests run one after another again.

A repository with no CI is `not-verified`, never "passing", and the plan states the
denominator ("1 of 5 repositories has CI"). Rule 4.6 applies to CI itself: **a workflow is
not trusted until it has been seen to go red on a deliberately broken commit.** Row 1, and
row 0 of an adopted folder, are setup rows (`change-scope.md` 3.2): the agent finishes them
alone, and the red run is part of the done-condition. Without a
remote, `python3 tools/local_ci.py` runs the same steps on this machine. CI
credentials are the user's to create and grant; never commit a token, and never work around
a missing one.

## 5.3 — closing a step

A step is closed when, in this order:

1. its tests and its edge-case battery (4.3) pass, and `python3 tools/verify.py` ends with
   `RESULT  PASS` in its full version (4.10). A marginal step (3.2) needs its tests and the
   version with `--fast`;
2. it has had an independent review (4.4), unless it is marginal and the user approved the
   breakdown that says so (3.2);
3. its gap analysis (4.5) is written, unless it is marginal, including what was specified,
   implemented, tested and run, and the difference between them;
4. its step record holds the result, the analysis and the consequence for the plan, and a
   person accepted it, except that a `confirmed` record may be committed first and accepted
   with the others at the end of the run (5.8);
5. it is committed on its own branch, as one pull request per step (3.4). The commit holds
   **only the files this step created or changed, by explicit path, never `git add -A`, and
   never anyone else's uncommitted work**;
6. the plan files, the step record and `memory/PROJECT.md` are updated in the same commit
   (tick the row, record the branch);
7. `memory/attempts.jsonl` has an entry for the step, and one for each approach that was
   abandoned inside it (6.1). The entry is written before item 4, because the step record
   cites it.

The PR description states what changed, why, and how it was tested. It states as
prominently what it does **not** do or has not yet been run.

**Only what works is committed as working.** A piece that passed its tests but has not run
against real inputs is committed with that sentence in its commit message, and a piece that
does not yet work stays uncommitted.

Whether the step may push or open the PR is governed by the repository's own rules, not by
this one. A repository that reserves pushing to the user ends the step at a committed branch
plus drafted PR text, and the push happens on the user's explicit word for that chunk only.
If the tooling to open a PR is absent, push the branch, record the compare URL in the plan,
and state so; never improvise credentials.

## 5.4 — two plans, never one

- **The global plan** — one file per repository, in its `docs/`: every step in order, with
  status, owner, branch, PR and what blocks it. Every agent reads it first and edits only its
  own row. The things only the user can decide live in it under **Open decisions**, so they
  are asked once and not rediscovered.
- **The local plan** — one file per chunk, `docs/plan/local/<plan row>-<short-name>.md`,
  for this agent only. A
  chunk is a sequence of steps that share one local plan. The plan is
  written as an ordered checklist: goal, done-when, steps in the order they will be done,
  what is explicitly out of scope, and how to resume. It never contradicts the global plan;
  if it must, that goes to **Open decisions**.

## 5.5 — the handoff

Every closed chunk leaves the next agent what it needs, written as if the reader has none of
this conversation. It states what exists and what is verified versus `not-verified`, with
numbers and their source, and the exact commands, including which interpreter. It also
states the traps that already cost time, each with the id of its entry in
`memory/attempts.jsonl`, and the first action of the next step. A row in work as a ticket writes it to
`docs/plan/handoffs/` (5.12). The long-run summary
of the project is `memory/PROJECT.md` (6.8); the handoff does not repeat it. **A number in a handoff cites the file it came
from; a claim that something works states what exercised it.** A session that stops before
its phase is done writes `docs/plan/handoff.md` (6.10).

## 5.6 — parallelize inside a step, with named ownership

This rule is about the parts of one step. Parallel rows (5.1) are whole steps, each with its
own record and pull request, and the subagents of one step stay inside that step's folders.

Use subagents when sub-tasks have disjoint files and independent verification. The plan
states the split and who owns each file; anything that crosses a module boundary is
sequenced, not parallelized, because the later agent must read the earlier one's final form.
A subagent's work is verified by a pass that did not produce it (4.4); the lead owns the
commit and the plan rows.

## 5.7 — a submitted job runs what was submitted

A batch scheduler copies the batch script at submission. Editing the script afterwards
changes nothing, even while the job is held. The source files that script calls are read
when it runs. A fix to a job script therefore needs a resubmission, and **a result is read
against the script that ran, not the one now on disk.**

## 5.8 — state the expectation before the work, analyze after it, then change the plan

A result means something only against what was expected before it existed. An expectation that
is written after the result agrees with the result every time. So every step has a **step
record** in `docs/plan/steps/`, whatever its importance (3.2), and every record has the same
format (`docs/plan/steps/README.md`).

**The property that this protects is that the expectation was fixed before the work, not
that a person approved each step as it started.** Those are different requirements, and
only the first one makes a number mean anything. An expectation that the user approved
inside the plan is already fixed, so the step that implements that row needs no second
approval. Inside a task that the user approved, the tool fixes the expectation: it locks the
registration before the work, and it records the lock in a file that only grows.

### The user approves tasks, and an agent decides inside a task

A plan may hold a table `## Tasks`. A task is a piece of the work with an endpoint that a
person can check, and each row of the Steps table names its task in the column `Task`.

| Column of `## Tasks` | What it holds |
| --- | --- |
| `#` | The number of the task |
| `Task` | What the task is, in one sentence |
| `Endpoint` | What exists when the task is done, stated so that the user can check it |
| `Folders` | The folders that the task may change. The column is optional |
| `Budget` | The compute and the time that the task may spend |
| `Checks` | The committed checks that the task may change. The column is optional |

**The user approves each task, and not the rows inside it.** The approval of the plan covers
every cell of the task's row in that table. Inside an approved task an agent decides without
the user, as long as it records exactly what it did:

| What the agent decides | The record that it leaves |
| --- | --- |
| It adds a row to the task, or rewords a row that has not started | The plan. The acceptance of the task lists the rows that were added, reworded or removed since the user's approval |
| It starts a row | `step_record.py new <row> <name> --from-plan`, or `step_record.py register <row>`, locks the registration before the work and logs the lock |
| It goes on after a result, whatever the verdict | The step record, which holds the result and the analysis. No row of a task waits for a person to accept another row of it |
| It drops a row | `python3 tools/tasks.py drop <row> --reason "<why>"` |
| It changes a frozen file that the task names, or a file outside the folders of the task | `python3 tools/tasks.py note <path> --reason "<why>"` (`working-method.md` 4.10) |
| It changes a committed check that the task names | The commit. The task names the check, so no entry is needed |
| It ends the task | `python3 tools/tasks.py end <task>`, once every row of the task has a result or is dropped |

Each of these commands adds an entry to `docs/plan/task-log.jsonl`. The entry of a changed
file holds its path, a hash of the file before and after the change, the task, the row and
the reason. `step_record.py check` runs before a commit and in CI. It fails for a dropped
row without a logged reason, for a file outside the folders without an entry, and for a log
that lost a line.

**Six events stop the agent and need the user.**

1. The text of a task changes, which is any cell of its row in the Tasks table. No row of
   the task then starts until the user has approved the task as it now reads.
2. The budget of the task is used up. The agent runs
   `python3 tools/tasks.py stop <task> --because budget --reason "<what was found>"`.
3. The endpoint cannot be reached. The agent runs the same command with `--because endpoint`.
4. An accepted task is to be opened again. An agent does not reopen it; a planning session
   changes its text, and the user approves it.
5. A row is to be merged into the default branch, unless the user allowed that (5.12).
6. A frozen value or a committed check that the task does not name is to change. The task
   names its own in the columns `Frozen` and `Checks` of the Tasks table, and the user
   approved it with them. For any other, the agent records the request with
   `python3 tools/tasks.py note <path> --reason "<why>"`,
   and the change counts once the user has allowed it (4.10).

Outside every task that is in work, a change of a frozen value or of a committed check needs
the user in the same way.

**The user accepts a task once, at its endpoint.** `python3 tools/tasks.py report <task>`
prints what they read first:

- each row with its verdict and its expectation, and each dropped row with its reason;
- the rows that were added, reworded or removed since their approval;
- each recorded change of a file with its reason, and each stop;
- each change of a frozen value or of a committed check that the task does not name, with
  the user's answer to it;
- the marginal work, which skipped its review.

`python3 tools/approve.py` lists the task with that report, and the user's approval closes
every record of the task that has a result.

**A task is at its endpoint only while its numbers hold.** `tasks.py end` computes each
reported number of the task's rows again, and for a reportable row it asks for the number of
a `result-verifier` (working-method.md 4.4). The list for the user computes them once more.
It holds back a task whose number changed after `end`, and it prints the reason.

A plan without the table works row by row: the user approves each row with the plan and
accepts each record, as the rest of this section describes.

### An approval is an entry of the approvals file

Every decision that is the user's is one line of `docs/plan/approvals.jsonl`:

- the approval of the plan and of each of its tasks, and the acceptance of a task;
- for a row outside the tasks: the approval of the row, of its marginal work
  (`change-scope.md` 3.2) and of its step record, and the acceptance of that record;
- the reversal of a dead end;
- a change of a frozen value or of a committed check that no task in work names
  (`working-method.md` 4.10);
- the cap of rows in work, and the permission to merge;
- the confirmation of an answer that was passed on in the user's name (5.12).

The user approves with one answer:

1. The agent shows the user what waits. `python3 tools/approve.py` lists it, with what each
   item covers and how it differs from what the user approved before.
2. The agent runs `python3 tools/approve.py ask`, or `ask 1 3` for the numbered items, and
   asks the question that it prints with the question prompt. The question is asked word for
   word, as the only question of the prompt, with the options `Approve` and `Not yet`.
3. The hook `record_approval.py` records the answer `Approve` as one entry of the file.

The hook refuses a question that offers an approval in other words, before the user sees it.
It records nothing for an answer that came with a note, for an answer to an earlier prompt,
or when what waits changed while the question was open. In a terminal of their own the user
can approve the same list with `python3 tools/approve.py sign all`, which asks for a typed
`yes`, and `step_record.py approve` and `accept` approve one item in the same way. These
commands refuse to run without a terminal. `guard_step_record.py` denies them to an agent,
and it denies a write to the two files and a command that starts the hook.

The lines `Status: approved`, `Approved by`, `Registered` and `Plan reviewed by` tell the
reader what was approved. A line without an entry behind it counts for nothing: the plan or
the record reads as a draft, and `step_record.py check` fails.

Each entry names the entries before it, so the entries after a changed or removed entry do
not count. The tools also compare each of the two files with the committed one. A file that
lost a committed entry counts for nothing until it is restored, and the check fails for the
change that lost it.

**No entry proves that a person gave the answer.** An agent that sets out to approve in the
user's name can still do it, for example with a script that sends the hook an answer that
nobody gave, or one that calls the function that writes the entry. Every such approval is a
dated entry in the diff of `docs/plan/approvals.jsonl`, which the user reads with each commit
and pull request. The end of `change-scope.md` lists what is not enforced.

### Two routes to a locked registration

| Route | When | Who locks it |
| --- | --- | --- |
| **From the plan** (the normal route) | The plan row states the five parts of the registration, and the user approved its task, or the plan and that row | The tool, through `step_record.py new <row> <name> --from-plan` |
| **At the step** | The row has no registration, because the step was added after the plan was approved | Inside an approved task, the tool, through `step_record.py register <row>`. Outside the tasks, the user, through the list of `approve.py` |

On the first route the agent runs the command itself. For a row of a task, the tool refuses
unless the user approved the task as it now reads, and it logs the lock. For a row outside
the tasks, it refuses unless the user approved `docs/plan/PLAN.md` and that row. In both
cases the plan holds a `### Row <n>` section with all five parts, and the tool writes the
hash of that row into the record. From then on `step_record.py check` fails whenever that
row has changed, so **a registration still cannot be reworded after the work**. The line
`Status: approved` is written by the tool, and it counts only with the entry that backs it.

The lock is verified against the text of the row it cites, and not against the status of the
plan. A planning session that sets `Status: draft` to work on later rows therefore does not
break the locks of the records that have already run.

### A row outside the tasks that was added or changed after the approval

For the rows that name no task, the approval of the plan records one item for each row that
states a registration or is a setup row. The item holds a hash of the text that the user read and the cells of the row: the
step, the done-condition, the kind, the importance, the tests, the budget, the folders and
what the row waits for. A row that is added later, or whose registration or cells change
later, is not covered, and `step_record.py new <row> <name> --from-plan` then refuses to
create a record from it. `step_record.py check` fails for a record in work whose row changed.
This closes a gap that the approval of a whole plan would otherwise leave. Without those
items an agent could write a row of its own under an approved plan, or give an approved row
a larger budget or a weaker kind. It could then start work that nobody had read.

A row that the user has read again is approved on its own, and the rest of the plan stays as
it is. `python3 tools/approve.py` lists the row, and the agent asks the user with the
question of `approve.py ask`. The approval is refused for a row whose registration no longer reads as its record states it,
because that record is locked to the text of the row as it was. Work that has started is
corrected by a new row that opens with `Restarts row <n>:` rather than by a second approval.

When the user approves a revised plan, the list of `approve.py` first shows how each task
and each row outside the tasks differs from the last approval. It names the new ones and the
cells or registrations that changed, and it counts the rows that read as before. The user therefore sees what they have not
approved yet, and a row that was reworded while the plan was a draft is named.

A `Blocked by` cell holds row numbers, or `—`. A row whose cell cannot be read in that way
does not start, because a row that waits in words would otherwise start before the row that
it waits for.

A plan that was approved before approvals were entries states its approval as text. The user
confirms it once: `python3 tools/approve.py adopt` lists what the files state and leaves out
a row that changed after its line was written, and the agent asks with the question that
`python3 tools/approve.py ask adopt` prints (`docs/plan/README.md`).

The work of a step then runs in this order:

| Order | What is written | By | Skill |
| --- | --- | --- | --- |
| 1 | **The registration**: the investigation, the assumptions, the expected outcome, what each possible outcome will mean, and the discretion (5.10) | The user, in the plan row; or the agent, on the second route | `/plan-project`, or `/register-step` |
| 2 | **The lock**: inside an approved task, by the tool; outside the tasks, by the user's approval of the plan or of the one record | The tool, or the user | `step_record.py new --from-plan`, or `register` |
| 3 | The work of the step | The agent | `/work` |
| 4 | **The result**: what was observed, with evidence | The agent | `/reevaluate` |
| 5 | **The analysis**: the verdict against the registration, and each assumption as held, not held or not tested | The agent | `/reevaluate` |
| 6 | **The consequence for the plan**: what changes in the remaining steps, written as proposals | The agent | `/reevaluate` |
| 7 | **The acceptance**, which closes the record | The user, for the task at its endpoint, or for the one record of a row outside the tasks | The list of `tools/approve.py` |

### Setup rows have a short record

A setup row builds what later rows run on and reports no number, so it has no expectation to
lock. `step_record.py new <row> <name> --from-plan` creates its short record from the
approved plan. The record holds the step, the done-condition and the budget, and it is
locked to those cells of the row. The agent does the work, puts the output of the done-condition command into the Result
in a code block, and runs `step_record.py done <row>`. The tool refuses while the Result
holds no code block, and `guard_step_record.py` denies an edit that writes the line `Done`
by hand. The agent then tells the user in one line that the row is finished; nothing waits
for an answer. The report lists setup rows apart from the results (5.11).

### A confirmed result does not hold up the next step

A record that waits only for a person to accept a **confirmed** result is not in work, so
the next step starts while it waits. The user reads those acceptances together against the
report that `tools/report.py` generates (5.11), rather than once per step in the middle of
the run.

**A verdict of `contradicted` or `undecided` does hold up the rows that wait for it.** The
result that disagrees with its expectation is the one that may move the rows that follow,
and a run that carries on past it builds on a plan that the result has called into question.
So no row that lists it under `Blocked by` starts until the user has read that record. Rows
that do not wait for it go on (5.1). In a plan without a Touches column, it holds up every
later step, because one record at a time is `open` or `awaiting analysis` there.

**Inside a task no result waits for a person.** The rows of the same task that wait for a
row start once it has a result, whatever the verdict, because the user approved the task
and reads every result at its endpoint. A dead end is the exception: no row that waits for
it starts, and the agent drops those rows or adds a row that does not wait for it. A row of
another task follows the rule above: it starts after a `confirmed` result, and after a
`contradicted` or `undecided` one it waits until the user has accepted the task of that row.

Three properties hold:

- **The registration is not edited after it is locked.** The assumptions and the expectation
  stay as they were written, also when the result shows that they were wrong. The analysis
  is written on top of them. A correction is a dated entry under **Amendments**.
- **An expectation states a result that would contradict it** (4.6). A registration in which
  every outcome leads to the same next step decides nothing, and the plan needs a different
  step.
- **The plan changes after the analysis, and only then.** The agent writes its proposals
  under **Proposed steps** in the global plan, and only the changes that the result forces
  on the remaining rows. New work that the result suggests goes into the task queue
  (`change-scope.md` 3.7). A change of the plan rows is a planning session (5.0); the agent
  of a step changes only the status and the branch of its own row. **A row that a locked
  record cites is changed only in a planning session**, because changing it breaks the lock
  of a record that has already run, and the record then fails `check` until an Amendments
  entry states what happened.

### Dead ends and restarts

The analysis of every step also states whether the step still reaches the end goal, on the
line `Reaches the end goal:` (`docs/plan/steps/README.md`). A step that failed in a way that
no later row can route around is a **dead end**, and both maps show it in its own color
once a person accepts the record. The consequence for the plan then covers every row that
waits for the dead end, and a later result that changes the answer for a closed record is
added under that record's **Amendments**. An entry there that turns the answer of an accepted
record from "no" to "yes" counts once the user approved it, for which
`python3 tools/approve.py` lists the record, because the rows behind a dead end would
otherwise start on an agent's word. An entry under Amendments of a closed record is
never changed or removed, and `step_record.py check` fails when one is. When the scope changes, a planning session may
restart a finished or dead-end step by adding a row that opens with `Restarts row <n>:`;
the old row and its record are not reopened.

The acceptance notes a record that lacks the line, and the plan map lists
such steps as not re-evaluated. Neither refuses the record, because records analyzed before
the line existed lack it too. That the line is written is therefore **not enforced**.

A correction that is no row of its own (3.2) needs no record. The lines `Status`, `Approved by`,
`Registered` and `Plan reviewed by` of a record are set by the tools: when the user approves
or accepts, and when a registration is locked from the plan or inside a task. An agent sets
none of them by editing the file, and a line that it wrote would count for nothing.

### What waits on the user, in one list

The work stops in several places, and each of them is held in a different file:

- a task that is new, changed or stopped, or that is at its endpoint;
- a record of a row outside the tasks that awaits acceptance;
- a decision with no answer;
- a queue item that an agent raised;
- marginal work whose breakdown nobody approved (`change-scope.md` 3.2);
- a row outside the tasks that the approval of the plan no longer covers;
- an answer that was passed on in the user's name and that they have not confirmed;
- a cap or a permission to merge that reads otherwise than the user approved it;
- a line that states an approval without an entry.

A person who reads only the last message of a run sees the one item that the run created, and
the others can then sit for weeks while the rows behind them stand still.

`tools/waiting.py` reads all of them and prints one line for each item, oldest first, with the
age of the item and what settles it. The items that an approval settles are also listed by
`python3 tools/approve.py`, and the user approves them together with one answer:

```bash
python3 tools/waiting.py
```

The age is the date of the commit that wrote the line, so an item that is not committed yet
says so. The agent runs this at the end of a run and names what waits with its age, and not
only the item that the run itself produced.

## 5.9 — search what is published before a method is planned

A plan that implements a method, compares methods, or reports a number against a baseline
starts with a search of the literature and of public code. The search runs **in the planning
session**, through subagents (`/survey-prior-work`), also when the user supplied background
papers, because the background may not hold the one source that matters. When `/onboard` has already
searched, the planning session reads its entries in `docs/plan/prior-work.md` and searches only
for the methods and comparisons that they do not cover.

The result is `docs/plan/prior-work.md`, and it has three uses:

- a method that already has a usable implementation is reused, not written again;
- a published number becomes the expected outcome of the step that reproduces it (5.8);
- a statement that nothing exists carries the list of the queries that support it.

The implementation sessions receive files, not the planning conversation (5.0). A finding
that is not in `prior-work.md`, and that no plan row cites, does not reach the step that
needs it, and the work is done twice. So each plan row that implements or compares a method
cites its entries, and the step record of that row cites the same ids.

A citation, a number or a quotation is never written from memory. An entry whose source was
not opened is `not-verified`.

## 5.10 — what the agent decides alone, and where it stops

The approval of 5.8 does two jobs at once. It locks the expectation, so that the result can
contradict something, and it authorizes the work. The first job needs one gate before the
work, and one is enough. The second has been enforced continuously, by every rule that
forbids a guess, and **a rule that forbids a guess without stating an alternative turns each
unlisted thing into a stop.** An agent that stops at each one spends the user's time on
decisions that the user has already taken in substance.

So the registration carries a fifth part, **Discretion**, and the approval covers it. Inside
the envelope that this part declares, the agent decides and records. It does not ask.

**The envelope is the assumptions.** Every assumption of a registration states the
observation that would show it false (5.8). While all of them hold and the budget is
unspent, the user has already approved what happens, because the user approved the record
that predicted it.

### The step ends when the done-condition is met

The done-condition is a ceiling (`change-scope.md` 3.1). When the command shows the result
that the row requires, the step is finished, whatever the agent can still see to do. This
stop involves nobody: the agent closes the step and runs `/reevaluate`, and the work that it
can see from there goes into the task queue (3.7).

A wide envelope makes this failure easier, which is why the budget row exists. The budget
ends a search that the done-condition has not ended.

### The three edges where the agent stops and asks

The agent stops at exactly three edges, and at no other. Every other rule of this framework
that requires a person to act is an instance of the second edge, among them a scheduler whose
`agent_may_submit` is false (6.6) and a threshold that `docs/plan/frozen/` has not pinned.

1. **The budget of the step is spent.** The agent reports what it has and what continuing
   would cost.
2. **A decision would change something that the step does not own.** That is a frozen value,
   the end goal, a plan row, a number that has been reported, a resource that
   `.local/environment.json` does not allow (6.6), or anything that another step depends on.
   The finding that the step does not serve the end goal also belongs to this edge. The
   decision goes to **Open decisions**.
3. **An assumption turned out false, in a reportable row.** The expectation no longer
   applies, so a result produced after that point would be read against a dead prediction.
   The agent stops, and `/reevaluate` records that assumption as not held. **An exploratory
   row does not stop here.** Its purpose is to learn what the later rows should do, and a
   stop leaves a partial result that the user must piece together. The agent writes into the
   Result that the assumption did not hold, with the date and what it changed in the run.
   Then it continues to the done-condition or the end of the budget. `/reevaluate` then opens the
   Result with one account of what was tried, what was seen and what it means for the next
   rows. **An input that is absent and that
   neither the plan row nor the Discretion part anticipated is this edge**, because every
   assumption states its source. It is not a license to continue with `not-verified`.
   **An assumption whose failure the expectation already answers is not this edge.** When
   the registration writes "covered by the expectation" on that assumption's line and says
   what follows if it fails, the prediction still applies after it fails; the agent goes on,
   and `/reevaluate` records it as not held and covered.

### Inside an approved task, the agent stops at the edges of the task

The three edges above hold for a row outside the tasks. Inside a task that the user approved
(5.8), the agent decides at each of them and records what it decided:

| Edge | What the agent does inside an approved task |
| --- | --- |
| The budget of the row is spent | It ends the row with what it has, or goes on while the budget of the task allows it, and writes the choice into the Result |
| A frozen file or a committed check that the task names, or a file outside its folders, would change | It makes the change. A frozen file and a file outside the folders are recorded with `python3 tools/tasks.py note <path> --reason "<why>"` |
| A frozen value or a committed check that the task does not name would change | It stops at this edge, as a row outside the tasks does. It records the request with the same command, and the change counts once the user has allowed it |
| A row of the same task would change | It adds, rewords or drops the row. A dropped row is recorded with `python3 tools/tasks.py drop <row> --reason "<why>"`, and a row whose record is locked is replaced by a new row |
| An assumption turned out false, in a reportable row | It records the assumption as not held and reports the number with that statement, or it drops the row with the reason |

The agent stops the task and tells the user in two cases:
`python3 tools/tasks.py stop <task> --because budget --reason "<what was found>"` when the
budget of the task is used up, and the same command with `--because endpoint` when the
endpoint cannot be reached. A stopped task starts no row until the user has approved it
again. The end goal, the text of a task, a number that has been reported for an accepted
task, and a resource that `.local/environment.json` does not allow (6.6) stay the user's to
decide in every case.

### A stop holds up one row, not the run

When a step stops at one of these edges, the agent writes the question under **Open
decisions** of the global plan, with the row that it blocks. It then starts or continues the
next ready row (5.1), if the cap allows one. In a run, `tools/tickets.py ask` writes the question,
and the answer wakes the same agent (5.12). At the end of the turn, it asks every open
question in one message, so that the user answers them together rather than once every few
minutes. The run ends only when no ready row is left.

### Everything else is the agent's to decide

Everything else is decided by the agent and written into the choices table of the
Investigation part, with the reason and the alternative that was rejected. The user reads
them at the acceptance (5.8, row 7), which is a gate that already exists. **The review moves
from before each decision to after all of them. It does not disappear.**

### What the Discretion part states

Three columns: what may be decided, the bound on it, and what turns it into a stop. **The
first row is always the budget**, in the unit that the plan row uses. A step that changes a
committed test or another locked check has a row `Checks that change`, whose bound lists the
files in backticks (4.10). Without that row the checks stay locked during the step. A setup
row writes `Checks that change:` and the files at the end of its `Done when` cell.

Where the step spends nothing that can be measured, such as a step whose `Resource` column
is `none` because its work is a workflow file, the budget row states "the done-condition
bounds this step" and no figure is written. **An invented figure is worse than no budget**,
because a plausible value cannot be told from a measured one once it is written down
(Rule 1, and 6.2).

`python3 tools/step_record.py check`, `register` and the user's approval all refuse a record
whose Discretion part holds no budget row. **They check that the row is present; they cannot check that the
bound is real.** A row reading "whatever the work needs" passes the tool and breaks this
rule, and the person who reads the record before approving it is the one who catches that.

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | 40 minutes of processor time on this machine, no job | The bound is reached |
| Which inputs the comparison runs on | Any subset of the fixtures that the plan row names | The subset would fall below the size that the registration states |
| How the baseline is implemented | Any route through the existing read-only code | A new build of the input data would be needed |

A row that states no bound is not a discretion row, and "whatever the work needs" is not a
bound. A decision that the agent cannot bound belongs in **Open decisions** of the global
plan.

### What this costs

The user reviews a batch of decisions after the fact instead of approving each one before
it. When the envelope was drawn badly, more work is wasted before the user sees the error.
**The budget is the bound on that waste**, which is why it is the one row that every
Discretion part holds.

## 5.11 — a run ends with a report, and the report is generated

A run of the plan produces step records, attempt entries and plan rows, and none of them is
addressed to the user. A reader who wants to know what the run established would otherwise
open every record and compare each result with the expectation that was locked before it.
That comparison is the deliverable of a run, so it is written, and a tool writes it:

```bash
python3 tools/report.py check   # would the report state anything untrue?
python3 tools/report.py write   # docs/reports/<date>-run.md
```

**The report is derived, never written by hand** (Rule 1). Every sentence of it comes from a
file that the run already wrote, read through the tool that owns that file, so it cannot
disagree with the records. What it adds is adjacency: the expectation as it was locked, the
result, and the verdict stand next to each other in one block per step, where a mismatch
between them is visible in one line. It follows the four sections of
`docs/templates/report.md` and opens with the end goal, quoted from `CLAUDE.md`
(`writing-style.md` 7).

A run writes the report when it reaches the end of the plan, and also when it stops early,
because a run that stopped at an edge of 5.10 is exactly the run whose reader needs to know
where it stopped. The report states the denominator everywhere: how many of the plan's rows
produced a result, and which records are still in work (4.5).

### What the report refuses to state

Five conditions stop the report from being written, because under each of them it would
state something untrue:

| Condition | Why the report would be wrong |
| --- | --- |
| The plan row that locked a record has changed | The expectation that it would print is not the one that was approved |
| A verdict of `confirmed` while a line of the analysis marks an assumption as not held, and the locked Assumptions part does not mark that assumption as covered by the expectation | The result was read against a prediction that had already stopped applying (5.10, third edge) |
| A verdict with an empty Result section | There is nothing for the verdict to be a reading of |
| A plan row whose status says it ran, with no step record | The report would leave that row out without saying so |
| The rows or the records cannot be read as the plan states them. This covers a row line that cannot be read, a status outside the four, a row number that appears twice, and a Steps table without its `#` or `Status` column. It covers a second `## Steps` section that holds rows, a second table of steps with other columns, and a table of steps outside `## Steps`. It covers a code fence, or a comment that opens a line, that is never closed. It covers a line of Steps that looks like a row and is not counted, such as a row inside a comment, a code fence or a quote. It also covers a record that is misnamed, that has a registration changed after approval, that states a verdict nobody approved, or that shares its row with another record | The report would count the rows, their status or the pairing of results with rows wrongly |

Everything else that is missing is written as `not-verified` or as a count with its
denominator, never left out in silence. A defect that changes no word of the report, such as
a `Blocked by` cell that is not a list of rows, is left to the plan page (6.11). The report
runs in pre-commit and in CI, so otherwise it would block every commit over such a defect.

### What the report cannot check

**The second condition is a text match, and this is what it tests:** a line of the Analysis
that holds an assumption id (`A1`, `A2`, …) and the words "not held". An analysis that
records a failed assumption in other words passes it, and so does one that names no id. It
is narrow on purpose (4.6): it fires on the form that 5.8 row 5 asks for, and it does not
pretend to read the prose.

**No check here can tell whether a verdict is a fair reading of its result.** No tool can.
That is why the three are printed next to each other, and why a person accepts the records
after reading the report (5.8, row 7). Treating the report's silence as agreement is the
error that 4.6 warns about.

## 5.12 — a run keeps going, and dispatches by rule

A **run** is a goal over some rows of the approved plan, with a budget of turns and hours. One
session, the **lead**, carries it through many turns without a message from the user. Two things
usually end such a session early: nobody starts its next turn, and it does the rows one after
another because nobody told it to dispatch. Both are decided here instead of by the model.

**A ticket** is one row in work: its worktree, its branch, its step record, its handoff note and
the one agent that owns it. A row that is too large for one agent holds several tickets, as
stated below. `tools/tickets.py` keeps the tickets, and every row of a run is one.
A ticket ends only when `tickets.py end` has seen `python3 tools/verify.py` pass in its worktree
(4.10): with `--fast` for a marginal ticket, and in full for every other, one that states no
importance included (3.2). A row that holds an important ticket closes on the full form. `end` also
asks for the review of everything that is not marginal, as stated below. The gate
at the end of a turn judges the lead on its own checkout, and never on the work of a ticket.

### The loop

`python3 tools/tickets.py goal "<goal>" --turns 40 --hours 8` opens a run and prints one `/goal`
line. After each turn Claude Code compares the condition of that line with the conversation, and
starts the next turn while it does not hold. **That evaluator reads the conversation and runs
nothing**, so the check has to print its answer. Each turn of the lead therefore has three
parts: `tickets.py next`, what it prints, and `tickets.py check`.

| `check` prints | Meaning | The loop |
| --- | --- | --- |
| `RUN CONTINUES` | A row may start, an agent works, a job is out, a merge that the user allowed is open, or the full verify has not passed on the finished state | Goes on |
| `RUN DONE` | Every row of the run is settled and merged into this checkout, and the full `tools/verify.py` passed on its present commit | Ends; the lead writes the report (5.11) |
| `RUN WAITS` | Only the user can move the rows that are left | Ends, because a further turn would only repeat the question |
| `RUN SPENT` | The turns or the hours are used | Ends; nothing new starts |

**The last thing before `RUN DONE` is the full verify of the merged state.** Rows that passed
one by one may still not work together. Once every row is settled, `next` and `check` ask for
`python3 tools/tickets.py verify`. The lead runs it as a background command and does not poll. It
runs `python3 tools/verify.py` in the lead's checkout and records the answer for the commit.
`check` itself never runs it, because it runs at every turn. The verdict stays `RUN CONTINUES`,
with the reason, when the verify failed, was cut off or took more than two hours. It stays so too
when the record cannot be read, a commit came later, or a change is not committed. After a
failure the lead reopens the ticket whose work is the cause, and the row when its tickets have
joined it. When no ticket is the cause, it
tells the user. When the budget is used first, the verdict is `RUN SPENT` and says that the pass
is missing.

The budget of a run bounds the lead. The budget of each row stays its own (5.10). How to start a
run, and what belongs in personal settings, is in `docs/long-runs.md`.

### When to dispatch, and how many

| Situation | What the lead does |
| --- | --- |
| `tickets.py next` lists rows under "Dispatch now" | One background `row-worker` subagent for each listed row, all in one message, in the same turn. It asks nobody |
| It lists one row | The same, with one subagent. The lead keeps its context for the run |
| Two or more searches or readings that do not need each other, such as the literature of two methods | One subagent for each, at most three at once |
| Rows that share a folder, or a row that waits for another | Nothing. `next` holds them back |
| A correction that is no row of its own (3.2), a question to the user, a merge, a plan row's own cells | The lead does it itself |

**At most as many row agents run at once as `Rows in work at once:` in `docs/plan/README.md`
states: three by default, and four is the practical limit.** They all spend from one subscription, and the lead reads
every report. Inside a row, helpers run one at a time. A row that is paused or asks keeps its
place, because it still holds its folders.

Outside a run the same table holds, except that a session which was asked for one row works that
row itself.

### A row may hold several tickets

A row is broken down in the table under `## Tickets` of `docs/plan/PLAN.md`, one line for each
ticket, such as 3.1 and 3.2. The line states one done-condition, the importance (3.2), the folders,
the tickets that it waits for, and its chain to the end goal. **The registration stays with the
row, so a breakdown needs no approval before its work starts.** It is written before the work of
the row starts. The mark `marginal` is the exception: it counts only once the user approved the
breakdown (3.2), or, for a row of a task, once the user approved that task. The acceptance of
the task then lists the marginal work, which skipped its review. A row without a line there is one ticket.

| Point | Rule |
| --- | --- |
| What is refused | A line that is no whole ticket: a cell is missing, the id is unknown or repeated, a folder lies outside the Touches cell of the row, a wait is unknown or runs in a circle, or the chain is broken, as stated below. The tool names the line and does not start its row, or any row when the line names none |
| Importance | A ticket that states none is important. What refuses a marginal row (3.2) refuses a marginal ticket, with the kind and the load-bearing mark of its row |
| Running at once | Tickets of one row whose folders do not overlap run at once. One that overlaps another starts after that one has joined the row. Another row meets all the folders of this row until this row closes |
| The cap | Each ticket in work counts. An open row with no ticket in work keeps one place |

**Each important ticket states its chain to the end goal.** The chain has three parts:

| Part | A ticket states it in | A whole row states it in |
| --- | --- | --- |
| What the work produces | **Ticket** | **At a glance**, "In plain words" |
| What uses that | **Used by**: a ticket, a row, or a part of the end goal by its name in **Overview** | **Overview**, the part that lists the row |
| What would be lost without it | **Lost without it** | **At a glance**, "Why it is needed" |

Followed upward, each user has users of its own, up to a part of the end goal and so to the user's
words, which are the quoted lines in `CLAUDE.md`. One user that leads there is enough. An important
ticket is refused when a part is missing, when its users run in a circle, or when the chain stops
before the goal: at a ticket that names no user, at a row that is dropped or in no part of the
Overview, or because `CLAUDE.md` quotes no goal. A user that does not exist is refused in any
ticket. A marginal ticket may state no chain. For a whole row nothing is asked twice:
`tools/plan_map.py check` already refuses a row without its line or its part.

`python3 tools/tickets.py chain 3.1` prints the chain, and `chain 3` that of a row. **When anybody
asks how a piece of work helps, the answer is that output with the latest evidence**, and not a new
explanation. The tool finds names and links. That the named user really needs the work, and that
the loss is real, is **not enforced**: the plan critic judges it, and the user when approving. A
chain that is written after the approval has been judged by neither, so say so when you present it.
The approval of the marginal work of that row does not judge it either.

A table written before the last two columns existed keeps working. Its tickets start without a
chain, and `chain` says what is not stated and goes on from the row. A breakdown that is
written now has the columns.

**The work comes together on the branch of the row.** Several worktrees share one step record, so
one place holds it and one agent writes it:

1. `tickets.py start 3.1` opens the row first: its worktree, its branch `step/3-<name>` and the
   locked record, committed there. The ticket gets its own worktree on a branch cut from that one.
2. The agent of a ticket reads the registration in its copy of the record and never writes that
   file or the plan cells of the row. `end` refuses a ticket that changed the record. What the row needs to
   know is in the handoff note.
3. After `end`, the lead runs `tickets.py join 3.1`, one ticket at a time. It merges the commit
   that `end` checked into the branch of the row. This is not a merge into the default branch, so
   it needs no answer of the user. On a conflict nothing changes, and the ticket is reopened: its
   agent merges the branch of the row into its own and ends again. Questions that several tickets
   asked are no conflict: `join` puts the lines that `ask` wrote one after the other.
4. When every ticket has ended and joined, `next` dispatches the row itself, and `start 3` gives
   its worktree to one agent. That agent runs the done-condition of the row on the joined work,
   goes through the stages of the row's importance, and writes and closes the record. Its review
   may rest on the reviews of the tickets, and looks at how their parts fit. `end 3` runs the verify
   command again, on the joined work, and in full when a ticket of the row was important.
5. The row is one pull request, as any row (3.4). A follow-up after step 4 reopens the row, and
   not one of its tickets.

### What a ticket has to pass

| Work | Verify command | Review | Who merges it |
| --- | --- | --- | --- |
| Marginal, and the user approved the breakdown (3.2) | `--fast` | None | The lead: a ticket joins the branch of its row, and a row goes to the default branch when "May the agent merge" is answered with yes |
| Marginal, without that approval | As important work | As important work | As important work |
| Important | Full | One, of its committed work | As above, after the review |
| Load-bearing row | Full | Two, by different reviewers | A person |
| A setup row, and a ticket in one | As its importance asks | None: the kind fixes its stages (3.2) | As above |

A row that holds an important ticket is important when it closes, so the joined work has a review
of its own. That review may rest on those of the tickets.

**`end` asks for a review that the reviewer filed for the work that is being ended** (4.4). The
agent of the ticket commits the work, prints the prompt with `python3 tools/review.py prompt` in
the worktree and starts an `independent-reviewer` with it. The reviewer files the record
`docs/reviews/review-<state>.md` and a receipt in `docs/reviews/receipts.jsonl`. The agent of the
ticket answers the findings in the record and commits both files. A record that the agent of the
ticket wrote itself does not count.

- **The state** covers every file that the ticket changed against the branch that it goes to, as
  committed, and the id of the ticket. A later commit that changes such a file makes the review
  stale, and so does the record of another ticket. What closing writes is left out: `docs/plan/`
  except `docs/plan/frozen/`, `docs/reviews/`, `docs/reports/`, `docs/notebook/` and `memory/`.
- **The reviewer** is the agent that filed, with the id that Claude Code gave it. It is not the
  agent that `tickets.py agent` recorded for the ticket, and a load-bearing row needs two
  different reviewers.
- **A ticket that changed no file outside those folders** still needs a review, of its result. A later
  change of that result is not noticed.
- **A follow-up** needs a new review when it changed the work, and none when it did not.

`join` and `next` ask again before a merge. When the plan changed so that the approval no longer
fits, or a commit came after the review, the ticket is reopened for the review.

**`end` also computes the reported numbers of a row again** (4.4). It runs the command of each
line of `### Reported values` in the step record and refuses a number that the command does not
print. For a reportable row it asks in addition for the number of a `result-verifier`. A setup
row and a ticket inside a row are not asked.

The receipts show that an agent of the reviewing kind filed for this state. What the tool cannot
show is how well that agent looked: the record states what was tried, for the user to read. A
program outside the tools can still write a receipt, and `python3 tools/review.py check` lists
every receipt at each commit for the reader of the pull request.

### Tickets do not collide

`tickets.py start` cuts one worktree and one branch per row under `.claude/worktrees/`, locks
the record there, and links `.local/`. It does the same for a ticket inside a row, with the branch
of the row as its base. It refuses a row that is not ready, a row past the cap, a
row whose folders overlap a row in work, and any start while the plan holds uncommitted changes.
The guards on frozen values, on registrations and on the code folders judge a file in the
checkout that holds it, so an agent in a worktree meets the same guards as the lead.

### A wait is a pause, not a turn

An agent that submitted a job runs `tickets.py pause <row> --job <id>` and ends its turn. On a
machine without Slurm it gives `--until "<command>"`, a command that exits 0 once the work is over. The
lead keeps **one** `tickets.py watch` running as a background command for all waits. It asks the
scheduler once a minute without the model, and returns when one wait is over or after 110
minutes, so a long queue costs about one turn in two hours. The lead then runs
`tickets.py wake <row>` and sends the printed message to the agent. A scheduler that does not
answer is not a finished job: the wait goes on. **The end of a job is not its success.**

`wake` reads how the job ended from the scheduler: from `sacct`, and from `scontrol show job`
on a cluster that keeps no accounting. The message names the state and the exit code. For a
job that failed, timed out, ran out of memory or was cancelled, it tells the agent to finish
the run as `failed` or `stopped`, and that the output is not a result. When no command states
the end, the message says that the end state is not known. The ticket keeps the id of the job
and its end state. A wait with `--until` has no such reading: its end state is what the command
and the log of the job show.

### A stop becomes a question, and the answer wakes the same ticket

At an edge of 5.10, the agent runs `tickets.py ask <row> "<question>"`, which writes the question
under **Open decisions** in its branch, and ends its turn. The other rows go on. The lead
puts the open questions to the user in one message, once. When the user answers, the lead runs
`tickets.py answer <row> "<the user's words>"`, which writes the answer beside the question, and
sends the printed message to the agent that asked. That agent still has its whole
conversation, so nothing is read again.

**Only the user answers.** The lead passes on the user's words and adds none, and it does not
answer a question to keep a run going. The tools cannot tell who typed an answer, so every
answer waits for the user's confirmation: `tools/waiting.py` and `python3 tools/approve.py`
list it with its words, and the record of a row that the answer unblocked is not accepted
before the user confirmed it. The work goes on meanwhile.

### A follow-up reopens the ticket

A red CI run, a review comment or a question about a row that ended goes to the agent that did
the work: `tickets.py reopen <row> --reason "<follow-up>"`. A second agent would read
everything again and could undo a decision whose reason it never saw. The locked registration stays
as it is. Work that changes the row's question is no follow-up; it is a new row (5.8).

An agent can be lost, for example when its session was deleted. Only then does a new `row-worker`
get the ticket, with the brief that `wake`, `answer` and `reopen` print, and it starts from the
record, the handoff note and the branch.

### Each ticket leaves a handoff note

`docs/plan/handoffs/<row>-<name>.md` states what was decided and why, what failed, what is
verified and what is not, and the first action for whoever continues (5.5). The agent writes it
during the work. `tickets.py end` refuses while a part is a placeholder, while the
record is not settled, while a change is not committed, while the review is missing, or while the
verify command fails. The brief of a row that waited for
this one points to its note. That a note is true is **not enforced**; a reviewer opens what it cites.

### Merging

This is about the default branch. A ticket inside a row joins the branch of its row instead.

A row that waits for another needs that row's branch in the default branch. The lead merges a
finished row only when the session-zero table of `docs/plan/README.md` answers "yes" to "May
the agent merge a finished row" and the user approved that answer, and never a load-bearing row
(3.2). The approval of the plan covers the answer as it reads then, and a later "yes" counts
once the user approved it, for which `python3 tools/approve.py` lists it. That answer holds for a
marginal row, which nobody reviewed, only while the user's approval of its breakdown fits. Without that answer the
finished rows wait for the user, and a run ends with `RUN WAITS` at the first row that needs one.
