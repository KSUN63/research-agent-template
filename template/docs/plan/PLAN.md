# Global plan

Status: draft
Approved by: —

<!-- The user changes the two lines above to `Status: approved` and their name and date.
     Until then the phase gate denies edits under src/. `/plan-project` writes this file. -->

## Steps

One row per step. A step is one sentence with a done-condition that is a command and its
expected result (`.claude/rules/change-scope.md` 3.3). An agent edits only the row of its
own step.

| # | Step | Done when | Tier | Tests | Resource | Status | Branch / PR | Blocked by |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | CI runs the CI-safe subset and fails on a broken commit | `docs/plan/ci.md` records the red run and the green run | load-bearing | the workflow itself | none | open | — | — |
| 2 | One unit runs from input to ledger row, all other parts stubbed | `not-verified` | standard | `not-verified` | `not-verified` | open | — | 1 |

Status is one of: open, in progress, closed, dropped.

## Proposed steps

Work that was requested or discovered and is not yet approved as a step.

| Proposed | By | Reason |
| --- | --- | --- |

## Open decisions

Decisions that only the user can take. Each is asked once.

| Decision | Blocks step | Needed by | Answer |
| --- | --- | --- | --- |

## Prior attempts that this plan depends on

Ids from `memory/attempts.jsonl`, with one line each.

| Id | Why it matters here |
| --- | --- |
