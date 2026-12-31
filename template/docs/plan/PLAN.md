# Global plan

Status: draft
Approved by: —

<!-- The user approves the plan with one answer to the question that `python3 tools/approve.py ask`
     prints, and the tool sets the two lines above. An agent does not set them, and they count
     only with the entry in `approvals.jsonl`. The status is `outline` while the
     user and the agent agree on the path, then `draft`, then `approved`. The approval covers each
     row as it reads then, and the marginal work that the plan holds, which nobody reviews.
     Until then the phase gate denies edits under src/. `/onboard` draws its outline with the user, and `/plan-project` works out the steps. -->

## At a glance

The plan in plain words, for a reader who will not read the rest of this file.
`python3 tools/plan_map.py build` draws every node of the mind map from this section, and it
refuses a row that has no line here. Each line says what the step does, why it is needed and
how it helps the end goal, with no file names, commands or code: those stay in **Steps**. A
step that the goal does not need is marked `optional`, and its node title starts with
"Optional:". Running `python3 tools/unslop.py check` on this section before it is shown is
recommended; clear lines matter more than a clean check.

TL;DR: First we make the automatic checks catch a broken change. Then we build the smallest
working version of the method, from one input to one recorded result.

| Row | In plain words | Why it is needed | How it helps | Needed or optional |
| --- | --- | --- | --- | --- |
| 1 | Make the automatic checks catch a broken change | Without them, a mistake can enter the main version and go unnoticed | Every later result is checked the same way, so a number can be trusted | needed |
| 2 | Build the smallest working version, from one input to one recorded result | It shows that the whole path works before any part is made larger | Each later step adds to a version that already runs | needed |

## Overview

The parts of the end goal in `CLAUDE.md`, as the user confirmed them in `/onboard`, each
with what it settles and the rows of **Steps** that serve it. Every row is in exactly one
part. `python3 tools/plan_map.py build` draws this table as the mind map
`docs/notebook/plan.html`, and it refuses to draw a plan in which a row is in no part, in two
parts, or cannot be read.

| Part | What it settles | Rows |
| --- | --- | --- |
| Working skeleton | A broken commit fails CI, and one unit runs from input to ledger row | 1, 2 |

## End goal and its test

Which steps, once closed, make the end goal in `CLAUDE.md` true or false, and by which
observation. `/plan-project` writes this.

`not-verified`

## Inventory

What exists and is reusable, what exists and needs a change, and what must be written.

| Component | Status | Where / what changes |
| --- | --- | --- |

## Tasks

One row per task. A task is a piece of the work with an endpoint that a person can check.
**The user approves tasks, and not the rows inside them** (`docs/rules/sequencing.md` 5.8).
Inside an approved task an agent adds, starts, rewords and drops rows without asking, and it
records what it decided: `python3 tools/tasks.py drop <row> --reason "<why>"` for a dropped
row, and `python3 tools/tasks.py note <path> --reason "<why>"` for a frozen file that the
task names or a file outside the folders. The agent comes back to the user when a cell of
this table changes, before it changes a frozen value or a committed check that the task does
not name, when the budget is used up
(`python3 tools/tasks.py stop <task> --because budget --reason "<what was found>"`), and when
the endpoint cannot be reached (`--because endpoint`). At the endpoint the agent runs
`python3 tools/tasks.py end <task>`, and the user accepts the task once, against
`python3 tools/tasks.py report <task>`.

| # | Task | Endpoint | Folders | Budget | Checks | Frozen |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | The checks catch a broken change, and one unit runs from its input to a ledger row | `docs/plan/ci.md` records a red run on a deliberately broken commit and the green run after it, and `not-verified` | `not-verified` | `not-verified` | `.github/workflows/` | — |

The **Endpoint** is what exists when the task is done, stated so that the user can check it.
**Folders** lists what the task may change; a file outside it needs a recorded reason.
**Budget** is the compute and the time that the task may spend. **Checks** lists the committed
checks that the task may change. **Frozen** lists the files under `docs/plan/frozen/` that the
task may change with a recorded reason. A check or a frozen file that the task does not name
changes only once the user has allowed it. A cell that reads `not-verified` is filled in by
the planning session, before the user approves the task.

## Steps

One row per step. A step is one sentence with a done-condition that is a command and its
expected result (`docs/rules/change-scope.md` 3.3). An agent edits only the row of its
own step.

| # | Step | Done when | Kind | Importance | Tests | Resource | Status | Branch / PR | Touches | Blocked by | Task |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | CI runs the CI-safe subset and fails on a broken commit | `python3 tools/local_ci.py` passes, and `docs/plan/ci.md` records a red run on a deliberately broken commit and the green run after it. Checks that change: `.github/workflows/` | setup | — | the workflow itself | none | open | — | `.github`, `docs/plan/ci.md` | — | 1 |
| 2 | One unit runs from input to ledger row, all other parts stubbed | `not-verified` | exploratory | important | `not-verified` | `not-verified` | open | — | `not-verified` | 1 | 1 |

The **Task** cell names the task of the row. A row without one is approved and accepted on
its own, as a plan without the Tasks table works.

