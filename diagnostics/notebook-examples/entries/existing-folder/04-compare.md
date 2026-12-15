# Notebook entry 04: Both fits run on data/rates.csv and the difference is recorded against the tolerance

## Summary

The step tested the end goal: after a pre-registered simulation of the expected spread, it
fitted `data/rates.csv` with the unweighted nonlinear least-squares fit of k(T) (decision D1)
and with the linear fit of ln k on 1/T. The nonlinear fit gave Ea = 49.593 kJ/mol and the
linear fit 51.827 kJ/mol, so ΔEa = −2.234 kJ/mol exceeds the tolerance of 1.0 kJ/mol. The
verdict is therefore **contradicted**, which means that the end goal does not hold
[run 2de301cf60d4496fbd83bcb77214f38c]. This ΔEa lies inside the simulated 2.5 %–97.5 % band
of −3.300 to 3.466 kJ/mol (standard deviation 1.771 kJ/mol), and under the noise model of D7
the goal fails for about 58 % of such data sets. The verdict depends on D1: with relative
weights, an independent review computed ΔEa = −0.015 or +0.005 kJ/mol, and the goal would
then hold. The user confirmed D1 and kept the end goal as written.

## 1. Header

<!-- generated:header -->
| Field | Value |
| --- | --- |
| End goal | A nonlinear least-squares fit of k(T) to data/rates.csv gives an activation energy within 1 kJ/mol of the linear fit of ln k against 1/T in fit_arrhenius.py. |
| Plan row | 4: Both fits run on `data/rates.csv` and the difference is recorded against the tolerance |
| Step record | `docs/plan/steps/04-compare.md`, first committed in 2622086 of 2026-12-01 |
| State | closed |
| Approved | Kunyang Sun, 2026-12-01; registration hash `90eae24668412a59` |
| Accepted | Kunyang Sun, 2026-12-01 |
| Code version | `7c74d47`, the commit that closed the record |
| Data named in the record | `data/rates.csv`, SHA-256 `d482cab520666d86…` |
| Verdict | `contradicted` |
<!-- /generated -->
## 2. Question and expectation

<!-- generated:question -->
The full registration (investigation, assumptions and expectation) is in `docs/plan/steps/04-compare.md`, locked under hash `90eae24668412a59`. Its expected outcome and the meaning of each outcome are quoted here word for word.

**Expected outcome**

> **Phase A** (`results/simulation.json`, committed before phase B):
>
> | Quantity | Expected |
> | --- | --- |
> | Standard deviation of ΔEa | 0.25 to 0.90 kJ/mol (A2: about 0.50) |
> | Mean of ΔEa | between −0.15 and 0.15 kJ/mol (A3) |
> | Fraction with \|ΔEa\| > 1 kJ/mol | 1 % to 20 % (about 5 % for a normal distribution with a standard deviation of 0.50) |
> | Abstentions of the nonlinear fit | at most 20 of 2000 (A5) |
> | Second run (Ea = 50, A = 1e9): standard deviation | within 20 % of the first (A4) |
>
> **Phase B** (`data/rates.csv`):
>
> | Quantity | Expected |
> | --- | --- |
> | The end goal | **true**: \|ΔEa\| ≤ 1.0 kJ/mol. Under A2 this has a probability of about 95 %, so a false verdict is possible without any defect |
> | ΔEa | inside the 2.5 %–97.5 % band of phase A |
> | The nonlinear fit | a value, no abstention; `n_basins` recorded |
> | Residual standard deviation of the linear fit in ln k | 0.035 to 0.065 (A1) |
> | `uv run python compare_fits.py` | exit 0; one new row in `runs/compare-fits/ledger.jsonl`, status `ok`, with the components above and a `code_version` without `-dirty` |
> | Local CI on the branch / on the break / after the revert | exit 0 / exit 1 with only the verdict tests failing / exit 0 |
>
> Reason: under the stated noise model the two estimators differ only through their
> weighting, and the step-2 fixture suggests a spread of about half the tolerance.


**What each outcome will mean**

