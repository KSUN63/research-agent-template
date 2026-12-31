---
name: plan-project
description: Planning session. Draw the path to the end goal on the map and revise it with the user until they confirm it; then search prior work through subagents and turn the path into docs/plan/PLAN.md - ordered steps that each have a done-condition, an importance and a test plan - and obtain the user's approval. Use after /onboard and before any implementation, and whenever the plan must be revised. Writes no code under src/.
allowed-tools: Read, Grep, Glob, Bash, Write, Edit, Task, Agent, Skill, AskUserQuestion
---

# Planning session

`docs/rules/sequencing.md` 5.0 and 5.4, and `docs/rules/change-scope.md` 3.1 to 3.5 are
the authority. This session ends with a plan file and an approval. It writes no code in
the code folders (`src/` unless `pyproject.toml` lists others); the phase gate denies such an edit until the plan is approved.

The plan file is the only thing that the implementation sessions receive from this session.
Write it for a reader who has none of this conversation.

## 1. Read

- The end goal in `CLAUDE.md`, and `docs/plan/README.md` (session zero answers, decisions).
- `python3 tools/environment.py check` — the resources that the user allowed.
- `/recall-attempts` — what was already tried toward this goal.
- `memory/PROJECT.md` and `docs/plan/prior-work.md` — what the project has established, and
  what is already published.
- The code that exists: entrypoints, `contracts/capabilities.json`, the tests.
- The goal and its parts that the user confirmed in `/onboard`, under **Goal and parts** in
  `docs/plan/README.md`, and for an adopted folder `docs/plan/adoption.md`. The plan follows
  those parts; a part that the plan splits further keeps its name.
- **The user's own plan**, **Lines of work** and **Budget** in the same file, and
  `docs/plan/exploration.md` when it exists. The plan keeps the lines apart: a row of one
  line is never blocked by a row of another line unless it needs its result. Each idea of
  the user is in a row, in the task queue, or named with the reason why it is in neither.
- The open items of `docs/plan/queue.md`. This is the session where the user decides them.

## 2. Agree on the whole path, on the map

The user confirms the path to the end goal before any step is worked out, because the
details of a step are wasted when the path changes. Ask as `/onboard` does: one question at a
time, a choice through the question prompt, an open question in plain text, and nothing that
the user has already answered.

1. **Draw the path.** When `/onboard` already drew it, `docs/plan/PLAN.md` holds
   `Status: outline`. Start from that outline instead of drawing it again. In sub-step 2, also
   say what changed since setup, and show each step marked "To revisit" with what is now
   known about it. When the **Decision log** does not record that the user confirmed the map
   at setup, say that setup stopped before then. Otherwise set `Status: outline` in
   `docs/plan/PLAN.md`, and write only its
   sections **At a glance**, **Overview** and **Steps**. Step 5 describes the first two. Take
   the steps from the plan and the parts that the user confirmed, in the user's order and
   words. In this outline a cell that is not known yet is `not-verified`, and **Done when**
   says in plain words what will show that the step is finished. A step that needs a run
   (6.12) says so in its plain line, with a rough cost that is labeled as an estimate.
2. **Show it.** Build and publish the map as step 7 describes, and give the user the link. Say
   in a few sentences what you added to the user's plan and why, which idea of the user is
   not on the path, and where the lines of work meet. Say which lines of work could run at the
   same time once the steps are worked out, because ready rows that change different folders
   run side by side (5.1).
3. **Ask for the user's opinion** on what would change the path, in the same message as the
   map: one question, the most important one first. When no such question is left, ask with
   the question prompt: this is my path, change something, or I have more to add. The user may
   also comment on the map; read the comments before each revision.
4. **Revise and show it again** until the user confirms it. Say what changed on the path each
   time, and what the change affects further on. Record each decision of the user in the
   **Decision log** of `docs/plan/README.md` when it is made. While the outline changes, the
   script check of `/unslop` is enough. Its optional fresh-eyes pass suits the plan of step 7,
   which the user reads before approving it.
5. **Record the confirmed path.** Set `Status: draft`, add a row to the **Decision log** that the
   user confirmed the path, and bring **Lines of work** and **Goal and parts** in the same file
   up to date with it. **The user's own plan** stays as it was written. A new condition that
   could show the goal wrong is added to **Goal and parts**; when it changes the sentence of
   the goal, the user decides on the new sentence first (`CLAUDE.md`).

A step that the user put on the path stays there. When the goal can be reached without it, it
is marked `optional`, and it goes to the task queue only when the user agrees. A step that
runs only if an earlier result allows it says so in its sentence and in its plain line. A
step still marked "To revisit" keeps the mark in its plain line and comes after the step whose
result settles it. Its registration waits for that result (step 5), and `/reevaluate` brings
the path back to the user when the result is in.