The **Kind** of a row sets its process (`docs/rules/change-scope.md` 3.2). A **setup** row builds what later rows run on, such as
the environment, CI or a data import, and reports no number. An **exploratory** row tries a
method or a setting to learn what later rows should do. A **reportable** row produces a
number that the end goal reports, or a check that guards one.

The **Importance** of a row says how much an error in it would matter. A **marginal** row gets the quick checks and no review. An **important** row
gets a review, and `important, load-bearing` a second one and a person's approval. The mark
`marginal` counts inside a task that the user approved, and the acceptance of the task lists
the work that skipped its review. For a row outside the tasks it counts once the user approved
it, with the plan or later from the list of `python3 tools/approve.py`. A cell that
reads `—` means important. A reportable row is never marginal. The kind of a setup row fixes its
stages, whatever its importance.

The **Touches** cell lists the folders or files that a row changes, or `none`. A row is ready when every row in its **Blocked by** cell is
settled. Ready rows whose Touches cells do not overlap may run at the same time, each in its
own worktree, up to the cap in `docs/plan/README.md` (`docs/rules/sequencing.md` 5.1). A
cell that reads `not-verified` overlaps every folder, so its row runs alone.
`python3 tools/step_record.py ready` lists the rows that may start now.

Row 1 is a setup row, so it states no registration. Once the user has approved task 1,
`python3 tools/step_record.py new 1 ci --from-plan` creates its short record, and the agent
closes it with `step_record.py done 1` when the done-condition passes. Row 2 states no
registration either, because its expectation depends on what the project's first unit is,
which this plan does not yet know. `/register-step` writes its record when its work is about
to start. `python3 tools/step_record.py register 2` then locks it before the work, because
the row belongs to an approved task (`docs/rules/sequencing.md` 5.8).

Status is one of: open, in progress, closed, dropped. When the scope changes and a closed or
dropped step must run again, a planning session adds a new row whose Step cell opens with
`Restarts row <n>:`; the old row and its record stay as they were. The `Resource` column carries the
budget of the step: the unit and the amount that it may spend (`change-scope.md` 3.3). It
reads `none` where the step spends nothing that can be measured, and the Discretion part of
the step record then states that the done-condition bounds the step (`sequencing.md` 5.10).
No figure is invented for a step whose cost nobody has measured.

Each step has a step record in `docs/plan/steps/`, whatever its importance, written when its
work is about to start (`docs/rules/sequencing.md` 5.8). The record states the expectation
before the work and the analysis after it.

## Tickets

A row that is too large for one agent is broken down here into tickets, each worked by one
agent (`docs/rules/sequencing.md` 5.12). A row without a ticket in this table is one ticket. A
ticket has the number of its row and its own, such as the first ticket of row 2, `2.1`. The
Ticket cell says what it produces. Its done-condition is a command and its expected result. Its
folders lie inside the Touches cell of its row, and it waits only for tickets of the same row. An
Importance cell that reads `—` means important. The table keeps exactly these columns, and
`tools/tickets.py` starts no row whose tickets it cannot read. The registration stays with the row,
and a ticket starts without an approval of its own. A `marginal` ticket gets no review only while
the user's approval of the breakdown fits: a ticket of the row that is added or changed later ends
that approval, and the marginal tickets then count as important (`change-scope.md` 3.2).

An important ticket also says how it helps. **Used by** names what uses its product: a ticket, a
row, or a part of the end goal as `## Overview` names it, separated by commas. **Lost without it**
says in one short sentence what the project would lack. Followed upward, the users lead to the end
goal in `CLAUDE.md`, and `python3 tools/tickets.py chain 2.1` prints the whole chain. A marginal
ticket may leave both cells at `—`. A row states the same in **At a glance** and **Overview**.

| # | Ticket | Done when | Importance | Touches | Waits for | Used by | Lost without it |
| --- | --- | --- | --- | --- | --- | --- | --- |

## Proposed steps

Changes that the result of a step forces on the remaining steps, and steps that the user
asked for. `/reevaluate` writes here. Work that an agent found or thought of, and that no
remaining step needs, goes into `queue.md` instead (`docs/rules/change-scope.md` 3.7).

| Proposed | By | Reason, with the step record when a result led to it |
| --- | --- | --- |

## Open decisions

Decisions that only the user can take. Each is asked once.

| Decision | Blocks step | Needed by | Answer |
| --- | --- | --- | --- |

## Prior work that this plan depends on

Ids from `docs/plan/prior-work.md`, for each row that implements or compares a method
(`docs/rules/sequencing.md` 5.9).

| Plan row | Entries | Decision (reuse, reproduce, new) | What the row takes from them |
| --- | --- | --- | --- |

## Prior attempts that this plan depends on

Ids from `memory/attempts.jsonl`, with one line each.

| Id | Why it matters here |
| --- | --- |

## Registrations

One `### Row <n>` section for each exploratory or reportable row whose expectation can be
stated now (`docs/rules/sequencing.md` 5.8). The user's approval of this plan locks every part of
them, and `step_record.py new <row> <name> --from-plan` writes the step record from the row.
A row whose expectation depends on the result of an earlier step has no section here.
