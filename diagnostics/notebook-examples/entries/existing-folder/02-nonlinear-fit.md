# Notebook entry 02: Reader and nonlinear fit run from a CSV fixture to one ledger row, comparison stubbed

## Summary

The step asked whether a validated CSV reader and an unweighted nonlinear least-squares fit
of k(T) recover a known activation energy on synthetic fixtures, abstain where they must,
and write one ledger row. The first version met every registered check: Ea − 50.000 = 0.0
kJ/mol on the noise-free worked instance. Review then showed that it could return its start
value, which is the linear-fit Ea, so two amendments replaced the local search with a global
search over Ea that refines every grid basin. The verdict is confirmed. On the noisy fixture
the final fit matches an independent minimiser within 9.1e-8 kJ/mol and differs from the
linear fit by 0.0143 kJ/mol; `data/rates.csv` was not read, so the end goal is still open.

## 1. Header

<!-- generated:header -->
| Field | Value |
| --- | --- |
| End goal | A nonlinear least-squares fit of k(T) to data/rates.csv gives an activation energy within 1 kJ/mol of the linear fit of ln k against 1/T in fit_arrhenius.py. |
| Plan row | 2: Reader and nonlinear fit run from a CSV fixture to one ledger row, comparison stubbed |
| Step record | `docs/plan/steps/02-nonlinear-fit.md`, first committed in 9b3cf74 of 2026-12-01 |
| State | closed |
| Approved | Kunyang Sun, 2026-12-01; registration hash `3f2ff83443414e8d` |
| Accepted | Kunyang Sun, 2026-12-01 |
| Code version | `c2c6c00`, the commit that closed the record |
| Data named in the record | `data/rates.csv`, SHA-256 `d482cab520666d86…` |
| Verdict | `confirmed` |
<!-- /generated -->
## 2. Question and expectation

<!-- generated:question -->
The full registration (investigation, assumptions and expectation) is in `docs/plan/steps/02-nonlinear-fit.md`, locked under hash `3f2ff83443414e8d`. Its expected outcome and the meaning of each outcome are quoted here word for word.

**Expected outcome**

> | Check | Expected |
> | --- | --- |
> | Worked instance, 21 noise-free rows | \|Ea − 50.000\| ≤ 1e-6 kJ/mol; `ln_A` within 1e-6 of ln(1.0e9) = 20.723266 |
> | Smallest valid case, 3 noise-free rows (280, 330, 380 K) | \|Ea − 50.000\| ≤ 1e-6 kJ/mol |
> | Large case, 100 000 noise-free rows from 280 to 380 K | \|Ea − 50.000\| ≤ 1e-6 kJ/mol |
> | Row order reversed and shuffled (seed 1) | Ea equal to the unshuffled Ea within 1e-6 kJ/mol |
> | Two start values, noise-free and noisy fixture | equal Ea within 1e-6 kJ/mol; no abstention |
> | Noisy fixture | a value, not an abstention; Ea within 5 kJ/mol of 50 (a loose check that the fixture is Arrhenius-shaped, not a test of accuracy) |
> | Non-convergence (a `curve_fit` that raises `RuntimeError`, one that warns `OptimizeWarning`, one that returns a non-finite covariance) | abstention, `value` None, the reason holds "did not converge" or "covariance" |
> | Battery: the 7 file cases of `tests/battery.py`, header-only file, 1 row, 2 rows, duplicate T, text in a number, NaN and inf in T and in k, T = 0, T < 0, k = 0, k < 0, an extra column, a wrong header (`k_per_min`), a row with 1 field | each raises `RatesFormatError` with a reason that states the problem; none returns a number |
> | Frozen file absent, or without `R_J_per_mol_K`, or with a value that is not a positive number | raises `FrozenConfigError` |
> | Ledger | one row, readable by `Ledger.read`, with the value of the fit, `unit_id` = SHA-256 of the file, a `code_version` and a `frozen_hash` |
> | `route.py --have rates_csv` | lists `fits.nonlinear` as callable; `fits.nonlinear_to_ledger` needs `ledger_path` |
> | Local CI on the branch | exit 0; 14 pass, 0 FAIL, 4 skipped |
> | Local CI on the break commit | exit 1; only `Tests, CI-safe subset` and `Adversarial battery` fail, each only on the non-convergence cases |
> | Local CI after the revert | exit 0 |
>
> Reason for the main expectation: on noise-free data the sum of squares has an exact zero at
> the generating parameters, and Levenberg–Marquardt converges quadratically near a
> zero-residual minimum.


