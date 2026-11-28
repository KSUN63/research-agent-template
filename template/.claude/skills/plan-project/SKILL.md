---
name: plan-project
description: Planning session. Turn the end goal into docs/plan/PLAN.md - ordered steps that each have a done-condition, a tier and a test plan - and obtain the user's approval. Use after /onboard and before any implementation, and whenever the plan must be revised. Writes no code under src/.
allowed-tools: Read, Grep, Glob, Bash, Write, Edit
---

# Planning session

`.claude/rules/sequencing.md` 5.0 and 5.4, and `.claude/rules/change-scope.md` 3.1 to 3.5 are
the authority. This session ends with a plan file and an approval. It writes no code under
`src/`; the phase gate denies such an edit until the plan is approved.

The plan file is the only thing that the implementation sessions receive from this session.
Write it for a reader who has none of this conversation.

## 1. Read

- The end goal in `CLAUDE.md`, and `docs/plan/README.md` (session zero answers, decisions).
- `python3 tools/environment.py check` — the resources that the user allowed.
- `/recall-attempts` — what was already tried towards this goal.
- The code that exists: entrypoints, `contracts/capabilities.json`, the tests.

## 2. Ask what is still open, in one message

Use `/plan-feature` for the questions and for the three-column inventory (exists and
reusable, exists and needs a change, must be written). Wait for the answers.

## 3. Write `docs/plan/PLAN.md`

- Step 1 is tests and CI (5.2), including the proof that CI fails on a broken commit.
- Step 2 is one unit that runs from input to ledger row, with every other part stubbed.
- Each later step is one sentence, with a done-condition that is a command and its expected
  result, a tier (3.2), and the tests that it needs (3.5).
- For each step that needs a scheduler, an accelerator or a data file, state which resource
  from `.local/environment.json` it uses, the expected cost, and whether the user or the
  agent submits the job.
- Everything that only the user can decide goes under **Open decisions**, with what it
  blocks.
- Cite the id of each prior attempt that the plan depends on or avoids.

## 4. Check the plan against the goal

State which steps, once closed, make the end goal true or false. When no set of steps does,
report that before asking for approval.

## 5. Obtain approval

Present the step table and the open decisions. The user approves by changing the header of
`docs/plan/PLAN.md` to `Status: approved`, with their name and the date. The agent does not
change that line.

## Done when

`docs/plan/PLAN.md` has `Status: approved`, and it is committed on a branch named
`plan/<date>`. Implementation is a separate session (`/work`).
