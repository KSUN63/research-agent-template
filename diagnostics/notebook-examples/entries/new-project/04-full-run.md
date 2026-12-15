# Notebook entry 04: The full run evaluates both arms on every fold of every configuration, and the comparison writes the verdict.

## Summary

Step 4 ran both arms of both frozen configurations on all 50 folds of
`RepeatedStratifiedKFold(5, 10, random_state=0)`, 200 units, and compared them. The step's
verdict is **confirmed**, because its registration predicted that the end goal would be false,
with the arm means and Δ that were observed. The end goal itself is **false**: under the
primary configuration the mean fold ROC AUC is 0.99127 on raw and 0.99471 on standardized
features, so Δ = 0.00344, below the margin 0.01; the secondary configuration (scikit-learn
defaults) gives Δ = 0.00583, also below the margin (`runs/20261201T212149Z-f81fdc73a334/comparison.json`). The expectation was not blind: a
reviewer of step 2 had already computed these means with plain `cross_val_score`, and the
registration used them as its expected values. Two independent reviewers then recomputed all
200 fold AUCs and the comparison and found them equal.

## 1. Header

<!-- generated:header -->
| Field | Value |
| --- | --- |
| End goal | On the scikit-learn breast-cancer dataset, logistic regression on standardized features reaches a mean 5-fold cross-validated ROC AUC at least 0.01 higher than the same model on raw features. |
| Plan row | 4: The full run evaluates both arms on every fold of every configuration, and the comparison writes the verdict. |
| Step record | `docs/plan/steps/04-full-run.md`, first committed in f81fdc7 of 2026-12-01 |
| State | closed |
| Approved | Kunyang Sun, 2026-12-01; registration hash `c0145ef8c7345d86` |
| Accepted | Kunyang Sun, 2026-12-01 |
| Code version | `3271f55`, the commit that closed the record |
| Data named in the record | none |
| Verdict | `confirmed` |
<!-- /generated -->
## 2. Question and expectation

<!-- generated:question -->
The full registration (investigation, assumptions and expectation) is in `docs/plan/steps/04-full-run.md`, locked under hash `c0145ef8c7345d86`. Its expected outcome and the meaning of each outcome are quoted here word for word.

**Expected outcome**

> - `ledger.jsonl` holds 200 rows, one `code_version` without `-dirty`, one `frozen_hash`;
>   `run.json` and `comparison.json` hold `reportable: true`.
> - Primary: 100 rows with status `ok`, `converged = 1`, `fit_warnings = 0`; `mean_raw` =
>   0.9912653180 and `mean_standardized` = 0.9947061633, each within 1e-9; Δ = 0.0034408453
>   within 2e-9; verdict **false**, so `end_goal_verdict` is **false**.
> - Secondary: 100 rows with status `ok`; the 50 raw rows with `converged = 0`; `mean_raw` =
>   0.9888933775 within 1e-9; `mean_standardized` within 1e-4 of 0.9947061633 (A4); Δ about 0.0058;
>   verdict false.
> - The interval of the primary Δ is reported; no value is registered for it.
>
> Reason: the expectation reproduces the reviewer's independent computation (see above).
>
> What would contradict it: a primary arm mean more than 1e-9 from the reviewer's value; any
> primary unit not `ok` or not converged; a verdict true; a row count other than 200; a
> `reportable: false`.


**What each outcome will mean**

> | Outcome | What it means | Consequence for the plan |
> | --- | --- | --- |
> | As expected | The end goal is **false** under the primary configuration: standardization raises the mean fold ROC AUC by about 0.0034, less than the margin 0.01, and the project's pipeline reproduces an independent computation. | Row 5 reports the false verdict with the interval and the secondary configuration; the end goal stays as written unless the user changes it. |
> | Contrary to the expectation | Either the pipeline differs from plain scikit-learn (A1 false), a primary fit did not converge (A2 false), or the verdict differs. | The difference is located before any report: a pipeline difference is a defect of steps 2 or 3; the plan gets a fix step, and row 5 waits. |
> | Undecided | A primary unit is `rejected` or `failed` (the comparison then says `undecided` or, by C1, `abstained`), or the run cannot finish (environment, time limit). | The units are stated; a `rejected` primary unit reopens D1 with the user; an environment failure is recorded as an attempt and the run repeated once. |

