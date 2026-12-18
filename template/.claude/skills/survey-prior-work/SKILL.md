---
name: survey-prior-work
description: During planning, dispatch subagents to search the published literature and public code before a method is implemented or compared, and write what they find to docs/plan/prior-work.md in a fixed format. Use in /plan-project whenever the plan implements a method, compares methods, or reports a number against a baseline, and whenever the user asks whether something has been done before.
argument-hint: "[method or comparison]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, Task, Agent, WebSearch, WebFetch
---

# Survey prior work

`.claude/rules/sequencing.md` 5.9 is the authority.

This skill runs in the planning session, before `docs/plan/PLAN.md` is written. `/onboard` may
already have written a first set of entries; do not repeat its searches. A method that
is implemented again because nobody searched costs a step. A comparison against a baseline
whose published number nobody looked up produces a result that cannot be placed.

The implementation sessions receive only files from the planning session. What is found here
therefore goes into `docs/plan/prior-work.md`, and the plan rows and the step records cite
its entries by id. A finding that stays in this conversation is lost.

## 1. State the questions

Read the end goal in `CLAUDE.md`, the background that the user supplied, and
`docs/plan/prior-work.md`. List each method that the plan would implement and each
comparison that it would make. For each, write one question that a search can answer:

- Has this method been published, and is there an implementation that can be used?
- What result does the field report for this baseline, on which system, under which
  conditions?
- Which benchmark or data set is this comparison normally made on?
- Where is this method reported to fail?

Skip a question that an entry in `prior-work.md` already answers, and say so.

Group the questions before dispatching. Methods that one search covers together, such as a
method and its direct variant, are one question. Three to five questions are the normal size
of a survey; with more than that, state the grouping to the user before the scouts start,
because each question costs two scouts.

## 2. Dispatch the scouts, in parallel

Use the `literature-scout` agent. For each question dispatch at least two scouts with
different angles, in one message so that they run at the same time:

| Angle | Looks for |
| --- | --- |
| The method | The original paper, later corrections, existing implementations and their licenses |
| The numbers | Reported results, benchmarks, data sets, and the conditions of each number |
| The failures | Reported limits, negative results, and comparisons in which the method lost |

Give each scout the question, its angle, and a neutral description of the project: the
methods, the comparison and the kind of data. **Do not give a scout the end goal sentence or
any other statement of the result that the user hopes for**, because a goal such as "method
A is 100 times better" is that result. Do not give one scout the findings of another (4.4).

When the session has no web access, do not answer from memory. Write the questions to
`prior-work.md` under **Not searched**, tell the user, and ask for the background papers.

## 3. Check what the plan will depend on

A scout reports what it read, and a scout may have read a summary of a page and not the
page. Before an entry carries a plan row, open its source yourself and confirm the claim and
the number. The column **Confirmed by** records the difference: `lead` when this session
opened the source, `scout only` when it did not, and `not-verified` when nobody opened it. A
plan row that depends on an entry that is not `lead` says so.

## 4. Write `docs/plan/prior-work.md`

Add one row per source to the table **Entries**, with the next free id (`P1`, `P2`, …). Keep
the format of the file.

- Several scouts report the same source. Merge their reports into one row.
- Where two reports of one source disagree on a number, write both numbers into the row and
  mark it `not-verified` until this session has opened the source.
- A source that no plan row will use does not get an entry. It gets one line in the table
  **Other sources found**, so that a later survey does not search for it again.

Add every search query to **Searched**, including the queries that found nothing, because
"no prior work" means nothing without the list of what was searched.

Then state, for each method and each comparison:

- **Reuse**: an implementation exists and its license allows the use. The plan row uses it.
- **Reproduce**: a result is published and no usable code exists. The plan row states the
  published number as the expected outcome.
- **New**: the search found nothing. The plan row states the queries that support this.

## 5. Carry the result into the plan

- Each plan row that implements or compares a method cites its entries (`P3, P7`) in the
  section **Prior work that this plan depends on** of `PLAN.md`.
- A decision that the survey opens, such as a license that needs the user's judgment, goes
  under **Open decisions**.
- `/register-step` later cites the same ids in the assumptions and the expected outcome of
  the step.

## Done when

Every method and every comparison of the plan has at least one entry or a recorded search
that found nothing, and the user has seen the reuse, reproduce or new decision for each.