> | Outcome | What it means | Consequence for the plan |
> | --- | --- | --- |
> | As expected | The end goal is **true** for `data/rates.csv`: the two fits agree within 1 kJ/mol, and the difference is what the noise model predicts. | Row 5 (removal of the template example) is registered next. A shared report of the result is proposed. |
> | Contrary to the expectation | (a) \|ΔEa\| > 1 kJ/mol, or the nonlinear fit abstains: the end goal is **false** as written. If ΔEa lies inside the simulated band, the outcome is one that the noise model allows (about 5 %); if outside, the noise model or a fit is in doubt. (b) The goal is true, but ΔEa lies outside the band, or A1–A4 fail: the agreement does not follow from the stated noise model. | (a) The verdict is recorded as false; changing the end goal is the user's decision alone (CLAUDE.md), and no number or tolerance is changed. (b) Recorded; a step that examines the noise model is proposed before any report. |
> | Undecided | The linear fit abstains, a run fails for a reason of the environment, or the simulation abstains on more than 20 sets so that its band is not reliable. | The attempt is recorded as `inconclusive`, and the user is asked. Row 5 does not start. |

<!-- /generated -->
## 3. Method as run

The machine and the CI workflow are those of steps 1 to 3 (`runs/ci-local/37a677d.log`). No
scheduler was used, so there are no job scripts.

Parameters:

- Frozen values from `docs/plan/frozen/fits.yaml`: `tolerance_kJ_per_mol` 1.0 and
  `R_J_per_mol_K` 8.314462618. The ledger row and `results/simulation.json` both carry
  `frozen_hash` `456f2ae3…` [run 2de301cf60d4496fbd83bcb77214f38c].
- Data: `data/rates.csv`, whose SHA-256 `d482cab5…` equals the `unit_id` of the ledger row
  and the hash in `data/manifest.jsonl`.
- Phase A settings (`git show main:results/simulation.json`): 2000 sets per run at the 21
  temperatures of the file; k multiplied by exp(e), e ~ Normal(0, 0.05) (D7). Run 1 uses Ea =
  51.826717825499166 kJ/mol and A = 824135872.0786285 s⁻¹ with seed 20261202. Run 2 uses Ea =
  50.0 kJ/mol and A = 1.0e9 s⁻¹ with seed 20261203.
- Weighting: unweighted residuals in k for the nonlinear fit (D1). The verdict uses the point
  estimates only (D3).

Commands, in the order in which they ran (step record, Result; `git log` times of
2026-12-01, local time):

```bash
# c02e520 (12:16): simulation endpoint and simulate_fits.py, on a clean tree.
# Rebuilt: the log ends with time -p output and "exit=0"; the command line is not recorded.
/usr/bin/time -p uv run python simulate_fits.py > runs/simulate/c02e520.log 2>&1; echo exit=$?
# d89d0ba (12:18): results/simulation.json committed alone, before any fit of the file
# 37a677d (12:18): fits.compare_to_ledger and compare_fits.py; local CI on it
uv run --frozen python tools/ci_local.py > runs/ci-local/37a677d.log 2>&1
# Phase B on a clean tree at 37a677d; the redirection is rebuilt from the log name
uv run python compare_fits.py > runs/compare-fits-37a677d.log 2>&1
uv run pytest tests/test_compare.py -m local_data
# 0a8df84 (break: verdict rule inverted), 34571c8 (revert)
uv run --frozen python tools/ci_local.py > runs/ci-local/<commit>.log 2>&1
```

The log of the CI run on `37a677d` was last written at 12:20:29 and the ledger row at
12:20:36 (file times; `recorded_at` of the row), so the CI run started before phase B.

- **Deviation:** the exit code of the run that wrote the ledger row was not recorded. The
  exit code 0 comes from a second run of the script into a temporary ledger, whose output
  was not saved (open item C1). The evidence review reproduced exit 0. Effect: none on the
  row; the real ledger holds 1 row.

The amendment of the record ("decisions of the user at the acceptance") changes no method,
so it is not a deviation; its decisions are in section 7.