<!-- /generated -->
## 3. Method as run

**Machine and parameters.** The user's Mac, Python 3.12.16, scikit-learn 1.9.1, numpy 2.5.5,
scipy 1.18.1 (`runs/20261201T212149Z-f81fdc73a334/run.json`). Frozen values from `docs/plan/frozen/trial.yaml`
(`frozen_hash` `0974cc9e…` in all 200 rows): margin 0.01; split 5 × 10, `random_state: 0`;
primary `newton-cholesky`, `C: 1.0`, `l1_ratio: 0.0`, `max_iter: 100`, `tol: 1.0e-4`,
`require_convergence: true`; secondary `lbfgs` with the same values and
`require_convergence: false`. Decisions D1 (primary decides), D2 (50 paired folds) and D3 (a)
(the point estimate decides) apply. There were no jobs; the run was one process.

**Commands.** The two trial commands are recorded: `run.json` holds
`python -m scaling_trial.run --all`, and the record's Result holds the comparison command.
The others are rebuilt from the registration ("What is run").

```bash
uv run pytest tests/test_run.py tests/test_compare.py          # rebuilt; 105 tests at f81fdc7
uv run python -m scaling_trial.run --all                         # on f81fdc7, clean tree
uv run python -m scaling_trial.compare runs/20261201T212149Z-f81fdc73a334/ledger.jsonl
bash tools/ci_local.sh                                           # rebuilt; on f81fdc7, then 3271f55
```

The registration was approved and committed in f81fdc7 at 21:19:47 UTC
(`git show f81fdc7:docs/plan/steps/04-full-run.md`, `git log -1 --date=iso-strict f81fdc7`),
and the run folder was created at 21:21:51 UTC (`created_at` in `run.json`), so the registration
was locked before the run. The registered constraints from steps 2 and 3 were met: one new run
folder, serial units in one process, the committed frozen file, and `reportable` checked by hand
(record, Result).

No deviation from the registered method is recorded, and the record has no amendments.

## 4. Results

**The ledger.** `runs/20261201T212149Z-f81fdc73a334/ledger.jsonl` holds 200 rows, from [run 20261201T212149Z-f81fdc73a334/primary/raw/r0/f0] to
[run 20261201T212149Z-f81fdc73a334/secondary/standardized/r9/f4]; all 200 have status `ok`, one `code_version` (f81fdc7, not
dirty) and one `frozen_hash`. Its SHA-256 is `c4ee3e95…`, as `comparison.json` records. The
primary rows have `n_iter` 7, 8 or 9. All 50 secondary raw rows have `converged` 0, for
example [run 20261201T212149Z-f81fdc73a334/secondary/raw/r0/f0]; the other 150 rows have `converged` 1. Counts come from reading
the ledger with `json.loads` per line. The sum of `cost_seconds` is 15.8 s; the record states
16.5 s of wall-clock time for the run.

**The comparison** (`runs/20261201T212149Z-f81fdc73a334/comparison.json`; `end_goal_verdict` `false`, `reportable` true, 200 rows):

| Quantity | Primary (newton-cholesky) | Secondary (lbfgs) |
| --- | --- | --- |
| Mean fold ROC AUC, raw | 0.9912653180062285 | 0.9888933774914777 |
| Mean fold ROC AUC, standardized | 0.9947061633366087 | 0.9947196399759453 |
| Δ = standardized − raw | 0.003440845330380138 | 0.005826262484467604 |
| Corrected 95% interval of Δ | [−0.0011492, 0.0080309] | [−0.0006474, 0.0122999] |
| Per-repeat Δ, minimum to maximum | 0.0021117 to 0.0042148 | 0.0043877 to 0.0089065 |
| Repeats with per-repeat Δ ≥ 0.01 | 0 of 10 | 0 of 10 |
| Converged units, raw / standardized | 50 / 50 | 0 / 50 |
| Verdict | false | false |

