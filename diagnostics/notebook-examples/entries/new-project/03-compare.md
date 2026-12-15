# Notebook entry 03: The comparison endpoint turns ledger rows into per-arm mean fold AUC, the difference, the corrected 95% interval and the verdict against the frozen margin, and abstains on an incomplete or unpaired ledger.

## Summary

Step 3 asked whether the comparison endpoint turns ledger rows into the per-arm mean fold
AUC, Δ, the corrected 95% interval and the verdict against the frozen margin. It also asked
whether the endpoint abstains on an incomplete, unpaired or mixed ledger. The step used
fixtures only. `compare.py` and its tests
were written, the strict frozen model moved to a new module, and two independent review rounds
led to one set of fixes. The verdict is contradicted: a test of step 2 failed after the move,
which the registration lists as a contradiction, and the registered definition of Δ was
changed. The registered arithmetic held: the worked instance gave Δ 0.02 and the interval
[−0.0090516, 0.0490516] within 1e-7. The end goal is closer in the plan, because its number
can now be computed from a ledger, but no real-data number exists until step 4.

## 1. Header

<!-- generated:header -->
| Field | Value |
| --- | --- |
| End goal | On the scikit-learn breast-cancer dataset, logistic regression on standardized features reaches a mean 5-fold cross-validated ROC AUC at least 0.01 higher than the same model on raw features. |
| Plan row | 3: The comparison endpoint turns ledger rows into per-arm mean fold AUC, Δ, the corrected 95% interval and the verdict against the frozen margin, and abstains on an incomplete or unpaired ledger. |
| Step record | `docs/plan/steps/03-compare.md`, first committed in 6158c63 of 2026-12-01 |
| State | closed |
| Approved | Kunyang Sun, 2026-12-01; registration hash `c472b533ebca804d` |
| Accepted | Kunyang Sun, 2026-12-01 |
| Code version | `b4b8538`, the commit that closed the record |
| Data named in the record | none |
| Verdict | `contradicted` |
<!-- /generated -->
## 2. Question and expectation

<!-- generated:question -->
The full registration (investigation, assumptions and expectation) is in `docs/plan/steps/03-compare.md`, locked under hash `c472b533ebca804d`. Its expected outcome and the meaning of each outcome are quoted here word for word.

**Expected outcome**

> - `uv run pytest tests/test_compare.py` passes. The worked instance gives Δ = 0.02, the
>   interval [−0.0090516, 0.0490516] within 1e-7, the arm means 0.93 and 0.95, per-repeat Δ
>   0.015 and 0.025, 2 of 2 repeats, verdict true. Each battery case of the plan row raises
>   `ComparisonError` or gives verdict undecided with a reason, as the design table states.
> - A boundary case with Δ exactly 0.01 in float64 gives verdict true, and one with
>   Δ = 0.0099 gives false.
> - The tests of step 2 still pass after the move of the frozen model; `build.py --check`,
>   `selftest.py`, `lint-imports` and `bash tools/ci_local.sh` pass.
>
> Reason: the comparison is arithmetic on a fixed table, and the battery cases are designed
> inputs.
>
> What would contradict it: a worked-instance value outside 1e-7, a battery case that returns a
> Δ or a verdict true or false, or a failing test of step 2.


**What each outcome will mean**

> | Outcome | What it means | Consequence for the plan |
> | --- | --- | --- |
> | As expected | The number of the end goal can be computed from a ledger, and an incomplete or mixed ledger cannot produce one. | Row 4 runs the 200 units serially into one run folder and calls the command; its registration states the expected Δ. |
> | Contrary to the expectation | The arithmetic, the pairing or the refusal of a bad ledger is wrong (or A1 to A3 is false). | Fixed inside this step; row 4 does not start until the battery passes. |
> | Undecided | A test cannot run for a reason outside the code (the environment, the package index). | Recorded as an attempt; repeated once; reported if it repeats. |

<!-- /generated -->
## 3. Method as run

**Machine and parameters.** The user's Mac, Python 3.12.16 (`venv_python` in
`runs/ci_local/2026-12-01/step3.log`), scipy 1.18.1. The frozen values that the command reads
come from `docs/plan/frozen/trial.yaml`: `margin_roc_auc: 0.01`, and k = 5 splits × r = 10
repeats, so 50 pairs per configuration. The worked instance uses k = 2, r = 2 and margin 0.01.
There were no jobs and no real run of the step itself.

**Commands (rebuilt).** No file records the command lines; they are rebuilt from the
registration ("What is run") and the Result.

```bash
# rebuilt from the record
uv run pytest tests/test_compare.py                        # 36 tests at 6158c63
uv run pytest tests/test_data.py tests/test_cv_auc.py tests/test_run.py   # step 2 tests after the move
uv run python contracts/build.py --check && uv run python contracts/selftest.py
uv run lint-imports
bash tools/ci_local.sh                                     # on 6158c63
# review round 1, fixes committed as 37cb237
uv run pytest tests/test_compare.py                        # 61 tests
bash tools/ci_local.sh                                     # on 37cb237, then b4b8538
```