Before the path is confirmed, write no command, test, inventory or registration of a step,
and register no run. The first step of the template keeps the registration that it came with.
In a revision of an approved plan, show the whole path and say which steps changed.

## 3. Ask what is still open

Use `/plan-feature` for the topics and for the three-column inventory (exists and
reusable, exists and needs a change, must be written). Ask as step 2 states, and not in one
message as that skill says. Short choices that belong together may share one question prompt,
up to four, each with the option that you propose first. Inside this session the inventory is written into `PLAN.md`, and the user confirms
it by approving the plan in step 7; `/plan-feature` does not stop for a separate confirmation
here.

## 4. Survey prior work, before the steps are worked out (5.9)

When the plan would implement a method, compare methods, or report a number against a
baseline, run `/survey-prior-work`. It dispatches `literature-scout` subagents in parallel
and writes `docs/plan/prior-work.md`. Do this also when the user supplied background papers;
the search checks what the background did not capture.

The outcome for each method goes into `PLAN.md` under **Prior work that this plan depends
on**. The outcome is to reuse an implementation, to reproduce a published result, or new
work with the queries that found nothing. The user reads it with the plan in step 7. Do not
wait for the user here, with one exception: when a finding changes the path, show the user
the changed step with the finding, and ask before going on. A choice that the survey opens
and that only the user can make, such as a license, is an open decision.

When the search cannot run, write its questions under **Not searched** and go on with the
plan. In step 7, say first that the search has not run, name the steps that rest on it, and
recommend to search before the plan is approved.

## 5. Work out the tasks and the steps in `docs/plan/PLAN.md`

Keep the path that the user confirmed. A step that has to be split keeps its place, and any
other change of the path goes back to step 2.

- **Cut the path into tasks first** (5.8). The user approves tasks and not rows, so the
  tasks are what the user reads most closely. Under `## Tasks`, write one row per task:
  what the task is in one sentence, an **Endpoint** that the user can check without reading
  code, the **Folders** that the task may change, its **Budget**, the committed
  **Checks** that it may change, and the **Frozen** files that it may change. Name these two
  with care: inside the task an agent changes only the checks and the frozen files that the
  task names, and every other one needs the user. Prefer several small tasks with clear endpoints to one
  large task with many rows. A good endpoint names what exists at the end, such as a table,
  a figure or a passing command, and a result that would show the task has failed. Give each
  row of **Steps** its task in the column `Task`. The rows are the plan of today for
  reaching the endpoint; an agent may add, reword and drop rows inside an approved task, so
  do not spend the user's time on the wording of a row.

- **Start with At a glance.** The user reads the plan through its mind map first, often
  instead of the file, and every word on a node comes from `## At a glance`. Write a TL;DR
  of two or three sentences, then one line per row. The line states what the step does, why
  it is needed, how it helps the end goal, and whether it is `needed` or `optional`. It uses
  plain words, with no file name, command or code. A node shows about 100 characters of what
  the step does, and the panel shows the rest. Mark a row optional only when the goal can be reached without
  it. Move such a row to the task queue unless the user put it on the path, because the user
  needs one clear path from start to finish. Running the script check of `/unslop` on the
  section before the map is built is recommended; the map prints its findings as notes and
  is drawn anyway. The section is not part of any registration, so it can be reworded
  without breaking a lock.
- **Then the Overview.** The map must not leave anything out. Each row's panel shows the
  plain line first and folds the done-condition, budget and expected outcome of its
  registration below it, and the approval covers the whole file. When you present the map,
  say that the investigation, assumptions and discretion of each registration are in the
  file and are locked by the same approval. Under `## Overview`, write one row per part of
  the goal that
  the user confirmed: the part's name as the user knows it, what it settles in one sentence,
  and the rows that serve it, such as `3, 5-7`. Every row of **Steps** is in exactly one
  part. The first two steps serve every part, so they form a part of their own, such as
  "Shared first steps". Any other row that serves no part is not needed by the goal and goes
  to the task queue.
- Fill **End goal and its test** and **Inventory**.
- Step 1 is tests and CI (5.2), including the proof that CI fails on a broken commit.
- Step 2 is one unit that runs from input to ledger row, with every other part stubbed.
- Each later step is one sentence, with a done-condition that is a command and its expected
  result, its importance (3.2), and the tests that it needs (3.5).
- For each step that needs a scheduler, an accelerator or a data file, state which resource
  from `.local/environment.json` it uses, the expected cost, and whether the user or the
  agent submits the job.