## 4. Results

**Phase A, simulation of ΔEa = Ea(nonlinear) − Ea(linear) under D7** (`git show
main:results/simulation.json`; the same lines in `runs/simulate/c02e520.log`; 37.17 s by
`time -p`):

| Quantity | Run 1 (seed 20261202) | Run 2 (seed 20261203) | Registered |
| --- | --- | --- | --- |
| Valid sets; abstentions (linear, nonlinear) | 2000; 0, 0 | 2000; 0, 0 | at most 20 abstentions |
| Mean of ΔEa (kJ/mol) | −0.0348 | 0.0850 | −0.15 to 0.15 |
| Standard deviation of ΔEa (kJ/mol) | 1.7708 | 1.7239 | 0.25 to 0.90 |
| 2.5 % / 97.5 % quantile (kJ/mol) | −3.3000 / 3.4656 | −3.1059 / 3.6200 | — |
| Largest \|ΔEa\| (kJ/mol) | 5.818 | 7.472 | — |
| Fraction with \|ΔEa\| > 1 kJ/mol | 0.5835 | 0.5695 | 0.01 to 0.20 |

**Phase B, `data/rates.csv`** [run 2de301cf60d4496fbd83bcb77214f38c]
(`runs/compare-fits/ledger.jsonl`; printed in `runs/compare-fits-37a677d.log`):

| Field | Value |
| --- | --- |
| Ea(linear) | 51.826717825499166 kJ/mol, Ea_se 0.2505 kJ/mol |
| Ea(nonlinear, unweighted) | 49.59274783385341 kJ/mol, Ea_se 0.5635 kJ/mol, `n_basins` 1 |
| ΔEa = Ea(nonlinear) − Ea(linear) | −2.2339699916457576 kJ/mol |
| \|ΔEa\| against the tolerance | 2.234 > 1.0 kJ/mol |
| `verdict` | 0.0; the script printed "end goal does not hold" |
| `status`, `code_version` | `ok`, `37a677d9…` without `-dirty` |

- Position in the band: −3.300 < −2.234 < 3.466 kJ/mol (run 1 quantiles). In units of the
  run-1 standard deviation, ΔEa is −2.234 / 1.771 = −1.26. The evidence review counted
  |ΔEa| ≥ 2.234 kJ/mol in 21.1 % of the sets of run 1 and 18.8 % of run 2 (step record).
- Residual standard deviation of the linear fit in ln k, √(`chi2_ln_k` / 19) = 0.0391 (step
  record; `chi2_ln_k` is not in the ledger row).
- `uv run pytest tests/test_compare.py -m local_data` passed. `tests/test_simulate.py` (17
  tests) and the 14 CI-safe tests of `tests/test_compare.py` passed (step record).

Run history of the local CI (`grep -E '^([0-9]+ pass|exit code)' runs/ci-local/<commit>.log`;
sums of step times with the `awk` command of entry 01):

| Commit | Content | Exit code | pass / FAIL / skipped | Failed steps and cases | Sum of step times (s) |
| --- | --- | --- | --- | --- | --- |
| `37a677d` | comparison | 0 | 14 / 0 / 4 | none | 91.6 |
| `0a8df84` | break: verdict rule inverted | 1 | 13 / 1 / 4 | `Tests, CI-safe subset` only, 8 cases: the 6 cases of the verdict rule, the fixture run (`test_compare_appends_one_row_with_both_fits`) and the frozen-tolerance test | 98.2 |
| `34571c8` | revert | 0 | 14 / 0 / 4 | none | 96.5 |

The failed cases are printed by `grep '^FAILED' runs/ci-local/0a8df84.log`. The tree of
`34571c8` equals that of `37a677d` (step record).

## 5. Analysis

<!-- generated:verdict -->
Verdict: **contradicted** (from the step record).

The state of each assumption, as the record's analysis gives it:

