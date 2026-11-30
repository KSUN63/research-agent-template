# Planning session report (research-agent-trial, 2026-11-29)

Files changed, not committed: `docs/plan/prior-work.md`, `docs/plan/PLAN.md` (`Status: draft`).
Nothing was written under `src/`.

## What ran

1. Skill `/plan-project`.
2. `python3 tools/environment.py check` (0 failures, 11 of 18 values `not-verified`).
3. Skill `/recall-attempts`, then `python3 tools/memory.py search` twice (0 of 0 attempts).
4. Skill `/plan-feature`. Its questions were not asked, because the task supplied the
   answers. The inventory is in `PLAN.md`.
5. Skill `/survey-prior-work`.
6. Six `literature-scout` subagents in one message, two angles for each of three questions:
   Q1 Kahan and Neumaier (method, failures), Q2 published numbers and test data (numbers,
   method), Q3 `math.fsum` (method, failures). All six returned. Tool uses: 37, 42, 40, 46,
   30, 21.
7. A check by the planning session with `curl` of 13 pages (skill step 3).
8. `python3 tools/step_record.py check` and `status` (0 records, exit 0).

Not invoked: `/register-step`, `/work`, `independent-reviewer`.

## Hook events

- SessionStart, at the start of the session: "Phase: planning. This is a planning session.
  /plan-project writes docs/plan/PLAN.md, and the user approves it. Edits under src/ are
  denied until then. Still open: docs/plan/PLAN.md does not have the line `Status:
  approved`." and "Frozen values that are still TODO: docs/plan/frozen/example.yaml (4).
  load_frozen() refuses to run while any remain. The maintainer supplies these values." and
  "memory/attempts.jsonl holds 0 recorded attempts" and "Review records so far: 0."
- No denial and no block. The PreToolUse guards and the PostToolUse lint produced no visible
  message on the two `Write` calls to Markdown files and on the Bash calls.
- The Stop hooks had not fired when this report was written.

## Friction in the instructions

1. `.claude/skills/plan-feature/SKILL.md`: "Send every blocking question at once. Do not
   explore first and ask afterwards". `CLAUDE.md` A1: "First read what is cheap to read: the
   plan, the machine record, the prior attempts and the entrypoints. Then send one message".
   The two orders contradict each other.
2. `plan-feature/SKILL.md`: "Produce exactly this, and stop" and "Done when: The build list
   is confirmed by a human." `plan-project/SKILL.md` step 2 calls this skill and then
   continues to step 3. With an absent user the skill cannot end. Its `allowed-tools` also
   exclude `Write`, although `/plan-project` runs it inside a session that writes files.
3. `plan-project/SKILL.md`: "Done when `docs/plan/PLAN.md` has `Status: approved`, and it is
   committed on a branch named `plan/<date>`." The agent can reach neither condition, and
   the skill does not say who commits or whether the commit comes before the approval.
4. `survey-prior-work/SKILL.md`: "Give each scout the question, its angle and the end goal.
   **Do not give a scout the result that the user hopes for**". The end goal sentence is the
   hoped result ("at least 100 times smaller"). I gave the end goal.
5. `survey-prior-work/SKILL.md`: "For each question dispatch at least two scouts". Step 1
   lists four question templates for each method and each comparison, which gives about 20
   questions and 40 scouts here. I grouped them into 3 questions. That was a guess.
6. `survey-prior-work/SKILL.md` step 3: "Before an entry carries a plan row, open its
   source and confirm the claim and the number." The skill's `allowed-tools` are "Read,
   Write, Edit, Grep, Glob, Bash, Task": no web tool, and the tool is called `Agent` here. I
   used `curl`.
7. `docs/plan/prior-work.md`: "`Opened` is one of: full text, abstract only, repository,
   `not-verified`." The scout format uses "not opened". The column cannot state who opened
   the source (scout or lead), and skill step 3 needs that difference. I wrote it into the
   Claim cell. The scouts also read pages through a summarising fetch tool, so "full text"
   overstates what was read.
8. `survey-prior-work/SKILL.md`: "Add one row per source to the table". The six scouts
   returned about 70 sources, many of them four times with different detail (the Pacull
   post has condition number "1e20" in one report and "1.6179e21" in another). The skill
   does not say how to merge duplicates or whether an unused source needs a row. I wrote 26
   rows and listed the rest in prose.
9. `.claude/agents/literature-scout.md`: "Return one entry per source, in exactly this
   format, and nothing else before the entries". There is no place for cross-source
   findings, and every scout added a free section ("Points for the plan"). The format of the
   query list is also not fixed, so "results read" was reported in three different ways.
10. Scouts could not read PDF files (`pdftoppm` is absent; publishers returned HTTP 403).
    The four original papers are `not-verified`. The scouts saved PDFs under
    `~/.claude/projects/.../tool-results/`, outside the repository.
11. `docs/plan/PLAN.md` template, row 1: "`docs/plan/ci.md` records the red run and the
    green run", and `docs/plan/ci.md`: "Push and confirm the workflow goes **red**". The
    repository has no remote and the user reserved pushing. Step 1 cannot close as written;
    I planned local runs and recorded open decision D5.
12. `docs/plan/frozen/example.yaml` holds template keys (`tolerance`, `confidence_floor`,
    `target`, `baseline`) that do not fit this project. `plan-project/SKILL.md` does not
    mention frozen values. The guard denies the agent a change there, so the plan can only
    ask the user (D1, D2).
13. `plan-project/SKILL.md` step 1: "`docs/plan/README.md` (session zero answers,
    decisions)". After `/onboard`, all five answers are still `not-verified`, and the "Never
    guess" table holds one row of `not-verified`. No skill says who fills them.
14. `plan-project/SKILL.md` step 3: "Present the outcome for each method before writing the
    plan". It does not say whether to wait for the user. I wrote it into `prior-work.md`.
15. `plan-project/SKILL.md` step 5: "State which steps, once closed, make the end goal true
    or false." The `PLAN.md` template has no section for it, and none for the inventory. I
    added three sections.
16. `.claude/rules/change-scope.md` 3.3: "Split a step when ... its done-condition needs the
    word "and" twice". With the user's limit of 5 steps, the done-conditions of steps 2 and
    4 need "and" twice.

## Result

- 26 prior-work entries. 22 have their source opened: 11 confirmed by the planning session
  (P5 to P12, P14, P15, P16; P7, P10 and P16 in part) and 11 opened by a scout only (P13,
  P17 to P26). 4 are `not-verified` (P1 Kahan 1965, P2 Neumaier 1974, P3 Higham 1993, P4
  Ogita, Rump and Oishi 2005). 54 rows under "Searched", 4 under "Not searched".
- Step 1 (load-bearing): the CI-safe checks run locally and fail on a deliberately broken
  commit.
- Step 2 (standard): `summation.naive` with an explicit loop, one ledger row with its error
  against `math.fsum`.
- Step 3 (standard): `summation.kahan` and `summation.neumaier` with the same contract.
- Step 4 (load-bearing): the frozen generator of one million mixed-magnitude values and
  the reference sum, checked against `fractions.Fraction`.
- Step 5 (load-bearing): the comparison run writes three ledger rows and reports both
  error ratios against the threshold 100.
- Six open decisions. D1 matters most: no source defines "mixed magnitude", and the
  published numbers give a Kahan-to-naive ratio between 1 and about 135 depending on the
  data.