The corrected sd is 0.0022841 (primary) and 0.0032214 (secondary), with factor 0.2700010 and
t(0.975, 49) = 2.0095752 for both.

**Against the registered values.** Differences, observed − registered: primary raw mean
0.9912653180062285 − 0.9912653180 = 6.2e-12; primary standardized mean 3.7e-11; Δ
0.003440845330380138 − 0.0034408453 = 3.0e-11; secondary raw mean −8.5e-12. The secondary
standardized mean lies 0.9947196399759453 − 0.9947061633366087 = 1.35e-5 from the primary
one, inside the registered 1e-4. Every value lies within its registered tolerance.

**Code versions and checks.** CI times are the "steps passed … in N s" line of each log under
`runs/ci_local/2026-12-01/`; the logs have no `exit=` line, so exit codes are `not-verified`.

| Commit | Time (UTC) | Change | Tests | Local CI |
| --- | --- | --- | --- | --- |
| f81fdc7 | 21:19 | `run_all`, `--all`, test of one repeat; registration | 105 of 105 (record) | PASS, 14/16, 116 s (`step4.log`) |
| f81fdc7 | 21:21 | the full run and the comparison | — | — |
| 3271f55 | 21:57 | record closed | — | PASS, 14/16, 120 s (`step4-final.log`) |
| d96f05e | 21:59 | merged into `main` | — | PASS, push, 13/16, 128 s (`main-push-step4.log`) |

No run failed. Four mutations of `run_all` each made a test fail (record, Result).

## 5. Analysis

<!-- generated:verdict -->
Verdict: **confirmed** (from the step record).

The state of each assumption, as the record's analysis gives it:

| Assumption | State | Observation |
| --- | --- | --- |
| A1. The pipeline reproduces plain `cross_val_score` | held | Both primary arm means and the secondary raw mean within 4e-11 of the reviewer's values; in review, all 200 fold AUCs equal to an independent computation (difference 0.0) |
| A2. Every primary unit converges without a warning | held | 100 of 100: `converged = 1`, `fit_warnings = 0` |
| A3. The run finishes within 30 minutes | held | 16.5 s |
| A4. lbfgs on standardized features reaches the newton-cholesky solution | held | The two standardized means differ by 1.35e-5 |

<!-- /generated -->
Every registered expectation occurred within its tolerance, and none of the registered
contradictions did, so the step's verdict is confirmed. That verdict concerns the prediction;
the end goal is false, because Δ = 0.00344 < 0.01 under the primary configuration, and the
whole corrected interval, up to 0.00803, lies below the margin.

A3 held by a wide margin: the registration expected about 5 minutes, and the run took 16.5 s.
A1 was tested against values that were known before the registration, so it shows that the
pipeline reproduces an independent computation, not that the result was predicted blind.

**Not shown:** a blind test of the end goal; the result for another split, another `C` or
solver budget, or another data set. P16 states that an unpenalized fit would not depend on
scaling, so the difference comes from the penalty and the optimizer (record, Analysis). The
interval is approximate (P17).

## 6. Exploratory analyses

**Exploratory: review round; added information.** One round of two passes by subagents that
did not write the code; the findings table in `.claude/reviews/full-run-2026-12-01.md` has 0
CRITICAL, 3 MAJOR and 7 MINOR rows. Nothing was fixed, because a change of `run.py` would change
the code version of the recorded run (record, open items F1 to F5). The reviewers recomputed all
200 fold AUCs with plain scikit-learn (largest difference 0.0, `n_iter` equal in all 200), the
comparison without `compare.py`, and the hashes; a rerun in a clean clone gave an identical
ledger apart from ids, times and costs. The MAJOR findings concern other runs: two concurrent
`--all` runs into one folder both succeed with 400 rows (F1); a partly failed run can still give
`reportable: true` (F2); the tests of `run_all` killed 1 of 11 further mutations (F3).

