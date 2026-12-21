---
name: work
description: Implementation session. Take the next open step of the approved plan, set its tier, and run it through the pipeline to closure. Use whenever asked to add, build, implement, extend or fix anything beyond a trivial change. This is the default entry point for implementation work.
argument-hint: "[plan row or what to build]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, Task, Skill
---

# Work item

`docs/rules/sequencing.md` 5.0, 5.1, 5.4 and 5.8, and `docs/rules/change-scope.md` are the
authority.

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

## 2. Read before building

- The global plan `docs/plan/PLAN.md`. Edit only the row of this step.
- The local plan of the chunk, `docs/plan/local/<plan row>-<short-name>.md`; create it when
  it is absent: goal, done-when, ordered steps, what is out of scope, how to resume. A chunk
  is one step unless the global plan groups several.
- `/recall-attempts` for this step. Cite the ids in the local plan.
- `memory/PROJECT.md` for what the project has established, the entries of
  `docs/plan/prior-work.md` that the plan row cites, and `.local/notes.md` for what is known
  about this machine.

## 3. State the step and its tier

One sentence, a done-condition that is a command with its expected result, and the tier
(3.2). When the step does not fit the limits of one pull request (3.4), split it and update
the plan before any code.

For a step that needs a scheduler, an accelerator or a data file: run
`python3 tools/environment.py check --compute`, derive the submission script from the
reference script in `.local/submit/`, and submit only when `scheduler.agent_may_submit` is
true. Otherwise prepare the script and give the user the command.

## 4. Lock the registration (5.8)

When the plan row is a **setup** row (its Kind cell), run
`python3 tools/step_record.py new <row> <short-name> --from-plan`, do the work, put the
output of the done-condition command into the Result in a code block, and run
`python3 tools/step_record.py done <row>`. A setup row runs only lint and its done-condition:
no contract, no battery, no review and no `/reevaluate`. Tell the user in one line that it is
finished, and go on to the next row (5.8). A setup row that would change the code that
computes a reported number is mis-kinded; stop and put that under **Open decisions**.

When the plan row states its registration, which is a `### Row <n>` section with the five
`#### ` parts, run

```bash
python3 tools/step_record.py new <row> <short-name> --from-plan
```

The approval of the plan locks the record, the turn does not end, and the work starts. The
tool refuses when the plan is not approved, when the row states fewer than five parts, or
when another record still holds up the step. **That refusal is a stop for the user** (5.10,
the second edge), and never a thing to work around by editing the plan or the record.

When the row has no registration, because the step was added after the plan was approved,
run `/register-step` instead. It writes the record and the turn ends, and a person approves
it. Run `/plan-feature` first in that case, because the registration states what will be
built and the inventory decides that. The step gate denies an edit in the code folders until the
record is locked, and no run and no job submission starts before it either.

Set the Status cell of the plan row to `in progress` once the record is locked;
`/ship-slice` sets it to `closed`.

Run a skill through the Skill tool where the session has it. Otherwise read its `SKILL.md`
and follow it, and say so in the handoff.

## 5. Run the step to closure

| Tier | Stages |
| --- | --- |
| Trivial | Edit, lint, commit on a branch. |
| Standard | `/contract-first` → implement with tests (3.5) → `/stress-fixtures` → `/review-component` → `/gap-analysis` → `/record-attempt` → `/reevaluate` → `/ship-slice`; the user accepts the record (5.8) |
| Load-bearing | The Standard stages, a second review from a different angle, a run against real inputs, and approval of the pull request by a person. |

**Do not start the next step while the current one holds it up.** A step holds up the next
one until it is committed with its analysis, and also after that while its verdict is
`contradicted` or `undecided` and the user has not accepted it (5.8). A `confirmed` record
waits for the user's acceptance at the end of the run. Work in parallel only inside
a step, and only where the parts have disjoint files and independent verification (5.6).

**Register every run before it starts** (6.12). A run is work that spends computing time,
money or a shared machine. Run `python3 tools/runs.py plan` when the plan did not list it yet,
then `start`, build the map, and commit. Run `finish` when it ends, also when it failed, and
build the map again. Tell the user in one line when a run starts, with its estimated cost, and
when it ends, with its result.

When an approach is abandoned for another inside the step, run `/record-attempt` before the
next approach starts, and add the approach to the Result section of the step record.

`/reevaluate` writes the result, the analysis and the proposals for the remaining plan, and
then `/ship-slice` commits the step. A `confirmed` record then waits for the user's
acceptance without holding up the next step; for `contradicted` or `undecided` the turn ends
and the next step waits until the user has accepted the record (5.8).

## 6. Keep the step at its planned size (3.7)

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

## 7. Hand the user the report of the run (5.11)

When the plan has no further open row, or when the step stopped at one of the three edges of
5.10, write the report before the turn ends:

```bash
python3 tools/report.py write
```

It is generated from the records, so there is nothing to draft. Read its Summary before you
report to the user, and give the user the path and what the report asks of them. A refusal
from `report.py check` names a record that would make the report untrue: fix the record,
never the report.

## 8. Leave a handoff (5.5)

At the end of each chunk, write a handoff for a reader who has none of this conversation. It
states what exists, and what is verified and what is `not-verified`, with numbers and their
source. It also states the exact commands including the interpreter, the traps with the ids
of their attempt entries, and the first action of the next step.

## Where the step stops (5.10)

The Discretion part of the approved step record states what this step decides alone. Decide
those things, write each one into the choices table of the Investigation part with its
reason and the alternative that was rejected, and continue. Do not ask.

**Close the step when the done-condition is met, and ask nobody.** The done-condition is a
ceiling (`change-scope.md` 3.1). Every improvement that is visible from there goes into the
task queue (3.7), and the agent reports it only as the count that `task_queue.py summary`
prints.

**Stop and ask at these three edges, and at no other:**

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
