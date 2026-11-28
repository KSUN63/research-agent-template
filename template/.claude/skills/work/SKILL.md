---
name: work
description: Implementation session. Take the next open step of the approved plan, set its tier, and run it through the pipeline to closure. Use whenever asked to add, build, implement, extend or fix anything beyond a trivial change. This is the default entry point for implementation work.
argument-hint: "[plan row or what to build]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, Task, Skill
---

# Work item

`.claude/rules/sequencing.md` 5.0, 5.1 and 5.4, and `.claude/rules/change-scope.md` are the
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
- The request is not a row of the plan: add the row under **Proposed steps** and ask the
  user. Work that has no row does not start (3.1).

## 2. Read before building

- The global plan `docs/plan/PLAN.md`. Edit only the row of this step.
- The local plan of the chunk; create it when it is absent: goal, done-when, ordered steps,
  what is out of scope, how to resume.
- `/recall-attempts` for this step. Cite the ids in the local plan.

## 3. State the step and its tier

One sentence, a done-condition that is a command with its expected result, and the tier
(3.2). When the step does not fit the limits of one pull request (3.4), split it and update
the plan before any code.

For a step that needs a scheduler, an accelerator or a data file: run
`python3 tools/environment.py check --compute`, derive the submission script from the
reference script in `.local/submit/`, and submit only when `scheduler.agent_may_submit` is
true. Otherwise prepare the script and give the user the command.

## 4. Run the step to closure

| Tier | Stages |
| --- | --- |
| Trivial | Edit, lint, commit on a branch. |
| Standard | `/plan-feature` → `/contract-first` → implement with tests (3.5) → `/stress-fixtures` → `/review-component` → `/gap-analysis` → `/record-attempt` → `/ship-slice` |
| Load-bearing | The Standard stages, a second review from a different angle, a run against real inputs, and approval of the pull request by a person. |

**Do not start the next step until the current one is closed.** Work in parallel only inside
a step, and only where the parts have disjoint files and independent verification (5.6).

When an approach is abandoned for another inside the step, run `/record-attempt` before the
next approach starts.

## 5. Leave a handoff (5.5)

At the end of each chunk, written for a reader who has none of this conversation: what
exists, what is verified and what is `not-verified` with numbers and their source, the exact
commands including the interpreter, the traps with the ids of their attempt entries, and the
first action of the next step.

## Stop and ask when

- The step shows a decision that nobody has taken. It goes to **Open decisions**.
- The step depends on something that is absent.
- The end goal in `CLAUDE.md` is not served by the step.
- A resource is needed that `.local/environment.json` does not allow.