**Exploratory: other folds and solvers; added information** (reviewer pass 2, record Result).
One unshuffled `StratifiedKFold(5)`, option D2 (a), gives Δ 0.00271 (primary) and 0.00442
(defaults). newton-cholesky with `tol` 1e-12 and lbfgs with 200,000 iterations on raw features
give the same primary fold AUCs, and the gradient norm of the raw fit on all rows is 3.3e-6.
Swapping the positive class together with the score direction gives the same AUC.

**Exploratory: the secondary interval; added information.** The secondary interval reaches
0.0122999, above the margin (`runs/20261201T212149Z-f81fdc73a334/comparison.json`). Under D3 (a) the point estimate decides, so this does not
change the verdict.

**Exploratory: agreement with step 2; added information.** The primary standardized unit of
repeat 0, fold 0 gives 0.9846053062561415 at f81fdc7 [run 20261201T212149Z-f81fdc73a334/primary/standardized/r0/f0]. This is
the same value as both step-2 rows at 8d4661a and f011fab
[run 20261201T110656Z-f011fab43d1e/primary/standardized/r0/f0].

**Exploratory: published numbers; added information** (record, Analysis). P12 reports a mean of
0.9924 for raw features on unshuffled 5-fold CV with `max_iter = 5000`, against 0.99127 here; P13
reports 0.9959 for a standardized pipeline on a 455-row subset, against 0.99471 here. The
conditions differ, so the differences, 0.0011 and 0.0012, say nothing about this result.

## 7. Consequence for the plan

<!-- generated:consequence -->
> | Plan row | Proposal | Reason, from the analysis above |
> | --- | --- | --- |
> | 5 | keep: the shared report states the verdict **false** with Δ 0.00344, the interval, the per-repeat values, the secondary configuration, and that the run was not blind | The registered outcome "As expected" leads to row 5. |
> | 6 | keep, after row 5 | `example.yaml` is still in the frozen folder and in the frozen hash of every row; removing it after the report changes no recorded result. |
> | end goal | none proposed | The end goal is false as written; changing it is the user's decision, not a consequence of this step. |
> | new | a standard step that closes F1 to F5 (an exclusive ledger creation, a completion flag in `run.json` that `compare` requires before `reportable: true`, a cross-check of `run.json` with the rows, tests of `--all`), before any further run is reported | F1 and F2 could make a later run reportable that is incomplete or duplicated. |

<!-- /generated -->
| Proposal | Status | Where recorded |
| --- | --- | --- |
| Row 5: the shared report states the false verdict, Δ, the interval, the secondary configuration and that the run was not blind | open | `PLAN.md`, row 5 |
| Row 6: keep, after row 5 | open | `PLAN.md`, row 6 |
| End goal: no change proposed | the end goal is unchanged | `CLAUDE.md` at d96f05e |
| A standard step that closes F1 to F5 before any further run is reported | proposed | `PLAN.md`, Proposed steps |

**Re-evaluation against the end goal: further.** The question is now answered: under the frozen
primary configuration the end goal is false, with Δ = 0.00344 against the margin 0.01 and a
corrected interval that lies entirely below the margin. No remaining plan row can make it true;
only a change of the end goal, which is the user's decision, could. The result is reproduced by
two reviewers, but it is not blind, and `memory/PROJECT.md` records it with that limit.

## 8. Open questions

| Question | What would answer it |
| --- | --- |
| Would a blind replication give the same verdict? | A step whose registration states its expectation before any full-scale number exists, for example on another `random_state` of the split |
| Does the result depend on the penalty strength `C` or the solver budget? | A registered step that varies `C` and `max_iter`; P16 predicts no effect of scaling without a penalty |
| Does the corrected interval cover at about 95% on data of this size? | A simulation of coverage, as P17 describes |
| Can a later run be incomplete or duplicated and still be reportable (F1, F2)? | The proposed step that closes F1 to F5, with tests of concurrent and partly failed runs |
