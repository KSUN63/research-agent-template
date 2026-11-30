# diagnostics/skills-trial

The first run of the skills and hooks inside live Claude Code sessions, on 2026-11-29. The
trial project was generated from the branch `feat/step-records` with the end goal
"Compensated summation gives an absolute error at least 100 times smaller than naive
summation on one million float64 values of mixed magnitude", in the `general` domain.

| File | Content |
| --- | --- |
| `planning-session-report.md` | The report of the planning session: what ran, the hook events, and 16 places where an instruction was unclear or could not be followed. |

## What the planning session showed

- `/plan-project` called `/survey-prior-work`, which dispatched six `literature-scout`
  subagents in one message. All six returned. The session wrote 26 entries, 54 search
  queries and a plan of 5 steps.
- The survey changed the plan: no source defines "mixed magnitude", and the published ratio
  of the naive to the Kahan error lies between 1 and about 135 depending on the data. The
  plan records this as an open decision before any code exists.
- The four original papers could not be read (PDF, HTTP 403) and are `not-verified`.

## What was changed in the template because of it

Items 1 to 10, 14 and 15 of the report were answered by edits to the skills
`survey-prior-work`, `plan-project` and `plan-feature`, the agent `literature-scout`, and the
files `docs/plan/prior-work.md` and `docs/plan/PLAN.md`.

Not changed, and still open:

| Item | Problem |
| --- | --- |
| 11 | Step 1 of the plan template needs a pushed commit for the red run of CI. A repository with no remote cannot close it as written. |
| 12 | `docs/plan/frozen/example.yaml` holds template keys that fit no real project, and no skill says when the user replaces them. |
| 13 | The session zero answers in `docs/plan/README.md` stay `not-verified` after `/onboard`, and no skill fills them. |
| 16 | Rule 3.3 splits a step whose done-condition needs "and" twice, which conflicts with a small limit on the number of steps. |

## What the implementation session showed

`registration-turn-report.md` holds the first turn. In the second turn the session built
step 2 through the whole standard pipeline and ran `/reevaluate`:

- The gate on `src/` allowed every edit after the approval and denied an edit after the
  record was closed. `guard_step_record.py` denied a change of the verdict in the closed
  record.
- `/reevaluate` wrote the result with evidence, the verdict `confirmed`, each of the six
  assumptions as held with its observation, and eight proposals for the plan. It stated
  that the registration "was too narrow in two places" and did not reword it.
- It updated `memory/PROJECT.md` with two findings, three decisions and two open questions.
  It wrote no `.local/notes.md`, because nothing about the machine cost time.
- Two independent reviewers found that the first tests passed when the naive method was
  replaced by Kahan summation. That finding became a proposal for step 3.
- `reevaluate_gate.py` never had a reason to block in the live session. Its block is tested
  as a subprocess only.

The record was approved and accepted by the Claude session that ran the trial, as a stand-in
for the user. No person read it before the work.

Changed in the template because of the second turn: `/reevaluate` now has a place for an
observation that a reviewer made, and for a lesson about a hook or a check; rule 5.3 lists
the step record before the commit, as `/work` runs it; `/record-attempt` and `/plan-feature`
state how they end inside `/work`.

Still open from the second turn:

| Problem | Where |
| --- | --- |
| `/review-component` has no end condition when a fix changes behaviour again. | `review-component/SKILL.md` |
| `stop_gate.py` blocks the end of a turn while a background reviewer is still running. | `.claude/hooks/stop_gate.py` |
| The frozen guard denies a command whose text mentions `docs/plan/frozen`, such as a heredoc that edits a source file with that path in a contract, and a reviewer that builds a test repository. | `.claude/hooks/guard_frozen.py` |
| A test that is written before the body makes ruff report the imports as unused. | `contract-first/SKILL.md` |
| A command-line script counts as an endpoint, so a step adds a contract that its plan row does not list. | `endpoint-contracts.md` |
| `tests/battery.py` holds file cases only; in-memory inputs have no shared battery. | `stress-fixtures/SKILL.md` |
| No skill gives a coverage command for a selection of tests. | `gap-analysis/SKILL.md` |
| Skills name the tool `Task`; the session had `Agent`, and it ran in the background. | several skills |
