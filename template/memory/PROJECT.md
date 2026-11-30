# Project summary

What this project has established so far, written for a reader who has none of the
conversations. This file is a deliverable of the project: it is the first thing that a new
collaborator, a reviewer or a later session reads. `/reevaluate` updates it when a step
record is closed (`.claude/rules/memory-and-data.md` 6.8).

**Only what is true on every machine belongs here.** A fact about one cluster, one
partition, one GPU type or one account belongs in the untracked file `.local/notes.md`.

Each line cites where it comes from: a step record (`steps/03`), an attempt (`a-…`), a prior
work entry (`P4`) or a commit. A line without a source is `not-verified`.

## Findings

What the project has shown, with the verdict of the step that showed it.

| Date | Finding | Verdict | Source |
| --- | --- | --- | --- |

## Methods

Each method that was implemented or compared, and its present state.

| Method | State (works, partial, failed, not started) | Where | What it was compared with | Source |
| --- | --- | --- | --- | --- |

## What did not work

Approaches that were tried and dropped, each in one line, so that they are not tried again
without a reason. The details are in `memory/attempts.jsonl`.

| Approach | Why it was dropped | Retry if | Attempt id |
| --- | --- | --- | --- |

## Decisions and conventions

Choices that hold for the rest of the project: units, orientation conventions, definitions
of a metric, the data split.

| Decision | Reason | Source |
| --- | --- | --- |

## Open questions

What is not known yet and matters for the end goal.

| Question | Blocks | Raised by |
| --- | --- | --- |
