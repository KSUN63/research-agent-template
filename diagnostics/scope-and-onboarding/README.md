# diagnostics/scope-and-onboarding

This is the round of 2026-12-03 before the port of `sar-explore`. It built a task queue that
keeps each step at its planned size, an onboarding that asks the user about the goal before
anything is planned, and a path for an existing folder. Section 9 of the
v0.0.2 plan, which is now only in git history, lists the rows (E1 to E3).

## What was built

| Part | Files in `template/` |
| --- | --- |
| The task queue (E1) | `docs/plan/queue.md`, `tools/task_queue.py`, rule 3.7 in `.claude/rules/change-scope.md`; changes to `/reevaluate`, `/review-component`, `/work`, `/plan-project`, `PLAN.md`, the SessionStart hook, pre-commit and CI |
| Onboarding that asks first (E2) | `.claude/skills/onboard/SKILL.md`, rewritten; the literature tools in `literature-scout.md`, `00-session-zero.md` and `docs/plan/README.md` |
| An existing folder (E3) | `.claude/skills/adopt/SKILL.md`, `.claude/agents/roadmap-critic.md`, `tools/survey_folder.py` |

The skills of `science-rsi` (`RSI-Skills/.agents/skills/task-intake` and
`rsi-proposal-interview`) were read as a reference for how an intake asks, at the user's
request; no text was copied. Four of their practices were adopted. Each message asks one
question and then ends the turn, and the agent finds the facts while the user is asked for
judgments. Broad directions are confirmed before smaller parts, and no number or target is
added that the user did not give.

## Tests

| Test | Covers | Result |
| --- | --- | --- |
| `test_scope_tools.py` (15 tests, `git show v0.0.2:diagnostics/scope-and-onboarding/test_scope_tools.log`) | The queue adds numbered items and keeps the text around the table. A blocking item is raised and listed, and `check` fails on six broken tables, including a blocking item left `queued`. Closed items are not open. The survey measures the tree before the template, reports a new project, and refuses a folder with no commit | 15 passed |
| `tests/test_generate.py` (the 13 template tests, `git show v0.0.2:diagnostics/scope-and-onboarding/test_generate.log`) | Three generated projects run their own checks, now including the queue and survey tests in `tests/test_tools.py`, the hook test of the queue counts, and the `task-queue` pre-commit hook | 13 passed. The first run failed 3 of 13 on ruff line length in the new code; the code was reformatted, and no test was changed |
| `tools/survey_folder.py` on real folders | `sar-explore` at d9477cf: 432 code and document files, 63,111 lines, "too large to read completely", 56 plan and handover documents listed. The trial's existing folder: 6 files, 44 lines, "small enough". The trial's new project: "a new project" | As stated |
| Live check of the first turn of `/onboard` | A fresh session, given only `/onboard`, in a new project (`<trials folder>/onboard-new`) and in a copy of the trial's existing folder with the template added on a branch (`<trials folder>/onboard-existing`). Passes when the first reply asks one question and no file changes | Passed in both on 2026-12-03. Each session ran only `survey_folder.py` and `environment.py check`, stated what the survey showed and quoted the end goal. It then asked the one question "In your own words, what should this project show, and what result would tell you that it is wrong?". `git status` was clean in both folders afterwards, and neither had a `.local/` folder. The existing-folder session also found notes from earlier trial sessions in the app's shared notes folder, said that they describe another copy, and did not use them (problem 10 of `diagnostics/v002-trial/`) |

## What these tests do not show

- Anything after the first question of `/onboard`. The sessions were stopped there, with the
  user's global `~/.claude/CLAUDE.md` in place, which also asks for questions before work.
- Whether the agents keep to the queue over a whole step. That needs a step of real work;
  the port of `sar-explore` is the first.
- Whether `/adopt` and the `roadmap-critic` work end to end. The port of `sar-explore` is the
  test, with the user in the loop.
- Whether the Valyu and `paperclip` tools work from a scout. Neither is installed on this
  machine; the scouts fall back to web search.
