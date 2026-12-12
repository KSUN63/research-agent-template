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
| Setup | 1 | `/onboard` | `.local/environment.json` passes `tools/environment.py check` |
| Planning | 2 | `/plan-project` | `docs/plan/PLAN.md` has `Status: approved`, set by the user |
| Implementation | 3 and later | `/work` | One step per session is the normal size |

The repository is the user's own copy, generated from the template or forked, before the
first session. The SessionStart hook states the phase. Until the plan is approved, the phase
gate denies an edit under `src/`; exploratory code goes in `.scratchpad/`.

A revision of the plan is a planning session. The user sets `Status: draft`, the plan is
revised, and the user approves it again.

## 5.1 — one step at a time

Define the next step as the smallest piece that can be finished, tested, reviewed and merged
on its own. **If it cannot be stated in one sentence with a done-condition, it is two
steps.** Do not start the next step until the current one is closed (5.3). Parallelism
happens inside a step (5.6), never across open steps. Before its work starts, a step states
what it expects, and a person approves that statement (5.8).

## 5.2 — step 1 of every plan is tests and CI, for every repository the plan touches

Before any feature work. An adopted folder may have a row 0 before it, which reorganises the
documents and removes files that nothing reads, and changes no code (`/adopt`). For each
repository: inventory what tests exist and what each needs (an accelerator, weights, a
private dependency, a shared filesystem); define the **CI-safe subset** — what needs none of
those — and run exactly that on every pull request and every push to the default branch;
label everything else "runs on the compute node, not in CI" and record where its result
lives.

A repository with no CI is `not-verified`, never "passing", and the plan states the
denominator ("1 of 5 repositories has CI"). Rule 4.6 applies to CI itself: **a workflow is
not trusted until it has been seen to go red on a deliberately broken commit.** CI
credentials are the user's to create and grant; never commit a token, and never work around
a missing one.

## 5.3 — closing a step

A step is closed when, in this order:

1. its tests and its edge-case battery (4.3) pass;
2. it has had an independent review (4.4);
3. its gap analysis (4.5) is written, including what was specified, implemented, tested and
   run, and the difference between them;
4. its step record holds the result, the analysis and the consequence for the plan, and a
   person accepted it (5.8);
5. it is committed on its own branch — **only the files this step created or changed, by
   explicit path, never `git add -A`, and never anyone else's uncommitted work** — as one
   pull request per step (3.4);
6. the plan files, the step record and `memory/PROJECT.md` are updated in the same commit
   (tick the row, record the branch);
7. `memory/attempts.jsonl` has an entry for the step, and one for each approach that was
   abandoned inside it (6.1). The entry is written before item 4, because the step record
   cites it.

The PR description states what changed, why, how it was tested, and — as prominently — what
it does **not** do or has not yet been run.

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
this conversation: what exists and what is verified versus `not-verified` (with numbers and
their source); the exact commands, including which interpreter; the traps that already cost
time, each with the id of its entry in `memory/attempts.jsonl`; and the first action of the next step. The long-run summary
of the project is `memory/PROJECT.md` (6.8); the handoff does not repeat it. **A number in a handoff cites the file it came
from; a claim that something works states what exercised it.** A session that stops before
its phase is done writes `docs/plan/handoff.md` (6.10).

## 5.6 — parallelise inside a step, with named ownership

Use subagents when sub-tasks have disjoint files and independent verification. The plan
states the split and who owns each file; anything that crosses a module boundary is
sequenced, not parallelised, because the later agent must read the earlier one's final form.
A subagent's work is verified by a pass that did not produce it (4.4); the lead owns the
commit and the plan rows.

## 5.7 — a submitted job runs what was submitted

A batch scheduler copies the batch script at submission. Editing the script afterwards —
even while the job is held — changes nothing; the source files that script calls are read
when it runs. A fix to a job script therefore needs a resubmission, and **a result is read
against the script that actually ran, not the one now on disk.**

## 5.8 — state the expectation before the work, analyse after it, then change the plan

A result means something only against what was expected before it existed. An expectation
that is written after the result agrees with the result every time. So every step in the
standard and load-bearing tiers has a **step record** in `docs/plan/steps/`, and every record
has the same format (`docs/plan/steps/README.md`). The work of a step runs in this order:

| Order | What is written | By | Skill |
| --- | --- | --- | --- |
| 1 | **The registration**: the investigation, the assumptions, the expected outcome, and what each possible outcome will mean for the plan | The agent | `/register-step` |
| 2 | **The approval**, which locks the registration with a hash | A person | `tools/step_record.py approve` |
| 3 | The work of the step | The agent | `/work` |
| 4 | **The result**: what was observed, with evidence | The agent | `/reevaluate` |
| 5 | **The analysis**: the verdict against the registration, and each assumption as held, not held or not tested | The agent | `/reevaluate` |
| 6 | **The consequence for the plan**: what changes in the remaining steps, written as proposals | The agent | `/reevaluate` |
| 7 | **The acceptance**, which closes the record | A person | `tools/step_record.py accept` |

Three properties hold:

- **The registration is not edited after the approval.** The assumptions and the expectation
  stay as they were written, also when the result shows that they were wrong. The analysis
  is written on top of them. A correction is a dated entry under **Amendments**.
- **An expectation states a result that would contradict it** (4.6). A registration in which
  every outcome leads to the same next step decides nothing, and the plan needs a different
  step.
- **The plan changes after the analysis, and only then.** The agent writes its proposals
  under **Proposed steps** in the global plan, and only the changes that the result forces
  on the remaining rows. New work that the result suggests goes into the task queue
  (`change-scope.md` 3.7). The next step is registered after a person
  accepted the record. A change of the plan rows is a planning session (5.0); the agent of a
  step changes only the status and the branch of its own row.

The trivial tier (3.2) needs no record. The lines `Status`, `Approved by`, `Registered` and
`Plan reviewed by` of a record are set by a person, through the tool.

## 5.9 — search what is published before a method is planned

A plan that implements a method, compares methods, or reports a number against a baseline
starts with a search of the literature and of public code. The search runs **in the planning
session**, through subagents (`/survey-prior-work`), also when the user supplied background
papers, because the background may not hold the one source that matters.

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
