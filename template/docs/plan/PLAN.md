# Global plan

Status: draft
Approved by: —

<!-- The user approves the plan in the question prompt of `/plan-project`, and a hook sets the two
     lines above. An agent does not set them. The status is `outline` while the
     user and the agent agree on the path, then `draft`, then `approved`.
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

## Steps

One row per step. A step is one sentence with a done-condition that is a command and its
expected result (`.claude/rules/change-scope.md` 3.3). An agent edits only the row of its
own step.

| # | Step | Done when | Tier | Tests | Resource | Status | Branch / PR | Blocked by |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | CI runs the CI-safe subset and fails on a broken commit | `docs/plan/ci.md` records the red run and the green run | load-bearing | the workflow itself | none | open | — | — |
| 2 | One unit runs from input to ledger row, all other parts stubbed | `not-verified` | standard | `not-verified` | `not-verified` | open | — | 1 |

Row 1 states its registration under **Registrations** below, so its step starts with
`python3 tools/step_record.py new 1 <short-name> --from-plan` once the user has approved
this plan. Row 2 states none, because its expectation depends on what the project's first
unit is, which this plan does not yet know; `/register-step` writes its record when its work
is about to start, and a person approves that one (`.claude/rules/sequencing.md` 5.8).

Status is one of: open, in progress, closed, dropped. When the scope changes and a closed or
dropped step must run again, a planning session adds a new row whose Step cell opens with
`Restarts row <n>:`; the old row and its record stay as they were. The `Resource` column carries the
budget of the step: the unit and the amount that it may spend (`change-scope.md` 3.3). It
reads `none` where the step spends nothing that can be measured, and the Discretion part of
the step record then states that the done-condition bounds the step (`sequencing.md` 5.10).
No figure is invented for a step whose cost nobody has measured.

Each step in the standard and load-bearing tiers has a step record in `docs/plan/steps/`,
written when its work is about to start (`.claude/rules/sequencing.md` 5.8). The record
states the expectation before the work and the analysis after it.

## Proposed steps

Changes that the result of a step forces on the remaining steps, and steps that the user
asked for. `/reevaluate` writes here. Work that an agent found or thought of, and that no
remaining step needs, goes into `queue.md` instead (`.claude/rules/change-scope.md` 3.7).

| Proposed | By | Reason, with the step record when a result led to it |
| --- | --- | --- |

## Open decisions

Decisions that only the user can take. Each is asked once.

| Decision | Blocks step | Needed by | Answer |
| --- | --- | --- | --- |

## Prior work that this plan depends on

Ids from `docs/plan/prior-work.md`, for each row that implements or compares a method
(`.claude/rules/sequencing.md` 5.9).

| Plan row | Entries | Decision (reuse, reproduce, new) | What the row takes from them |
| --- | --- | --- | --- |

## Prior attempts that this plan depends on

Ids from `memory/attempts.jsonl`, with one line each.

| Id | Why it matters here |
| --- | --- |

## Registrations

One `### Row <n>` section for each row whose expectation can be stated now
(`.claude/rules/sequencing.md` 5.8). The user's approval of this plan locks every part of
them, and `step_record.py new <row> <name> --from-plan` writes the step record from the row.
A row whose expectation depends on the result of an earlier step has no section here.

### Row 1 — CI runs the CI-safe subset and fails on a broken commit

#### Investigation

Add the workflow that runs the CI-safe selection, `pytest -m "not compute and not
local_data"`, with the lint, format, type and import checks. Commit a deliberate break,
record that run, fix it, and record the passing run. `docs/plan/ci.md` holds both, each with
its command and its exit code, and with the run's URL where the repository has a remote.
Without a remote, `python3 tools/local_ci.py` runs the same steps on this machine.

This step does not show that the suite covers the project's own code, because the project
has none yet. It shows that a failure reaches the author.

#### Assumptions

A1. The repository has a remote whose CI runs the workflow, or `python3 tools/local_ci.py`
runs its steps on this machine. Source: `git remote`, and the output of the tool. False when
neither runs, and the step then records CI as `not-verified`, with the reason.

A2. The CI-safe selection is not empty, so a red run is possible at all. Source: `tests/`.
False when `pytest -m "not compute and not local_data"` collects no test.

#### Expected outcome

The broken commit's run ends with a non-zero exit code and the fixed commit's run ends with
zero, and `docs/plan/ci.md` records both. The prediction is that the workflow as written
selects at least one test that the break affects.

#### What each outcome will mean

| Outcome | What it means | Consequence for the plan |
| --- | --- | --- |
| As expected | A failure reaches the author before a merge | Row 2 starts |
| Contrary to the expectation | The red run passed, so the check cannot fail and is decoration (4.6) | Row 1 stays open until the selection includes a test that the break affects |
| Undecided | No run could be made, on a remote or with `tools/local_ci.py` | The step closes with CI `not-verified` and the reason, and the gap is stated in the handoff |

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | the done-condition bounds this step | The bound is reached |
| Which test the deliberate break targets | Any test in the CI-safe selection | No test in the selection can be broken |
| How the workflow is laid out | Any file under `.github/workflows/` | A paid runner or a secret would be needed |