**What each outcome will mean**

> | Outcome | What it means | Consequence for the plan |
> | --- | --- | --- |
> | As expected | The nonlinear fit recovers a known Ea, does not depend on the start or the row order on these fixtures, and refuses or abstains on every battery case. It can be run on `data/rates.csv` in step 4. | Step 3 is registered next. |
> | Contrary to the expectation | (a) The worked instance misses 1e-6 kJ/mol: the solver settings or the parameterization are not adequate. (b) Two starts disagree, or a start abstains: the single run of step 4 could depend on the start. (c) The noisy fixture abstains: the fit could abstain on `data/rates.csv`, and the end goal would then be false by abstention. (d) A battery case returns a number. | (a), (d): fixed in this step, and the attempt is recorded. (b), (c): recorded as an attempt; a multi-start rule or another parameterization is proposed under **Proposed steps** before step 4, and step 4 is not registered until a person decides. |
> | Undecided | A test fails for a reason of the environment, or the local CI does not run. | The attempt is recorded as `inconclusive`, and the user is asked. Step 3 does not start. |

<!-- /generated -->
## 3. Method as run

The machine and the CI workflow are those of step 1: macOS 27.2.1 arm64, uv 0.13.8, Python
3.13.18 in the project environment, `ci.yml` blob `477402ce…` (`runs/ci-local/9b3cf74.log`).
No scheduler was used, so there are no job scripts.

Every fit ran on synthetic fixtures that the tests write into a temporary folder; no fit
read `data/rates.csv`, which the header lists because the record refers to it. The worked
instance and the noisy fixture (seed 20261201) are defined in the registration. R =
8.314462618 J/(mol K) comes from `docs/plan/frozen/fits.yaml` (`git show
main:docs/plan/frozen/fits.yaml`). `runs/` holds no ledger row, so the `frozen_hash` of the
runs is `not-verified`.

The commands, in the order of the run table in section 4 (step record, Result):

```bash
# On 9b3cf74; the record does not state the order of these two commands
uv run python contracts/route.py --have rates_csv
uv run pytest tests/test_fits.py              # again on 6b0bc04 and 4808129
# On each code version, its break commit and its revert
uv run --frozen python tools/ci_local.py > runs/ci-local/<commit>.log 2>&1
# Fixture measurements, rebuilt: the record states the untracked scripts but not the
# command line
uv run python .scratchpad/measure_fits.py     # first version
uv run python .scratchpad/measure_fits2.py    # second version
```

The record also reports `contracts/build.py --check`, `selftest.py` and mypy, without their
command lines.

- **Deviation:** first amendment, committed with its code in `6b0bc04` (`git show --stat
  6b0bc04`). With k_ref eliminated in closed form, the sum of squares is searched over Ea on
  a grid from −1000 to 1000 kJ/mol in steps of 1 kJ/mol. The best grid point is refined and
  polished by `curve_fit` (`lm`, `xtol = ftol = 1e-12`). The input `start` was removed, so
  the registered two-start checks no longer apply. Reason: review round 1 found that
  `curve_fit` can stop at its start, which equals the linear Ea.
- **Deviation:** second amendment, committed alone in `85d94d6` before its code in
  `4808129`. Every grid basin is refined, the lowest is polished, and `gtol = 1e-12` is
  added. Reason: round 2 found a file with two basins of almost equal depth, on which the
  fit returned the higher minimum.
- **Deviation:** the test tolerance of `assert_least_squares` was changed after the 6-row
  and 280 K results were known: first with a factor of 50, then, in the second amendment, to
  max(1e-6, 10 · SE · √(dof · ε)). The factor 10 has no derivation (open item O5).
- **Deviation:** `record_nonlinear_fit` is in a new module `records.py`, because
  `contracts/build.py` collects one contract per module, and `pyproject.toml` gained a mypy
  override for `scipy`. No value depends on either.

The third amendment, committed after the acceptance in `cc6531d`, only adds the open items
O11 to O14, so it is not a deviation (section 6).

## 4. Results

The fixture numbers come from the step record, which measured them with the untracked
scripts of section 3; they were not re-run for this entry.

Registered checks on the first version, `9b3cf74` (step record, Result):