| Assumption | State | Observation |
| --- | --- | --- |
| A1, residuals consistent with D7 | held | √(chi2_ln_k / 19) = 0.0391, inside 0.035–0.065 |
| A2, sd(ΔEa) ≈ √(se_nl² − se_lin²) ≈ 0.50 kJ/mol | did not hold | simulated sd 1.77 kJ/mol. Two causes, seen in the exploratory check: the nonlinear standard error of the step-2 fixture (0.618) was low against the mean reported value (0.986), and the reported standard error of the unweighted fit understates its real scatter (1.83 kJ/mol) under multiplicative noise; k spans a factor of 350, and the largest values dominate the unweighted sum of squares |
| A3, mean of ΔEa close to 0 | held | −0.035 and 0.085 kJ/mol |
| A4, independent of the generating values | held | standard deviations 1.771 and 1.724 kJ/mol (2.7 % apart) |
| A5, no abstention | held | 0 of 4000 simulated sets, and none on `data/rates.csv` (`n_basins` 1) |
| A6, local CI below 5 minutes | held | 91.6–98.2 s; the `local_data` test and the simulation are outside the local CI |

<!-- /generated -->
The registration expected a true goal, with a probability of about 95 %, and |ΔEa| = 2.234
kJ/mol exceeds the tolerance of 1.0 kJ/mol. Phase A had already contradicted the expected
spread before phase B ran, and the observed ΔEa lies inside the simulated band. The result
therefore points to a wrong expectation, and the evidence review found no defect of a fit.

A2 needs more than the table says. Its form was right: to first order, var(ΔEa) =
var(Ea_nl) − var(Ea_lin), and the correctness review's sandwich value is 1.794 kJ/mol. A2
failed because its input, the reported standard error of the unweighted fit, was too small.
The standard error in the ledger row, 0.5635 kJ/mol, is about a third of the simulated
scatter of that estimator, 1.83 kJ/mol (step record). A reader who divides 2.234 by 0.5635
would wrongly conclude that a fit is defective.

Both rows (a) and (b) of the outcome table applied: (a) because the goal is false with ΔEa
inside the band, and (b) because A2 failed. The user decided at the acceptance that row (a)
governs (amendment of the record).

What the result does not show:

- That either fit is wrong. Under D7 the linear fit is the correctly specified estimator,
  and the unweighted fit is valid but inefficient (P3–P5, cited in the record).
- A verdict for other data, another tolerance or another weighting computed by the project
  code. The relative-weight values come from the evidence review only.
- Anything on Linux.

## 6. Exploratory analyses

- Exploratory: the evidence review computed ΔEa on `data/rates.csv` with relative weights,
  without the project code: −0.0152 kJ/mol with σ proportional to the observed k, and
  +0.0053 kJ/mol with σ proportional to the fitted k (step record, Analysis). Under either,
  the goal would hold. This only added information. It is the basis of the statement that
  the verdict depends on D1.
- Exploratory: the evidence review computed a sandwich (robust) standard error of the
  unweighted Ea at the fitted values of the file: 1.716 kJ/mol at σ = 0.05 and 1.343 kJ/mol at
  the fitted σ = 0.0391 (step record). It only added information. It led to the proposal of
  a sandwich standard error.
- Exploratory: before the commit of phase A, the author checked the simulation on 500 sets
  (seed 99; `.scratchpad/sanity_sim.py`, untracked). The linear Ea scattered with a standard
  deviation of 0.313 kJ/mol, against 0.320 from σ · R / √Sxx. The nonlinear Ea scattered with
  1.830 kJ/mol, while its mean reported standard error was 0.986 kJ/mol; k spans a factor of
  350 over the 21 temperatures (step record). It only added information.
- Exploratory: the correctness review, without the project code, simulated 3000 sets (seed
  12345). It found sd(ΔEa) = 1.775 kJ/mol against a first-order sandwich value of 1.794, and a
  correlation of the two estimates of 0.174 (first-order 0.176). The author's 500-set value
  of 0.244 did not reproduce. An independent `least_squares` from 200 starts gave ΔEa =
  −2.2339700409 kJ/mol, against −2.2339699916 in the row. 13 of 34 mutants were killed
  (`.claude/reviews/compare-2026-12-01.md`). It only added information; open items C1 to C12
  came from this round.
