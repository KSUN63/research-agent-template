# Notebook entry 01: The CI commands run locally and fail on a broken commit

## Summary

The repository has no remote, so the step asked whether a local run of the commands of
`.github/workflows/ci.yml` can serve as CI: green on a clean commit, red on a deliberately
broken commit, and green after the revert. The tool `tools/ci_local.py` was written and
then corrected twice after independent reviews, under three amendments. The final version
ran on c10 to c12: exit 0, then exit 1 with 12 of 14 steps passing and both test steps
failing only on the four predicted cases, then exit 0 again. The verdict is confirmed. For
the end goal, this provides a trusted check for steps 2 to 4 on one machine; it computes no
activation energy, and the GitHub workflow itself stays `not-verified`.

## 1. Header

<!-- generated:header -->
| Field | Value |
| --- | --- |
| End goal | A nonlinear least-squares fit of k(T) to data/rates.csv gives an activation energy within 1 kJ/mol of the linear fit of ln k against 1/T in fit_arrhenius.py. |
| Plan row | 1: The CI commands run locally and fail on a broken commit |
| Step record | `docs/plan/steps/01-local-ci.md`, first committed in df4d3f2 of 2026-12-01 |
| State | closed |
| Approved | Kunyang Sun, 2026-12-01; registration hash `7f9de571e4ace11c` |
| Accepted | Kunyang Sun, 2026-12-01 |
| Code version | `e76ff89`, the commit that closed the record |
| Data named in the record | none |
| Verdict | `confirmed` |
<!-- /generated -->
## 2. Question and expectation

<!-- generated:question -->
The full registration (investigation, assumptions and expectation) is in `docs/plan/steps/01-local-ci.md`, locked under hash `7f9de571e4ace11c`. Its expected outcome and the meaning of each outcome are quoted here word for word.

**Expected outcome**

> The workflow has 16 `run:` steps. Under `pull_request`, 2 of them are skipped (the
> `!= 'pull_request'` variants of the attempts and step record checks).
>
> | Run | Exit code | Steps pass / FAIL / skipped | Failed steps |
> | --- | --- | --- | --- |
> | c1, baseline | 0 | 14 / 0 / 2 | none |
> | c2, broken | 1 | 12 / 2 / 2 | `Tests, CI-safe subset` and `Adversarial battery`, each with the two cases `test_raises_on_a_reference_that_is_not_finite[nan]` and `[inf]` |
> | c3, revert | 0 | 14 / 0 / 2 | none |
>
> Each run takes less than 5 minutes. `uv run pytest tests/test_ci_local.py` passes.
>
> Reason: the deleted check is the only code that raises `ValueError("reference must be
> finite")`, and only these two parametrised cases assert that message.


**What each outcome will mean**

> | Outcome | What it means | Consequence for the plan |
> | --- | --- | --- |
> | As expected | The local CI fails on a deleted validation and passes after the revert. It is trusted for this repository: 1 of 1 repositories has a verified local CI. The GitHub workflow stays `not-verified`. | `docs/plan/ci.md` records the two runs. Step 2 is registered next. |
> | Contrary to the expectation | (a) The red run on c2 exits 0: the local CI does not detect a deleted validation, and it cannot be trusted. (b) The red run fails on another step, or on other tests: A4 is false, or the baseline is not clean. (c) The run on c1 fails: A1 is false. | (a) Step 2 does not start. The runner is corrected and the step is registered again. (b) The cause is found and recorded as an attempt. A corrected break is added under Amendments, and the red run is repeated. (c) A repair of the baseline is proposed as a step before step 2. |
> | Undecided | A step fails for a reason of the environment (A2 false: no network for `uv sync`, a missing program, a run longer than 10 minutes), so no check result exists. | The attempt is recorded as `inconclusive`. The user is asked how to provide what is missing. Step 2 does not start. |

<!-- /generated -->
## 3. Method as run

All runs took place on one Mac: macOS 27.2.1 arm64, bash 3.2.57, uv 0.13.8, system
`python3` 3.9.6, and Python 3.13.18 in the project environment (`runs/ci-local/40dda84.log`).
No scheduler was used, so there are no job scripts. The workflow has 2 `uses:` steps and 16
`run:` steps (18 step lines in `runs/ci-local/df4d3f2.log`); from c7 on, each log records
its blob, `477402ce…`. Every run used the event `pull_request` and the base `main` (the
`workflow:` line of each log). The step uses no frozen value and writes no ledger row, and
`runs/` holds no JSONL file (`find runs -name '*.jsonl'` prints nothing).

