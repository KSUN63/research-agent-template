# Notebook entry 02: One unit runs from input to ledger row: the data loader and the fold evaluator compute the ROC AUC of one arm on one fold of the frozen split and append one ledger row.

## Summary

Step 2 asked whether one unit of the trial, the standardized arm of the primary
configuration on repeat 0, fold 0, runs from the frozen values to one ledger row with
provenance, and whether the fold evaluator abstains on bad input. The data loader, the fold
evaluator and the one-unit run were written and tested, the unit ran on two clean commits,
and two independent review rounds led to one set of fixes. The verdict is confirmed: both runs
gave status `ok`, `n_iter` 7, `converged` 1 and a fold ROC AUC of 0.9846053062561415, inside
the registered range 0.97 to 1.00 [run 20261201T104724Z-8d4661a7d2dc/primary/standardized/r0/f0] [run 20261201T110656Z-f011fab43d1e/primary/standardized/r0/f0]. The end goal has no new evidence, because one
fold of one arm is not a mean over 50 folds; the plan is closer, because step 4 repeats this
unit 200 times.

## 1. Header

<!-- generated:header -->
| Field | Value |
| --- | --- |
| End goal | On the scikit-learn breast-cancer dataset, logistic regression on standardized features reaches a mean 5-fold cross-validated ROC AUC at least 0.01 higher than the same model on raw features. |
| Plan row | 2: One unit runs from input to ledger row: the data loader and the fold evaluator compute the ROC AUC of one arm on one fold of the frozen split and append one ledger row; aggregation and comparison are stubbed. |
| Step record | `docs/plan/steps/02-one-unit.md`, first committed in 8d4661a of 2026-12-01 |
| State | closed |
| Approved | Kunyang Sun, 2026-12-01; registration hash `758d5998aae6aa91` |
| Accepted | Kunyang Sun, 2026-12-01 |
| Code version | `3e81a1f`, the commit that closed the record |
| Data named in the record | none |
| Verdict | `confirmed` |
<!-- /generated -->
## 2. Question and expectation

<!-- generated:question -->
The full registration (investigation, assumptions and expectation) is in `docs/plan/steps/02-one-unit.md`, locked under hash `758d5998aae6aa91`. Its expected outcome and the meaning of each outcome are quoted here word for word.

**Expected outcome**

> - The three test files pass; the battery cases abstain or raise as the design table
>   states; the worked instance gives 7/9 within 1e-12; `build.py --check` and `selftest.py`
>   pass.
> - The real unit appends exactly 1 row with status `ok`, a `code_version` without `-dirty`,
>   `converged = 1`, `n_iter` below 100, and a fold ROC AUC between 0.97 and 1.00. `run.json`
>   holds the data hash and the versions.
> - `bash tools/ci_local.sh` exits 0 with `venv_python=3.12.x`.
>
> Reason for the AUC range: the per-fold AUCs that P12 reports for 5-fold CV on all rows lie
> between 0.979 and 0.998 (raw features, long fit), and P13 reports a mean of 0.9959 for a
> standardized pipeline on a subset. A single fold varies more than a mean, so the range is
> wider than both.
>
> What would contradict it: a fold AUC below 0.97 or equal to 1.00 exactly, status
> `rejected` (A3 false), a loader check that raises (A2 false), or a battery case that returns
> a value.


**What each outcome will mean**

> | Outcome | What it means | Consequence for the plan |
> | --- | --- | --- |
> | As expected | One unit runs from the frozen values to a ledger row with provenance, and the fold evaluator abstains on the battery. | Step 3 (comparison on fixtures) starts on its registration; step 4 can loop the same unit over 2 arms × 2 configurations × 50 folds. |
> | Contrary to the expectation | Either the data or the solver behaves differently from the prior work (A2, A3 or A5 false), or the evaluator returns a number where it must abstain. | A data or label difference stops the plan: the end goal's number depends on it, and the user decides. A primary fold that does not converge reopens D1 before step 4. A battery failure is fixed inside this step. |
> | Undecided | The run cannot complete for a reason outside the code: the package index, the lock file, or a dirty tree. | The cause is recorded as an attempt and the run repeated once; if it repeats, the step stops and the cause is reported. |

<!-- /generated -->
## 3. Method as run