- Exploratory: under the simulated spread, the step-2 fixture's ΔEa of 0.0143 kJ/mol has a
  probability of about 0.6 % (normal approximation, evidence review). This explains why A2,
  which was based on that fixture, was too narrow.
- Exploratory: the local CI ran on the closing commit `7c74d47` (exit 0, 14 / 0 / 4, 97.3 s)
  and on the merge `4a5cd55` with `--event push` (exit 0, 13 / 0 / 5, 95.0 s)
  (`runs/ci-local/7c74d47.log`, `4a5cd55-push.log`). The record does not refer to them.

## 7. Consequence for the plan

<!-- generated:consequence -->
> | Plan row | Proposal | Reason, from the analysis above |
> | --- | --- | --- |
> | 4 | close with the verdict "end goal does not hold" | The comparison ran as registered; the result is outcome (a) |
> | End goal | **a decision of the user alone; no proposal of a new wording here.** The facts that the decision can use: \|ΔEa\| = 2.234 kJ/mol on the file; under D7 the spread of ΔEa is 1.77 kJ/mol, so a tolerance of 1 kJ/mol is met by about 42 % of such data sets; the linear fit is the correctly specified one under D7 | CLAUDE.md: only the user changes the end goal; the frozen tolerance is not changed |
> | 5 | keep (removal of the template example); it does not depend on the verdict | unchanged |
> | new, under row (b) | before any report: a step that examines the noise model, at least by stating the sandwich standard error of `fits.nonlinear` and comparing it with the simulated scatter; the evidence review suggests that this would add little | Row (b) of the registration applies because A2 failed |
> | new | a shared report of the result for the user (Summary, Assumptions, Findings, Next steps; `.claude/rules/writing-style.md` section 7); under row (b) only after the step above. The report states the verdict as "with the unweighted fit of D1" and the result with relative weights | The end goal was decided; the verdict depends on D1 |
> | D1 | the user confirms D1 (unweighted residuals in k) in their own words, because the verdict depends on it entirely | The verdict flips with relative weights |
> | new, any time | the standard error of `fits.nonlinear` is not a usable uncertainty under multiplicative noise; state this in its contract, or offer a sandwich (robust) standard error | Exploratory: 0.99 reported against 1.83 scatter |
>
> #### Open items
>
> | # | Finding | Where |
> | --- | --- | --- |
> | C1 | The log of the run that wrote the ledger row holds no exit code; the exit code 0 comes from a second run into a temporary ledger, whose output was not saved (the evidence review reproduced exit 0) | `runs/compare-fits-37a677d.log` |
> | C2 | No test pins a simulated statistic to an independent value; a doubled σ passes `0 < sd < 5`, and a sign-flipped ΔEa passes `tests/test_simulate.py` | `tests/test_simulate.py` |
> | C3 | The `local_data` test checks only that `Ea_nonlinear_kJ_per_mol` and `verdict` are present, so it cannot fail on the number that decides the goal | `tests/test_compare.py` |
> | C4 | `compare_fits` writes a row with status `ok` from a dirty tree (`code_version` ends in `-dirty`) without a warning; `simulate_fits.py` refuses a dirty tree | `compare.py`, `compare_fits.py` |
> | C5 | When the linear fit abstains, the script writes a row and exits 1; the registration specifies exit 1 only for "no row", and no test covers this path | `compare_fits.py` |
> | C6 | The percentile of the observed ΔEa (about 21 %) and the residual sd of A1 are recorded only in this record, not beside the result | `results/simulation.json`, the ledger row |
> | C7 | `tests/test_simulate.py` cannot detect a wrong noise model: 10 mutants pass (noise sd σ², 2σ, additive noise, one shared draw per set, ddof 0, the 5 % quantile, the sign flipped, another seed, median for mean, abstentions not counted); no test pins sd at σ = 0.05 against the first-order 1.79 kJ/mol | `tests/test_simulate.py`, MAJOR (correctness) |
> | C8 | Values of the frozen file reach the verdict without a schema check: `tolerance_kJ_per_mol: 1_0` (10.0), `1:00` (60.0), a duplicate key (the last wins) and `R_J_per_mol_K: 0.008314462618` (kJ instead of J) each gave verdict 1.0 on `data/rates.csv`; any R below 3.72 J/(mol K) does. `docs/plan/frozen/` itself is guarded | `contracts.load_frozen`, `simulate.tolerance`, `rates.gas_constant`, MAJOR (correctness) |
> | C9 | The row status, the printed verdict line and the exit codes are not tested (the script test accepts either message); abstentions are tested only on constructed Outcomes, not through the endpoint | `tests/test_compare.py`, MAJOR (correctness) |
> | C10 | The frozen R is not tested at the endpoint (a call of the fits without `frozen=` passes); the frozen file is read three times without a change check; only the linear fit's R is recorded | `compare.py` |
> | C11 | The CSV-change check is untested; `verdict()` does not check `limit` (NaN, −1, inf); exit 1 means both "no row" and "row without verdict"; the simulation summary leaves out abstaining sets although the verdict rule counts a nonlinear abstention as false; `frozen_hash` covers the whole folder (row 5 will change it) | `compare.py`, `compare_fits.py`, `simulate.py`, `provenance.py` |
> | C12 | `results/simulation.json` keeps only summaries, not the per-set values; neither output records the numpy or scipy version; the generating Ea and A are copied by hand into `simulate_fits.py` | `simulate_fits.py` |
>
> The proposals are under **Proposed steps** in `PLAN.md`. The plan rows and the end goal are
> not changed by this step.