The commands, in the order of the run table in section 4 (step record, Result and
Amendments):

```bash
# Tool version 1, c1 to c3. The record states that c1 was wrapped in /usr/bin/time -p;
# this form of the wrapper is rebuilt.
/usr/bin/time -p uv run python tools/ci_local.py > runs/ci-local/df4d3f2.log 2>&1
uv run python tools/ci_local.py > runs/ci-local/<commit>.log 2>&1          # c2, c3
# Tool versions 2 and 3, c4 to c12 (first amendment)
uv run --frozen python tools/ci_local.py > runs/ci-local/<commit>.log 2>&1
# On the code of c7, before and after the fix of the base reference
uv run pytest tests/test_ci_local.py -k base_reference
uv run pytest tests/test_ci_local.py
```

The breaks: c2 deletes the two lines of the finite-reference check in `score_item` (break A).
Commits c5 and c11 add break B. In break B, an item that is absent from the manifest is scored
with `manifest.get(item_id, 0.0)`, so `score_item` returns a plausible number. Commits c3, c6
and c12 are `git revert` commits, and c11 is `git cherry-pick 6a38c70`.

- **Deviation:** first amendment. The tool was corrected, the command gained `--frozen`,
  and break B was added. Reason: review round 1 found inputs for which the tool exits 0
  where GitHub fails, and break A was detected only through an error message. Effect: c1 to
  c3 no longer carry the meaning "the local CI can be trusted".
- **Deviation:** second amendment. The tool reads the workflow from `HEAD` and runs the
  steps in a temporary `git worktree` of `HEAD`. Reason: round 2 found that a clean `git
  status --porcelain` does not exclude ignored or `skip-worktree` files. The planned runs c8
  and c9 were never made, because the baseline c7 failed.
- **Deviation:** third amendment. Under `pull_request`, `origin/${{ github.base_ref }}`
  becomes the local base `main`, and a new test checks that the replaced text resolves to a
  commit. Reason: c7 failed because the repository has no `origin`.
- **Deviation:** version 1 ran the steps with `bash --noprofile --norc -e -o pipefail -c`;
  the registration states `bash -e -c`. No step of `ci.yml` holds a pipe, so c1 to c3 do
  not depend on it (step record, Analysis).
- **Deviation:** only c1 was timed, and the logs of version 1 hold no exit code. The exit
  codes of c1 to c3 exist only in the step record.

Each amendment was committed together with the tool change that it describes: `git show
--stat` of `5fea9dd`, `cbae85b` and `40dda84` lists `docs/plan/steps/01-local-ci.md` beside
`tools/ci_local.py`. Git therefore cannot show that an amendment was written first. The
step record does not state this.

## 4. Results

Counts and exit codes are printed by `grep -E '^([0-9]+ pass|exit code)'
runs/ci-local/<commit>.log`. Sums of step times are printed by `grep -E
'^(pass|FAIL|skipped) +[0-9.]+ s ' runs/ci-local/<commit>.log | awk '{t+=$2} END{print t}'`.
The logs are untracked and have no backup (`docs/plan/ci.md`).

| Run | Commit | Tool version | Exit code | pass / FAIL / skipped of 18 | Failed steps | Sum of step times (s) |
| --- | --- | --- | --- | --- | --- | --- |
| c1 | `df4d3f2` | 1 | 0 (shell; step record) | 14 / 0 / 4 | none | 38.6; wall time 38.9 by `time -p` (step record) |
| c2 | `658ac4e` | 1 | 1 (shell; step record) | 12 / 2 / 4 | both test steps | 38.6 |
| c3 | `aa15af4` | 1 | 0 (shell; step record) | 14 / 0 / 4 | none | 28.2 |
| c4 | `5fea9dd` | 2 | 0 | 14 / 0 / 4 | none | 29.5 |
| c5 | `6a38c70` | 2 | 1 | 12 / 2 / 4 | both test steps | 29.8 |
| c6 | `7156341` | 2 | 0 | 14 / 0 / 4 | none | 30.0 |
| c7 | `cbae85b` | 3 | 1 | 11 / 3 / 4 | the three base comparisons | 52.5 |
| c10 | `40dda84` | 3, fixed | 0 | 14 / 0 / 4 | none | 53.8 |
| c11 | `421e6bb` | 3, fixed | 1 | 12 / 2 / 4 | both test steps | 54.3 |
| c12 | `014646d` | 3, fixed | 0 | 14 / 0 / 4 | none | 53.8 |