**Deviation:** Δ is the difference of the arm means since 37cb237; the registration defines
it as the mean of the paired differences d. In float64 the two differ in the last bits, and at
an exact decimal tie they can give opposite verdicts; d is still used for the variance and the
interval (Amendments 1).

**Deviation:** `test_cv_auc.py::test_module_imports_alone` of step 2 failed after the move of
the frozen model to `src/scaling_trial/trial.py`, and its list of allowed modules was extended
(record, Result; A3).

**Deviation:** since 37cb237 `compare_rows` takes a sixth argument, `require_convergence`,
and refuses more kinds of ledger (Amendments 3). It now refuses rows of more than one run, a
`row_id` that does not match its unit, a repeated `call_index`, a code version that is not a
commit, a frozen hash that is not a SHA-256, and implausible fold sizes.

**Deviation:** the contract and the body of `compare.py` were written in one pass, not with a
stub body first (record, Result).

**Deviation:** the registration states "Fixtures only; no real run in this step". One test
builds a real ledger of one repeat, 20 units through `run_unit`, and runs the command on it;
the test asserts no Δ value (record, Result).

**Deviation:** the registered boundary "Δ exactly 0.01 gives true" was not run as written by
the author; the test uses 0.51 − 0.50, and a reviewer ran the literal case (record, Result).

## 4. Results

This step has no ledger rows; every number below comes from the step record (Result), which
reports the output of `uv run pytest tests/test_compare.py` (saved in the untracked
`.scratchpad/s3-tests.txt`), or from the CI logs under `runs/ci_local/2026-12-01/`.

**Worked instance** (`test_worked_instance`):

| Quantity | Registered | Observed |
| --- | --- | --- |
| Δ | 0.02 | 0.02 (the code gives 0.02000000000000013, Analysis) |
| Interval | [−0.0090516, 0.0490516] | [−0.0090516, 0.0490516] |
| Corrected sd, factor, t | 0.0091287, 1.25, 3.182446 | 0.0091287, 1.25, 3.182446 |
| Arm means (raw, standardized) | 0.93, 0.95 | 0.93, 0.95 |
| Per-repeat Δ; repeats with Δ ≥ margin | 0.015, 0.025; 2 of 2 | 0.015, 0.025; 2 of 2 |
| Verdict | true | true |

**Boundaries and battery.** 0.51 − 0.50 = 0.010000000000000009 gave true, 0.5099 − 0.50 gave
false, and an exact tie at margin 0.25 gave true. 14 ledger cases raised `ComparisonError`
with their reason; a rejected and a failed fixture unit each gave undecided with no Δ; 4
invalid margins and 2 invalid splits raised `ValueError`. The command wrote `comparison.json`
for a fixture ledger of 200 rows, and exited 2 without a file for rows of another frozen hash.

**Code versions and checks.** CI times are the "steps passed … in N s" line of each log; the
logs have no `exit=` line, so exit codes are `not-verified`.

| Commit | Time | Change | `test_compare.py` | Mutations killed | Local CI |
| --- | --- | --- | --- | --- | --- |
| 6158c63 | 12-01 12:20 | `compare.py`, `trial.py`, tests | 36 of 36 | 21 of 24 at first, then all | PASS, 14/16, 118 s (`step3.log`) |
| 37cb237 | 12-01 12:57 | fixes of review round 1 | 61 of 61 | 34 of 38 at first, then 37 of 38 | PASS, 14/16, 119 s (`step3-r1.log`) |
| b4b8538 | 12-01 13:11 | record closed | — | — | PASS, 14/16, 113 s (`step3-final.log`) |
| f513463 | 12-01 13:13 | merged into `main` | — | — | PASS, push, 13/16, 111 s (`main-push-step3.log`) |

After the move and the edit of one test, the tests of step 2 passed, 134 of 134.
`lint-imports` kept 4 contracts, and a deliberate import of `cv_auc` in `compare.py` broke
one. The contracts held 6 endpoints with 0 self-test failures.

**Failed runs.** Besides the step-2 test, two first failures were defects of the tests: a
fixture of 200 rows asserted 400, and mypy required a type for the battery table.

## 5. Analysis

<!-- generated:verdict -->
Verdict: **contradicted** (from the step record).

The state of each assumption, as the record's analysis gives it:

| Assumption | State | Observation |
| --- | --- | --- |
| A1. `t.ppf(0.975, 3)` equals 3.182446 | held | Observed before the work (3.1824463052837078), and asserted within 5e-7 by `test_worked_instance` |
| A2. Rows of `run_unit` hold `n_train`, `n_test`, `converged` for status `ok` or `rejected` | held for `ok` (tested); for `rejected` by reading the code only | `test_command_on_a_real_ledger_of_one_repeat`: 20 rows, all `ok`. A `failed` row holds none of them, which A2 did not cover and which causes C1 |
| A3. The frozen model moves without breaking the tests of step 2 | did not hold | One test failed on its list of allowed modules; the list was extended. No behaviour of step 2 changed |