| Check | Measured | Registered tolerance |
| --- | --- | --- |
| Worked instance, 21 noise-free rows | Ea − 50.000 = 0.0 kJ/mol after 4 function evaluations | 1e-6 kJ/mol |
| 3 rows / 100 000 rows, noise-free | Ea − 50.000 = 7.1e-15 / 0.0 kJ/mol | 1e-6 kJ/mol |
| Noisy fixture | Ea = 50.393450 kJ/mol, Ea_se = 0.618 kJ/mol | a value within 5 kJ/mol of 50 |
| Rows reversed / shuffled, noisy fixture | difference 6.6e-8 / 0.0 kJ/mol | 1e-6 kJ/mol |
| Two starts, noise-free / noisy | largest difference 0.0 / 1.8e-7 kJ/mol | 1e-6 kJ/mol |
| Non-convergence, 4 replaced `curve_fit` calls | 4 of 4 abstained with the expected reason | abstention |
| Battery: 7 file cases and 19 row cases / frozen file: 7 cases | 26 of 26 raised `RatesFormatError` / 7 of 7 raised `FrozenConfigError` | a raise |
| `route.py --have rates_csv` | "Callable (1 of 3): fits.nonlinear" | lists `fits.nonlinear` |

Tests (`uv run pytest tests/test_fits.py`, step record): 54 of 54 passed on `9b3cf74`, 73 of
73 on `6b0bc04`, and 83 of 83 on `4808129`.

Values of the second version against the reference of the tests (a scan in steps of 0.05
kJ/mol with golden-section refinement) and against the closed-form linear Ea. The record
states that `4808129` left the values of rows 2 to 5 unchanged and adds row 6 (step record,
Result):

| Fixture | Ea (kJ/mol) | Ea_se (kJ/mol) | Ea − reference | Ea − linear Ea |
| --- | --- | --- | --- | --- |
| Worked instance | 50.000000 | 2.1e-14 | 2.1e-14 | 0.0000 |
| Noisy fixture | 50.393450 | 0.618 | 9.1e-8 | 0.0143 |
| 6-row set of review 1 | 236.430693 | 65.6 | 7.3e-6 | 106.85 |
| 4-row set of review 1 | 87.698611 | 45.4 | 5.3e-7 | 62.59 |
| Noisy fixture, k at 330 K × 1e10 | 1.358001 | 30.4 | −5.1e-7 | −51.96 |
| Two-basin file of review 2, final version only | 23.780040 | 11.8 | 8.5e-8 from the exact reference | −63.41 (23.780040 − 87.1927, the linear Ea of this file) |

Run history of the local CI. Counts and exit codes: `grep -E '^([0-9]+ pass|exit code)'
runs/ci-local/<commit>.log`. Failed cases: `grep '^FAILED'` on the same log. Sums of step
times: the `awk` command of entry 01.

| Commit | Content | Exit code | pass / FAIL / skipped | Failed steps and cases | Sum of step times (s) |
| --- | --- | --- | --- | --- | --- |
| `9b3cf74` | first version | 0 | 14 / 0 / 4 | none | 54.1 |
| `63565f4` | break: start value returned on `RuntimeError` | 1 | 12 / 2 / 4 | `Tests, CI-safe subset`: `test_non_convergence_abstains_with_a_reason[_raises-did not converge]` ("assert 49.99999999999998 is None") and `test_record_writes_an_abstention_as_a_failed_row`; `Adversarial battery`: the first of the two | 55.4 |
| `544a45d` | revert | 0 | 14 / 0 / 4 | none | 54.4 |
| `6b0bc04` | global search | 0 | 14 / 0 / 4 | none | 58.1 |
| `397ffde` | break: linear Ea returned | 1 | 12 / 2 / 4 | `Tests, CI-safe subset`: 6 cases, among them "assert 0.014264220294023744 <= 1e-06" on the noisy fixture; `Adversarial battery`: the 2 outlier cases | 58.4 |
| `0687047` | revert | 0 | 14 / 0 / 4 | none | 59.3 |
| `4808129` | every basin refined | 0 | 14 / 0 / 4 | none | 60.9 |
| `510b4e6` | break: only the best grid point refined | 1 | 13 / 1 / 4 | `Tests, CI-safe subset` only: 2 two-basin cases, one returning 97.45823180867852 kJ/mol | 59.4 |
| `cee7cc0` | revert | 0 | 14 / 0 / 4 | none | 59.8 |

Each revert restored its version's tree (`git diff --quiet` exits 0 for
`9b3cf74`/`544a45d`, `6b0bc04`/`0687047`, `4808129`/`cee7cc0`). In these runs the
append-only check compared 3 earlier attempt lines with `main`, and the lock check compared
1 step record (step record, Result).