- "Both test steps" are `Tests, CI-safe subset` and `Adversarial battery`. The 4 skipped
  steps are the 2 `uses:` steps and the 2 steps with `if: github.event_name !=
  'pull_request'` (the `skipped` lines of each log).
- Failed cases (`grep '^FAILED' runs/ci-local/<commit>.log`). In c2, each test step failed
  only on `test_raises_on_a_reference_that_is_not_finite[nan]` and `[inf]`. In c5 and c11,
  each failed on exactly four cases: these two ("Regex pattern did not match") and the
  cases `zzz` and `a` of `test_abstains_with_a_reason_and_no_value` ("assert 4.0 is None").
- In c7, each failed step reported that `origin/main` cannot be read
  (`runs/ci-local/cbae85b.log`).
- Each revert restored its baseline tree: `git diff --quiet` exits 0 for
  `df4d3f2`/`aa15af4`, `5fea9dd`/`7156341` and `40dda84`/`014646d`.
- Tests of the tool (step record): 66 passed on version 2; on the code of c7, 4 cases of
  `-k base_reference` failed; after the fix, 95 of 95 passed.
- In c1 to c3, the test steps ran 131 and 89 tests, counted from the progress output (step
  record); the logs print no "N passed" line.
- In every run, the base comparisons compared 0 earlier attempt lines and 0 earlier step
  records, because `main` held none (step record).

## 5. Analysis

<!-- generated:verdict -->
Verdict: **confirmed** (from the step record).

The state of each assumption, as the record's analysis gives it:

| Assumption | State | Observation |
| --- | --- | --- |
| A1, the baseline passes | held | c1, c4 and c10 exit 0 with 14 pass. The red run on c7 came from a defect of the tool, not of the baseline (attempt `2026-12-01-39ec47`) |
| A2, the programs exist on this Mac | held | No step of the 10 runs failed with an error of the environment |
| A3, `main` is the base | held | `git merge-base main HEAD` = `git rev-parse main` = `46a7205` during all runs (both evidence reviews checked it) |
| A4, the break is caught only by the two cases | held as stated; weaker than intended | In c2 only the two cases failed. `score_item` still raised a `ValueError` of `Outcome`, so the cases detected a changed message, not a missing safeguard. Break B (c5, c11) was added to show the detection of a plausible number |
| A5, a run takes less than 5 minutes | held | The longest sum of step times is 54.3 s (c11); the time from commit to log is at most 56 s |

<!-- /generated -->
The registered pattern of green, red on the break and green after the revert was observed
for every tool version that completed its runs. The meaning "the local CI can be trusted"
rests on c10 to c12 only, because the reviews showed that versions 1 and 2 could pass where
GitHub fails.

Two differences are not assumptions. The registration expected 2 skipped steps and 4 were
skipped: it counted only `run:` steps, although its own design table skips the 2 `uses:`
steps. No outcome row covers "as expected, but the review rejects the tool".

What the result does not show:

- That `ci.yml` passes on GitHub's `ubuntu-latest`.
- That each check can fail. The two test steps were seen red on a code defect, and they
  count as one detection, because the adversarial selection is a subset of the CI-safe
  selection. Three steps were red only because the base could not be read (c7). Nine steps
  were never seen red.
- That the append-only and lock comparisons with `main` work, because they compared 0 lines.

## 6. Exploratory analyses

- Exploratory: three rounds of independent review, each with a correctness pass and an
  evidence pass (`.claude/reviews/ci_local-2026-12-01.md`). Rounds 1 and 2 changed the
  method: their findings led to the first and second amendments (section 3).

  | Round | Tool | Correctness: CRITICAL / MAJOR | Mutants that survived the tool's tests | Evidence pass |
  | --- | --- | --- | --- | --- |
  | 1 | `df4d3f2` | 1 / 6; CRITICAL: `uv run` rewrites a stale `uv.lock` before `uv lock --check` runs | 10 of 19 | 2 MAJOR: break A detected only through a message; no exit code in the logs |
  | 2 | `5fea9dd` | 1 / 5; CRITICAL: the clean-tree check of the second amendment | 18 of 43 | every logged field matched the first amendment; 2 step-time sums of c2 and c3 corrected |
  | 3 | `014646d` | 0 / 5; no input found for which the tool exits 0 on the present `ci.yml` and a clean tree while GitHub fails | 10 of 42 | c10 to c12 matched the third amendment in every logged field |

