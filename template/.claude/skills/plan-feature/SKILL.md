---
name: plan-feature
description: Plan before writing code: ask the blocking questions, inventory what already exists, and produce a three-column build list. Use at the start of implementation work, whenever a task would otherwise begin by exploring the repo, and before assuming a component must be written from scratch.
allowed-tools: Read, Grep, Glob, Bash
---

# Plan before building

`docs/rules/working-method.md` 4.8 is the authority, and 4.9 says when the design needs a
review of its own. **Do not write implementation code during this skill.**

## 1. Ask, in one message, then wait

First read what is cheap to read: the plan, the machine record, the prior attempts and the
entrypoints (4.8). Then send every blocking question at once. Do not explore for
long and ask afterwards — an hour of exploring produces a half-inferred layout and a guess,
and the guess is nearly always "this does not exist yet."

Cover:

- **Location** — where the code, data and compute are, and how to reach each.
- **What already exists** — for every component this work assumes must be written, does it
  exist already? Ask for file and function names.
- **The entrypoint** — the single command that runs the core operation today.
- **Conventions** — environment manager, test runner, branch and push permissions.
- **Network and credentials** — what the compute environment can reach; how secrets are
  supplied. Never ask for a secret to be pasted into chat.

If `docs/plan/README.md` lists project-specific "never guess" items, ask those too.

## 2. Inventory

Only after answers arrive. Read entrypoints, not file names. Search for components under
names other than the obvious one — a thing that classifies, scores, wraps a model call or
caches an intermediate may exist under a domain name rather than a role name.

Existing test fixtures with known-correct expected values are worth more than the code they
test: they are acceptance tests you cannot invent.

## 3. Report back, then wait again

Produce exactly this, and stop:

| Component | Status | Where / what changes |
| --- | --- | --- |
| … | exists, reusable | `path:function` |
| … | exists, needs changing | what changes and why |
| … | must be written | — |

Add: anything found that the plan did not anticipate, and anything the plan assumed that
is absent. Then wait for confirmation before any code.

**Inside `/work` this does not wait.** The build list goes into the local plan and into the
Investigation part of the step record, and the single approval of that record confirms it
(5.8). A question that the global plan, `.local/environment.json` or the feedback notes
already answer is not asked at all; one that remains becomes a row of the Discretion part
when the agent can bound it, and an **Open decision** when it cannot (5.10). One stop per
step, not three.

## 4. Check the goal is still reachable

Re-read the end goal in `CLAUDE.md`. If the inventory makes it unreachable as stated, say
so now. That is a finding, not a failure, and it is far cheaper now than after the build.

## Done when

The build list is confirmed by a human. Not before. Inside `/work`, when the global plan
already answers the questions, the build list goes into the local plan, and the user
confirms it by approving the step record that `/register-step` writes next.