- Register each run that a step will need and that is known now:
  `python3 tools/runs.py plan "<what it is for>" --step <row> --where "<place>" --cost
  "<estimate>"` (6.12). The research map then shows the planned computing under each step
  when the user reads the plan. When a revision of the plan removes or renumbers a step, drop
  its planned runs and register the ones that remain under the new number.
- Everything that only the user can decide goes under **Open decisions**, with what it
  blocks. A decision that a registration rests on is asked before the approval, because the
  approval locks that text.
- A value that judges a result, such as a threshold or the set of test cases, is fixed before
  the run that it judges. Only the user writes to `docs/plan/frozen/`, so propose the values
  and say before which step the user puts the file there.
- **Restart a finished or dead-end step with a new row.** When the scope changes and a
  step that closed, or that was dropped, has to run again, add a row whose Step cell opens
  with `Restarts row <n>:` and give it its own plain line, part and registration. The old
  row, its status and its record stay as they were, so its result is never rewritten. The
  plan map links the two rows. A row that is still open or in progress is changed instead,
  and the map refuses a restart of one. Point the rows that waited for the old step at the
  new one.
- Write only the steps that the end goal needs. A step that would be useful but that no part
  of the goal needs goes into the task queue (`change-scope.md` 3.7), not into the plan.
- For an adopted folder, row 0 is the cleanup that `docs/plan/adoption.md` records as
  agreed, before step 1 and before any research row: archive the superseded documents
  (`tools/archive.py`), make CI pass against a committed baseline (`tools/baseline.py`,
  `.largefiles-allow`, the known failing tests), and install pre-commit. It does only that
  and changes no behavior of the project's code. Its done-condition is the command that
  `adoption.md` records, and it is a setup row (`/adopt` step 4, topic 3). The fixes that the user accepted come right
  after step 1, before any new work.
- For an adopted folder, each open item of the earlier roadmap that `adoption.md` sends to a
  part is cited by the row that does it, and each item sent to the queue is in
  `docs/plan/queue.md`. An open item with no destination goes under **Open decisions**; the
  plan is not presented as complete while one is left without a home.
- Cite the id of each prior attempt that the plan depends on or avoids.
- For each row that implements or compares a method, cite the entries of
  `docs/plan/prior-work.md` under **Prior work that this plan depends on**. A row whose
  entries are `not-verified`, or that has none, states that.
- **Give every row its kind** in the Kind column: setup, exploratory or reportable
  (`change-scope.md` 3.2). Setup is for work that later rows run on and that reports no
  number. A row whose done-condition states a number that the goal reports is reportable,
  and code that computes such a number is never setup. Name the kinds when you present the
  plan, because the kind decides where the agent stops and who closes the row.
- **Give every row its importance** in the Importance column: `marginal`, `important`, or
  `important, load-bearing` (`change-scope.md` 3.2). Write `marginal` only where an error would
  be seen soon, cost little and reach no result. A reportable row is never marginal, and
  neither is one that changes a check, a frozen value or the ledger schema. When you present the plan, name the
  marginal rows, because nobody reviews them once the user approved it.
- **Give every row its Touches cell**: the folders or files that it changes, or `none`
  (`change-scope.md` 3.3). Its own step record and its own cells of the plan are not listed.
  List a folder that is in doubt, because an overlap only makes two rows take turns. Two
  ready rows whose cells do not overlap may then run at the same time (5.1).
- **Break a row down into tickets where its work is too large for one agent**, in the table under
  `## Tickets`: one line each, with one done-condition, an importance, the folders inside the
  Touches cell of the row, and the tickets of that row that it waits for (`sequencing.md` 5.12).
  For an important ticket, write its chain in the last two cells: what uses its product, which is a
  ticket, a row or a part of the Overview by its name, and what would be lost without it. Then run
  `python3 tools/tickets.py chain <id>` and read the chain down to the user's goal. A ticket for
  which you find no honest user is a question to raise, and not a sentence to fill in.
  Give parts that can run at once separate folders. Most rows need no tickets, and work with a
  question of its own is a row. The registration stays with the row. Name the marginal tickets
  when you present the plan. The approval of the plan covers them as they are then; a ticket that is
  added or changed later counts as important until the user approves that breakdown (3.2).
- **State the cap beside the budget.** The line `Rows in work at once:` under **Budget** in
  `docs/plan/README.md` says how many rows may be in work together, three by default. When
  you present the plan, say which rows could run together and what that costs from the
  budget, so the user approves both at once.
- **Write the registration of an exploratory or reportable row into the plan, under
  `## Registrations`, as a
  `### Row <n>` section with five `#### ` parts: Investigation, Assumptions, Expected
  outcome, What each outcome will mean, Discretion (5.8, 5.10).** The user's approval of the
  plan locks them, and the step then starts without a second approval.