**Machine and parameters.** The user's Mac, Python 3.12.16, scikit-learn 1.9.1, numpy 2.5.5,
scipy 1.18.1 (`runs/20261201T110656Z-f011fab43d1e/run.json`). The frozen values come from
`docs/plan/frozen/trial.yaml` (`frozen_hash` `0974cc9e…` in both rows): primary
configuration `solver: newton-cholesky`, `C: 1.0`, `l1_ratio: 0.0`, `max_iter: 100`,
`tol: 1.0e-4`, `require_convergence: true`; split `RepeatedStratifiedKFold` with 5 splits,
10 repeats, `random_state: 0`; `StandardScaler` with mean and standard deviation. There were
no jobs.

**Commands.** The `uv` and test commands are rebuilt from the step record (Result); no file
records their command lines. The unit command is recorded in the second `run.json` in a
reconstructed form (Amendments 3).

```bash
# rebuilt from the record
uv lock && uv sync --all-extras
uv run pytest tests/test_data.py tests/test_cv_auc.py tests/test_run.py      # 93 tests at 8d4661a
uv run python contracts/build.py --check && uv run python contracts/selftest.py
uv run lint-imports
uv run python -m scaling_trial.run --config primary --arm standardized --repeat 0 --fold 0   # on 8d4661a
bash tools/ci_local.sh                                                       # on 8d4661a
# review round 1, fixes committed as 25341de; the same test command: 134 tests
uv run python -m scaling_trial.run --config primary --arm standardized --repeat 0 --fold 0   # on f011fab
bash tools/ci_local.sh                                                       # on f011fab, then 3e81a1f
```

**Deviation:** since 25341de a fit counts as converged only when `n_iter < max_iter` and it
raised no ConvergenceWarning and no LinAlgWarning; the registered rule was `n_iter_ <
max_iter` alone (Amendments 1). The first row was written under the old rule and has no
`fit_warnings` [run 20261201T104724Z-8d4661a7d2dc/primary/standardized/r0/f0]; the second, under the new rule, has `fit_warnings` 0 [run 20261201T110656Z-f011fab43d1e/primary/standardized/r0/f0].

**Deviation:** the arm, configuration, repeat and fold are held by `config_id` and `unit_id`,
because `LedgerRow` has no `params` field (Amendments 2).

**Deviation:** `run.json` holds a reconstructed `python -m scaling_trial.run …` line, and only
the command of the first unit; the first `run.json` has no `command` field at all
(Amendments 3; `runs/20261201T104724Z-8d4661a7d2dc/run.json`).

**Deviation:** the registered commands need `uv sync --extra dev` first in a fresh clone
(Amendments 4). `pyproject.toml` also received a mypy override for `sklearn.*` and `scipy.*`,
which the build list did not include, because scikit-learn ships no `py.typed` (record,
Result).

## 4. Results

**The real unit.** Both rows are the only rows of their ledgers.

| Field | Run on 8d4661a [run 20261201T104724Z-8d4661a7d2dc/primary/standardized/r0/f0] | Run on f011fab [run 20261201T110656Z-f011fab43d1e/primary/standardized/r0/f0] |
| --- | --- | --- |
| `status` | `ok` | `ok` |
| Fold ROC AUC (`outcome.value`) | 0.9846053062561415 | 0.9846053062561415 |
| `n_iter`, `max_iter`, `converged` | 7, 100, 1 | 7, 100, 1 |
| `fit_warnings` | not recorded | 0 |
| `n_train`, `n_test` | 455, 114 | 455, 114 |
| `cost_seconds` | 1.369 | 1.285 |
| `code_version` | `8d4661a7…` (no `-dirty`) | `f011fab4…` (no `-dirty`) |
| `run.json`: `reportable`, `data_sha256` | true, `13020d9e…` | true, `13020d9e…` |
| `run.json`: `split_sha256`, `frozen_tracked` | not recorded | `f4b76413…`, true |

The AUC lies 0.9846053 − 0.97 = 0.0146053 above the lower bound and 1.00 − 0.9846053 =
0.0153947 below the upper bound of the registered range.

**Code versions and checks.** Test counts and the mutation run come from the step record
(Result; outputs in the untracked `.scratchpad/`). CI times are the "steps passed … in N s"
line of each log under `runs/ci_local/2026-12-01/`; the logs have no `exit=` line, so exit
codes are `not-verified`.