- Exploratory: a subagent read the GitHub documentation on 2026-12-01. It states that GitHub
  ignores case when it compares strings. The default shell `bash -e {0}` on Linux comes from
  a summary of a part of the page that was not read word for word (step record, Result).
  This added information; the fix of the case comparison is part of the first amendment.
- Exploratory: the local CI also ran on the closing commit `e76ff89`: exit 0, 14 / 0 / 4,
  48.2 s (`runs/ci-local/e76ff89.log`). The step record does not refer to this run. It only
  added information.
- Exploratory: for this entry, the sums of step times were recomputed from the 10 logs with
  the `awk` command of section 4. They agree with every sum in the step record; the sum of c7
  (52.5 s) is not in the record. This only added information.

## 7. Consequence for the plan

<!-- generated:consequence -->
> | Plan row | Proposal | Reason, from the analysis above |
> | --- | --- | --- |
> | 1 | close; `docs/plan/ci.md` records c10 to c12 and the command `uv run --frozen python tools/ci_local.py` | The verdict is confirmed for the final tool version |
> | 2 | keep; add to its tests one deliberate break in which the fit returns a number where it must abstain (for example on non-convergence), and run the local CI on it | Break A showed that a message test alone can pass a broken safeguard; break B showed that a value test catches a plausible number. Step 2 adds the endpoint whose plausible number decides the goal |
> | 3, 4, 5 | keep | Nothing in this result changes them |
> | new, after row 1 is merged | one red run of `Attempts record is valid and append-only` against `main`, with an edited committed entry | The comparison with `main` compared 0 lines in every run; after the merge, `main` holds 3 entries. Proposed, not required for the end goal |
> | new, any time | harden `tools/ci_local.py` against the five MAJOR findings of the third correctness review (checkout not inspected, quoted workflow names, `HOME` and the global git configuration, 10 surviving mutants, base recorded by name), with a new red run | The final review found no false exit 0 on the present `ci.yml`; each finding needs a change of `ci.yml`, of the repository configuration or of `main` during a run. Review record `.claude/reviews/ci_local-2026-12-01.md`. Not required for the end goal |
>
> The proposals are under **Proposed steps** in `PLAN.md`. The plan rows are not changed by
> this step.

<!-- /generated -->
Status of the proposals, read from `PLAN.md` on `main` and `python3 tools/step_record.py
status` on 2026-12-01:

| Proposal | Status | Where it is recorded |
| --- | --- | --- |
| Row 1: close | accepted | the status tool reports record 01 as closed; row 1 of `PLAN.md` is closed |
| Row 2: add a break that returns a number where the fit must abstain | accepted | the registration of step 2 ("proposed in step record 01 and approved with this record") |
| Rows 3, 4, 5: keep | accepted | the rows are unchanged on `main` |
| New: a red run of the append-only check against `main` | proposed | Proposed steps in `PLAN.md`; no decision recorded |
| New: harden `tools/ci_local.py` against the five MAJOR findings of round 3 | proposed | Proposed steps in `PLAN.md`; no decision recorded |

Re-evaluation against the end goal: **closer, by a precondition only**. The goal depends on
the difference between two Ea values of `data/rates.csv`, and this step computed no Ea.
`PLAN.md` requires step 1 so that the checks of steps 2 to 4 can be trusted, and that
precondition now holds for one repository on one machine. The GitHub workflow stays
`not-verified` (`docs/plan/ci.md`, Denominator).

## 8. Open questions

| Question | What would answer it |
| --- | --- |
| Does `ci.yml` pass on GitHub's `ubuntu-latest`, with bash 5 and another Python? | One run on GitHub Actions; this needs a remote, which the repository does not have (`memory/PROJECT.md`) |
| Does each of the 9 steps that were never seen red fail on the defect that it checks? | One deliberate break per step, for example a lint error, a type error or a stale contract registry, each with a local CI run |
| Does the append-only check detect an edited attempt entry, now that `main` holds entries? | The proposed red run with an edited committed entry. The runs of step 2 compared 3 earlier lines with `main`, but none was red on this check (step record 02) |
| Does the final tool exit 0 where GitHub fails, under the five MAJOR findings of round 3? | The proposed hardening step, with a test for each finding and a new red run |