## 5. Analysis

<!-- generated:verdict -->
Verdict: **confirmed** (from the step record).

The state of each assumption, as the record's analysis gives it:

| Assumption | State | Observation |
| --- | --- | --- |
| A1, worked instance within 1e-6 | held, weakly tested | 0.0 kJ/mol; but the closed-form start already equalled the answer (4 evaluations), so the solver was exercised only by the two-start and noisy tests |
| A2, two starts agree | held as worded, for the first version | 1.8e-7 kJ/mol on the noisy fixture; the evidence review swept 198 starts without a difference above 1e-6. Not tested for the final version: it has no start, and the test of two grid steps that replaced it cannot fail (grid steps 50 and 200 kJ/mol passed it) |
| A3, the noisy fixture converges | held | a value in every version (50.393450 kJ/mol) |
| A4, provenance in the CI worktree | held | the ledger tests passed in every local CI run |
| A5, local CI below 5 minutes | held | the longest sum of step times was 60.9 s |
| A6, the break is caught only by non-convergence tests | held | `63565f4`: 2 cases in `Tests, CI-safe subset`, 1 in `Adversarial battery`, all on the non-convergence path |

<!-- /generated -->
Every check of the expected-outcome table was observed on the first version. Its meaning,
that the fit can be run on `data/rates.csv` in step 4, did not hold for that version, and it
rests on the final version, which the user accepted with the record on 2026-12-01.

Two assumptions need more than the table says. For A4, one ledger test did fail in a local
CI run: on `63565f4` it failed on the row status ("assert 'ok' == 'failed'"), because of
the break. No log contains `ProvenanceError` (`grep -l ProvenanceError runs/ci-local/*.log`
prints nothing), so A4 held. For A2, the weak grid-step test is open item O4.

Differences from the amendments (step record, Analysis): the 6-row set is 7.3e-6 kJ/mol from
the reference, above the expected 1e-6, which double precision cannot resolve there (about
2e-6 kJ/mol). The two-basin value is 4.0e-5 from 23.7800, above the expected 1e-5, because
that reference was rounded. The break `510b4e6` failed one test step, where two were
expected.

What the result does not show:

- The Ea of `data/rates.csv`.
- That the search always finds the global minimum: a minimum narrower than 1 kJ/mol, or one
  outside the 50 lowest grid basins, can be missed.
- That the unweighted fit is a good estimator under the noise model of D7.
- The effect of `gtol` on the status-8 data set of review 2, which was not available
  (`not-verified`).

## 6. Exploratory analyses

- Exploratory: three rounds of independent review (`.claude/reviews/fits-2026-12-01.md`).
  Rounds 1 and 2 changed the method through the two amendments (section 3).

  | Round | Code | Main findings |
  | --- | --- | --- |
  | 1 | `544a45d` | CRITICAL: with k at 330 K × 1e10 the fit returned its start, 53.322007 kJ/mol, equal to the linear Ea within 7e-15; this happened in 61 of 2 973 heavy-tailed random data sets and 0 of 2 000 log-normal ones. A 6-row set returned 162.52 kJ/mol; the global minimum is 236.43. 17 of 29 and 7 of 12 mutants survived |
  | 2 | `0687047` | 1 128 of 1 200 random data sets agreed with an independent reference. MAJOR: a two-basin file returned 97.4582 kJ/mol; the global minimum is 23.7800 |
  | 3 | `cee7cc0` | evidence: the two-basin value missed 1e-5 kJ/mol; the factor 10 has no derivation. Correctness: no CRITICAL or MAJOR finding; 785 synthetic files gave 0 abstentions and Ea within 8.2e-6 kJ/mol of a reference (third amendment) |

- Exploratory: the third amendment records the MINOR findings O11 to O14 of the round-3
  correctness pass, among them O12: the row `"300"5,1.0` is read as T = 3005 K without an
  error. It only added information.
- Exploratory: the nonlinear and linear Ea differ by 0.0143 kJ/mol on the noisy fixture
  (`runs/ci-local/397ffde.log`: 0.014264220294023744). The first amendment required only
  that the difference exceed 0.005 kJ/mol. Its size is the only estimate of the step 4
  difference under D7, and it comes from one seed. It only added information.
- Exploratory: an outlier case with k at 280 K × 1e3 gave Ea = −861.360765 kJ/mol, Ea_se =
  9 767 kJ/mol, 6.5e-4 kJ/mol from the reference (step record). The record labels it
  exploratory; it became a test of the second version.