- **Name the committed checks that a row will edit**, in the row `Checks that change` of its
  Discretion part, with each path in backticks (`working-method.md` 4.10). Every other
  committed test stays locked during the step, and the approval refuses a plan whose row names
  one under `Tests` without opening it. A new test goes in a new file. The row that adds the
  first real endpoint names `tests/fixtures/verify_unit.json`, because `/verify` then runs a
  unit of that endpoint in place of the example.
- **Write one only for a row whose expectation can be stated now.** The expectation of step 4
  often depends on the result of step 3, and a registration written before that result states
  an expectation under assumptions that nothing has tested yet. Leave such a row without a
  registration section and say so in one line under its row; `/register-step` writes its
  record when its work is about to start, and a person approves that one.
- Do not write the step records themselves here. The record is created from the row when the
  work starts.

## 6. Check the plan against the goal, then have it reviewed

State which steps, once closed, make the end goal true or false. When no set of steps does,
report that before asking for approval.

Then dispatch the `plan-critic` agent with the path of the draft, `docs/plan/README.md`, and
for an adopted folder `docs/plan/adoption.md`. Do not give it your reasoning or your view of
the plan (4.4). Revise the plan for each CRITICAL and MAJOR comment, or write why it stands.
Dispatch the critic a second time only when its first review returned a CRITICAL comment
that changed a row; there is no third. The comments and their answers go to the user with
the plan in step 7.

## 7. Obtain approval

Build the plan at a glance and present it first:

```bash
python3 tools/plan_map.py build   # docs/notebook/plan.html: the goal, its parts and every row
python3 tools/notebook.py build   # the research map, which links to it
```

The tool `plan_map.py` refuses a plan that it cannot draw in full, and it names each reason.
A reason can be a row in no part or in two, or a table line that is not a well-formed row.
It can also be a duplicate row number, a status that is not one of the four, or a blocker
that is not a row.
Fix the plan and build again; never
present a plan whose map does not build. Publish both pages as `/notebook` step 2 describes,
and give the user the link to the plan page. The user can comment on any node there, and the
comments are read and answered before the plan is revised.

Then present what changed since the user confirmed the path, the open decisions, and the
critic's comments with their answers. Then list the open items of the task queue
and ask the user to promote or drop each one; an item the user does not decide stays
queued.

**Ask for the resources together with the plan.** State what the runs will use, from
`python3 tools/runs.py list`, beside the **Budget** in `docs/plan/README.md`: where they run,
the estimated total, and which runs have no estimate. When the estimate is above the budget,
say so first and propose what to leave out. Ask for the approval alone, after the decisions
that it rests on are answered.

**The user approves with one answer in the question prompt** (5.8). State in one message
each task with its endpoint, its folders and its budget, the estimated total of the runs,
and the ids of the marginal rows and tickets, which nobody will review. Say what the
approval of a task means. Inside it the agent adds, starts and drops rows, and it records
each decision. It comes back when the text of the task changes, when the budget is used up
and when the endpoint cannot be reached. Then:

```bash
python3 tools/approve.py       # what waits, and how it differs from the last approval
python3 tools/approve.py ask   # the question to ask, word for word
```

Show the user the first listing. Ask the question of the second command with the question
prompt, as its only question, with the options `Approve` and `Not yet`. The hook
`record_approval.py` refuses a question in other words, and it records the answer `Approve`
and sets the two lines at the top of `docs/plan/PLAN.md`. Commit
`docs/plan/approvals.jsonl` with the plan. When the user asks for a change instead, revise
the plan and present it again.

Any other yes, such as a typed "looks good", an answer to another question or a comment on
the map, approves nothing. Say so in one sentence and ask the question. Never run the
user's terminal commands (`approve.py sign`, `step_record.py approve`), write the approvals
file, or start the hook yourself.

## Done when

The agent's part is done when `docs/plan/PLAN.md` and `docs/plan/prior-work.md` are written
with `Status: draft` and every row that can state its registration now has one under
`## Registrations`. The other conditions are that `python3 tools/step_record.py check` and
`python3 tools/plan_map.py check` pass, the critic's comments are answered, every open item
of an earlier roadmap has a destination, and the plan is presented.
The user then approves the plan. After the approval, offer to commit both files on a branch
named `plan/<date>`. Implementation is a separate session (`/work`).

Offer one more thing in the same message: a run, in which a session works through the approved
rows for hours without a message for each step. It suits a plan with several rows that are ready
or that follow from each other. With the user's yes, and once the plan is committed, print its
line and tell the user to paste it into a new session (`docs/long-runs.md`):

```bash
python3 tools/tickets.py goal "<what the run is to reach, in one sentence>"
```
