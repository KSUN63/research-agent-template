# Global plan

Status: draft
Approved by: —

<!-- The user changes the two lines above to `Status: approved` and their name and date.
     Until then the phase gate denies edits under src/. `/plan-project` writes this file. -->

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

Status is one of: open, in progress, closed, dropped. The `Resource` column carries the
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