| Commit | Time | Change | Tests passed | Local CI |
| --- | --- | --- | --- | --- |
| 8d4661a | 12-01 02:47 | three modules, tests, contracts | 93 of 93 (14, 59, 20) | PASS, 14/16, 77 s (`step2-8d4661a.log`) |
| 25341de | 12-01 03:06 | fixes of review round 1 | 134 of 134 (15, 80, 39) | not run |
| f011fab | 12-01 03:06 | result recorded | — | PASS, 14/16, 81 s (`step2-f011fab.log`) |
| 3e81a1f | 12-01 12:08 | record closed | — | PASS, 14/16, 120 s (`step2-final.log`) |
| 2ff3ad5 | 12-01 12:10 | merged into `main` | — | PASS, push, 13/16, 110 s (`main-push-step2.log`) |

At 8d4661a (record, Result): the data loader saw X of shape (569, 30), class counts [212, 357]
and `target_names` `['malignant', 'benign']`. The worked instance gave 7/9 within 1e-12, and
the reversed class gave 2/9. In the battery, 16 cases × 2 arms abstained with a reason and no
value; 10 malformed calls raised `ValueError`, 7 frozen-file cases `FrozenConfigError`, and 9
data differences `DataCheckError`. The contracts held 4 endpoints with 0 self-test failures,
and `lint-imports` kept 3 contracts.

**Failed runs.** A first version of the leakage test failed: on repeat 0, fold 0, a scaler
fitted on all rows gives the same AUC, 0.9846053062561415, as one fitted on the training part.
The test now uses another fold of the frozen split, on which the two differ (record, Result).

## 5. Analysis

<!-- generated:verdict -->
Verdict: **confirmed** (from the step record).

The state of each assumption, as the record's analysis gives it:

| Assumption | State | Observation |
| --- | --- | --- |
| A1. scikit-learn 1.9.x resolves on Python 3.12 and installs | held | `uv lock` added scikit-learn 1.9.1; `run.json` records 1.9.1 and Python 3.12.16 |
| A2. 569 × 30, 212 / 357, `['malignant', 'benign']` | held | The loader's check passed on the real data; the values were printed before the code was written |
| A3. newton-cholesky converges on repeat 0, fold 0 with `n_iter` below 100 | held | `n_iter = 7`, `converged = 1`, status `ok`; on the second run also `fit_warnings = 0`, which the first run did not record |
| A4. The frozen split gives the same indices on every call | held | The pinned `SPLIT_SHA256` in `tests/test_run.py`, which the second run's `run.json` matches; a reviewer recomputed it in a separate clone. `test_the_frozen_split_is_the_same_on_every_call` alone could not fail in practice |
| A5. `l1_ratio=0.0` gives an L2 fit without an error | held for the error; the warning half was not tested by the author | The fit ran without an error. A test shows that `l1_ratio` reaches the fit (`l1_ratio = 1.0` with newton-cholesky raises "supports only 'l2'"). The registration's falsifier also includes a warning about `penalty`: the author did not check it; two reviewers found no warning of any kind and coefficients identical to `penalty='l2'` (reported by the reviewers). No test asserts that the penalty is L2 |

<!-- /generated -->
Every registered expectation occurred, and none of the registered contradictions did: the
tests, contracts and local CI passed, and the real unit gave one `ok` row with a clean code
version, `converged` 1, `n_iter` 7 and an AUC inside 0.97 to 1.00.

**Not shown:** any number of the end goal; the raw arm and the secondary configuration on
real data (they ran only in tests); correct fitting of the scaler on repeat 0, fold 0, where
leakage does not change the AUC.

## 6. Exploratory analyses

**Exploratory: review rounds; changed the method.** Two rounds of two passes each, by
subagents that did not write the code. Counts are rows of the findings tables in
`.claude/reviews/one-unit-2026-12-01.md` (same `awk` command as entry 01, with the row
pattern `^\| [A-Z]?[0-9]`).

| Round | Reviewed | CRITICAL | MAJOR | MINOR |
| --- | --- | --- | --- | --- |
| 1 | 8d4661a | 1 | 6 | 6 |
| 2 | 8d4661a..25341de and the evidence at f011fab | 0 | 3 (one latent) | 5 |

The CRITICAL finding: newton-cholesky can fall back to lbfgs and then report an `n_iter`
below `max_iter` although lbfgs stopped at its limit. With the real data as float32 this
marked 49 of 50 raw folds as converged; with float64 and the frozen values it happened in 0 of
100 (record, Result). The fixes in 25341de led to the first deviation in section 3. Ten open
items, O1 to O10, remain; O1 to O3 concern a run of many units.