- Exploratory: with R doubled in a temporary frozen file, the fit returned Ea doubled within
  2e-6 kJ/mol (step record). It only added information.
- Exploratory: the local CI also ran on the closing commit `c2c6c00` (exit 0, 14 / 0 / 4,
  60.3 s; `runs/ci-local/c2c6c00.log`) and on the merge `fbc386a` with `--event push` (exit
  0, 13 / 0 / 5, 59.9 s; `runs/ci-local/fbc386a-push.log`). Under `push`, the three base
  comparisons are skipped. The record does not refer to these runs. They only added
  information.

## 7. Consequence for the plan

<!-- generated:consequence -->
> | Plan row | Proposal | Reason, from the analysis above |
> | --- | --- | --- |
> | 2 | close; change its "Tests" text from "two different start values" to "the value on a noisy fixture against an independent minimiser, and the global minimum on the review's data sets" | The final version has no start value; A2 is not tested for it |
> | 3 | keep; the linear endpoint returns the same component keys where they apply (`Ea_se_kJ_per_mol`, `ln_A`, `ln_A_se`, `T_ref_K`, `n`, `dof`, `R_J_per_mol_K`) and its tests check a noisy fixture against an independent value | Rule 4.1; the main lesson of this step: a worked instance on noise-free data cannot tell two estimators apart |
> | 4 | keep; its registration states the expected difference from a simulation of the noise model of D7 at the temperatures of the data, and records `n_basins` and `Ea_se_kJ_per_mol` of the nonlinear fit | Exploratory: on one synthetic fixture with this noise model and these temperatures (seed 20261201), the two estimators differed by 0.0143 kJ/mol. One seed is not a distribution |
> | new, any time | harden `fits.nonlinear` against the open items O1–O10 | Not required for the end goal; none of them changes a value on the fixtures |
>
> The proposals are under **Proposed steps** in `PLAN.md`. The plan rows are not changed by
> this step.

<!-- /generated -->
Status of the proposals, read from `PLAN.md` on `main` and `python3 tools/step_record.py
status` on 2026-12-01:

| Proposal | Status | Where it is recorded |
| --- | --- | --- |
| Row 2: close | accepted | the status tool reports record 02 as closed; row 2 of `PLAN.md` is closed |
| Row 2: change the Tests text from "two different start values" | proposed | Proposed steps in `PLAN.md`; row 2 still holds the old text |
| Row 3: same component keys, and a test against an independent value on a noisy fixture | proposed | Proposed steps in `PLAN.md`; no decision recorded on `main` |
| Row 4: expected difference from a simulation of D7; record `n_basins` and `Ea_se` | proposed | Proposed steps in `PLAN.md`; step 4 has no record yet |
| New: harden `fits.nonlinear` against O1 to O14 | proposed | Proposed steps in `PLAN.md` |

Re-evaluation against the end goal: **closer**. One of the two numbers of the goal now has
an endpoint with a contract, tests that can tell it from the linear fit, and a ledger
writer. The defect that would have made the step 4 difference 0 by construction was found
and removed. The goal itself is still open, because no fit read `data/rates.csv`. The one
estimate of the difference, 0.0143 kJ/mol, is far below the tolerance of 1.0 kJ/mol, but it
is exploratory and comes from one seed. For step 4, a missed narrow minimum and the
quoting defect O12 remain possible.

## 8. Open questions

| Question | What would answer it |
| --- | --- |
| How large is the difference between the two Ea estimates under D7 at the temperatures of `data/rates.csv`, as a distribution over seeds? | A simulation over many seeds before the step 4 registration, as proposed for row 4 (`memory/PROJECT.md`, Open questions) |
| Does the grid search miss a minimum on `data/rates.csv`? | In step 4, the recorded `n_basins` and a comparison with a dense independent scan of the profile on the same file |
| Is the tolerance factor 10 justified (O5)? | A derivation from ΔSSE/SSE = ΔEa² / (dof · SE²), or the distribution of the factor that random in-domain data sets need |
| Does `gtol = 1e-12` remove the false abstention on MINPACK status 8? | The data set `s2_241` of review 2, run through the final version |
| Can the reader misread a value of `data/rates.csv` through non-standard quoting (O12)? | A strict CSV reader with a battery case for `"300"5`, or a check in step 4 that the file holds no quote character |
| Does the final version depend on its grid step? | A grid-step test that can fail, for example with a minimum narrower than the coarse grid (O4) |