<!-- /generated -->
Status of the proposals, read from the amendment of the record and from `PLAN.md` on `main`
(`4a5cd55`):

| Proposal | Status | Where it is recorded |
| --- | --- | --- |
| Row 4: close with "end goal does not hold" | accepted | `python3 tools/step_record.py status` reports record 04 as closed, verdict contradicted |
| End goal: the user's decision | decided: kept as written for now | amendment; `PLAN.md`, "End goal and its test" |
| D1: confirmation by the user | accepted: D1 confirmed | amendment ("the fit uses unweighted residuals in k") |
| New, under row (b): a step that examines the noise model | declined | amendment ("Row (a) … governs"); `PLAN.md`, Proposed steps |
| New: a shared report of the result | deferred | amendment ("No shared report for now"); `PLAN.md` |
| Row 5: keep | accepted; not started | amendment ("row 5 is not started") |
| New: a sandwich standard error, or a contract statement, and C1 to C12 | proposed | Proposed steps in `PLAN.md`; no decision recorded |

Re-evaluation against the end goal: **further**. The question of the plan is now answered:
for `data/rates.csv`, with the unweighted fit of D1, the goal is false, and no remaining step
of the plan can change that verdict. Phase A also shows that a 1 kJ/mol agreement is the less
likely outcome under D7 at these temperatures, about 42 % of data sets (1 − 0.5835, run 1).
Whether to change the goal or the weighting is the user's decision. The user kept both as
they are.

## 8. Open questions

| Question | What would answer it |
| --- | --- |
| Does the project code reproduce the relative-weight ΔEa of the review (−0.015 or +0.005 kJ/mol)? | A registered run of a weighted nonlinear fit on the file, if the user reopens D1 or the goal |
| What uncertainty should be reported for the unweighted Ea? | A sandwich standard error in `fits.nonlinear`, compared with the simulated scatter of 1.83 kJ/mol |
| Can a malformed frozen file flip the verdict? | A schema check of `fits.yaml` with the review's cases (`1_0`, `1:00`, a duplicate key, R in kJ), open item C8 |
| Would a changed nonlinear Ea of the file be detected by the tests? | A `local_data` test that pins Ea and ΔEa of the row (C3), and a simulation test that pins sd at σ = 0.05 against 1.79 kJ/mol (C7) |
| Does the verdict hold on Linux with another numpy and scipy? | One run of `compare_fits.py` there; neither output records the library versions (C12) |