**Exploratory: full-fold checks by reviewers; added information.** In round 2 a reviewer ran
all 2 × 2 × 50 units with an independent gradient check: every primary fit converged with
`n_iter` 7 to 9 and a largest gradient of 8.4e-5, below `tol` 1e-4, and the secondary raw arm
gave `n_iter` 100 with a ConvergenceWarning and `converged` 0 in 50 of 50 folds (record,
Result). In round 1 a reviewer also reported the per-arm mean AUCs over all 50 folds
with plain `cross_val_score`: raw 0.9912653180 and standardized 0.9947061633 (record, Result).
Step 4 used these values as its expected outcome, so it was not blind, and its ledger gives
the same means to within 4e-11 (`runs/20261201T212149Z-f81fdc73a334/comparison.json`; entry
04). The step-4 run gives the same AUC for this unit, 0.9846053062561415, at code version
f81fdc7 [run 20261201T212149Z-f81fdc73a334/primary/standardized/r0/f0].

**Exploratory: mutation runs; added information** (record, Result). At 8d4661a, 18 of 20
mutations made a test fail at first; at 25341de, 22 of 24 at first and 24 of 24 after two new
tests.

**Exploratory: float32 input; changed the method.** Round 1 found that X of dtype float32
moved the fold AUC by −0.0128; since 25341de, X must be float64 (record, Result).

## 7. Consequence for the plan

<!-- generated:consequence -->
> | Plan row | Proposal | Reason, from the analysis above |
> | --- | --- | --- |
> | 3 | keep | The ledger rows have the fields that the comparison needs: `config_id`, `unit_id`, `status`, `outcome.value`, `components.converged`, `code_version`, `frozen_hash`. |
> | new, before row 4 | A standard step that closes O1 to O4 and O7: `command` per row instead of a run-level equality; the duplicate check keyed on `(config_id, unit_id)` under a lock; the convergence capture made safe for parallel units or the parallelism declared as processes only; `reportable` only for the frozen file of the frozen folder; a frozen hash that covers `trial.yaml` alone, or row 6 before row 4 | Open items O1 to O4 and O7; O1 stops a CLI loop, and O2, O3, O7 can corrupt or block the full run. |
> | 4 | keep, after the step above; the full run calls `run_unit` for 2 arms × 2 configurations × 50 folds into one run folder, serially or in processes | One unit took 1.37 s, so 200 units take about 5 minutes, below the 30-minute limit of `.local/environment.json`; `run_unit` reloads the data for each unit, which is acceptable at this size. |
> | 3 | keep; the comparison refuses a NaN or negative margin (O6) and states how it treats rows of two frozen hashes (O7) | The frozen schema of this step accepts them. |
> | 6 | keep | The example endpoint is still in the registry (4 endpoints). |

<!-- /generated -->
| Proposal | Status | Where recorded |
| --- | --- | --- |
| Row 3: keep | done: step 3 is closed | `docs/plan/steps/03-compare.md` |
| A fix step before row 4 for O1 to O4 and O7 | declined by the user, 2026-12-01; row 4 instead runs all units serially in one process, with O1 to O3 as constraints | `PLAN.md`, Proposed steps |
| Row 4: keep, after the fix step | accepted in the changed form above; row 4 is open | `PLAN.md`, rows and Proposed steps |
| Row 3: refuse a NaN or negative margin, and state the treatment of two frozen hashes | done in step 3 | `03-compare.md`, design table and Result |
| Row 6: keep | open | `PLAN.md`, row 6 |

**Re-evaluation against the end goal: closer, with no evidence on the answer.** The fold AUC
that the end goal averages can now be computed from the frozen values, with a clean code
version and the data, split and frozen hashes, and two reviewers reproduced it with plain
scikit-learn. One fold of one arm says nothing about Δ. One unit took 1.37 s
[run 20261201T104724Z-8d4661a7d2dc/primary/standardized/r0/f0], so the 200 units of step 4 take about 200 × 1.37 s ≈ 4.6 minutes, below the
30-minute limit that the plan states for row 4.

## 8. Open questions

| Question | What would answer it |
| --- | --- |
| Does the full run of step 4 avoid O1 to O3 (a second unit in one folder, a duplicate unit, the thread-unsafe warning capture)? | The registration of row 4 and a check of its ledger: one row per `(config_id, unit_id)`, serial execution |
| Is the penalty L2, as A5 assumes? | A test that compares the coefficients with those of `penalty='l2'` and asserts that no warning is raised |
| Does `with_mean` have any effect on the scores? | A test on the coefficients or without the intercept, because the unpenalized intercept absorbs centring (record, Result) |
| Does a frozen file outside the frozen folder still yield `reportable: true` (O4)? | A test per case listed in O4 |