<!-- /generated -->
The registration lists "a failing test of step 2" as a contradiction, and one failed after
the move of the frozen model. The registered values of the worked instance and the battery
held, and no reviewer found a mixed, incomplete or non-ok ledger that produced a Δ or a
verdict true or false.

**Not shown:** the comparison of the real 200 units (row 4); the coverage of the approximate
interval (P17); a real failed unit, which gives `abstained` instead of `undecided` (C1).

## 6. Exploratory analyses

**Exploratory: review rounds; changed the method.** Two rounds of two passes each. Counts are
rows of the findings tables in `.claude/reviews/compare-2026-12-01.md`, by severity.

| Round | Reviewed | CRITICAL | MAJOR | MINOR |
| --- | --- | --- | --- | --- |
| 1 | 6158c63 | 0 | 4 | 1 |
| 2 | 6158c63..37cb237 and the evidence at 37cb237 | 0 | 5 | 1 |

Round 1 led to 37cb237 and to the deviations on Δ and on the refusals. It found that the
command wrote a verdict under any frozen file, that rows of several runs were combined, and
that a median in place of the mean passed every test. At an exact decimal tie, mean(d) and the
difference of the means gave opposite verdicts in 35,588 of 200,000 simulated ties; round 2
found 8,584 of 20,000 over 50 folds (record, Result). Round 2 found a regression of 37cb237:
a real `failed` row carries no components, so the configuration abstains instead of giving
undecided (C1). It also found that the surviving mutation "unit duplicates" is not equivalent
(C2) and that `reportable` has no test of its own (C3).

**Exploratory: real-data runs by reviewers; added information.** In round 1 a reviewer ran
the command on a copy of the frozen file with `n_repeats: 1` and margin 0.0001 over 5 pairs of
real data, and the command wrote "true" at Δ 0.0042 (record, Result). In round 2 a reviewer
ran a full 200-row real ledger in a clone and found `reportable: true`. The record does not
report the Δ or the verdict of that full run, so that step 4 could register its expectation
first; step 4 later reported Δ 0.00344 for the primary configuration (entry 04).

**Exploratory: factor of the interval; added information.** The factor uses the mean of the
per-fold n_test/n_train, as registered, where P7 uses the first split: 0.2700010 against
0.2705495 on the frozen split, 0.10% of the half-width (Amendments 2).

**Exploratory: a documentation error in a test; added information.** The docstring of the
skewed test gives the half-width as 0.1779036; the correct value is 0.1779042, and a
tolerance of 1e-6 hides the difference (C6).

## 7. Consequence for the plan

<!-- generated:consequence -->
> | Plan row | Proposal | Reason, from the analysis above |
> | --- | --- | --- |
> | 4 | keep: run the 200 units through `run_unit` serially in one process into one new run folder, then `uv run python -m scaling_trial.compare runs/<run>/ledger.jsonl`; the registration of row 4 states C1 (a failed unit gives `abstained`, not `undecided`) and C4 as constraints, and checks `reportable` by hand (C3) | The command and the refusals work on fixtures and on a real ledger of one repeat; a reviewer's full run in a clone gave `reportable: true`. |
> | 6 | keep after row 4 | The comparison refuses rows of two frozen hashes, so row 6 must not run in the middle of row 4; after row 4 it does not affect the recorded comparison. |

<!-- /generated -->
| Proposal | Status | Where recorded |
| --- | --- | --- |
| Row 4: run the 200 units serially through `run_unit` into one run folder, with C1, C3 and C4 as constraints | proposed; row 4 is open | `PLAN.md`, Proposed steps and row 4 |
| Row 6: keep, after row 4 | open | `PLAN.md`, row 6 |

**Re-evaluation against the end goal: closer, with no evidence on the answer.** The number
that decides the end goal can now be computed from a ledger, with the corrected interval and
refusals of mixed, incomplete and unpaired ledgers, and two reviewers reproduced the
arithmetic. No real-data Δ is part of this step; step 4 computed it with this code (entry 04). Two limits reach step 4: a failed primary
unit gives `abstained` instead of `undecided` (C1), and at an exact decimal tie with the
margin the two definitions of Δ can disagree.

## 8. Open questions

| Question | What would answer it |
| --- | --- |
| Does the corrected interval cover at about 95% on data of this size? | A simulation of coverage, as P17 describes; the step tests only the arithmetic |
| Does the Δ of step 4 lie so close to 0.01 that the two definitions of Δ could disagree? | Answered by step 4: Δ = 0.00344 lies 0.01 − 0.00344 = 0.00656 below the margin, far beyond float64 differences (`runs/20261201T212149Z-f81fdc73a334/comparison.json`) |
| Does a real failed unit occur in step 4, and does C1 then hide its reason? | Answered by step 4: 200 of 200 rows have status `ok`, so C1 did not arise (`runs/20261201T212149Z-f81fdc73a334/ledger.jsonl`) |
| Is `reportable` correct for each of its three conditions (C3)? | One test per condition |
