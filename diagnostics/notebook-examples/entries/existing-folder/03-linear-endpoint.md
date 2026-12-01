# Notebook entry 03: The linear fit is an endpoint with the same input and output shape

## Summary

The step asked whether the linear fit of ln k on 1/T can become an endpoint, `fits.linear`,
with the input and output shape of `fits.nonlinear`, while `fit_arrhenius.py` still writes
`results/fit.json` byte for byte (decision D2). The reader moved to a shared module without
a change of behaviour, the endpoint was added, and the script now calls it. `git diff
--exit-code results/fit.json` exited 0, with Ea = 51.826717825499166 kJ/mol. On the noisy
fixture of step 2, the endpoint agrees with `scipy.stats.linregress` within 5.6e-16 relative
and differs from `fits.nonlinear` by 0.014264 kJ/mol; the verdict is confirmed. For the end
goal, the reference value is unchanged and now has tests; no new number about
`data/rates.csv` was computed.

## 1. Header

<!-- generated:header -->
| Field | Value |
| --- | --- |
| End goal | A nonlinear least-squares fit of k(T) to data/rates.csv gives an activation energy within 1 kJ/mol of the linear fit of ln k against 1/T in fit_arrhenius.py. |
| Plan row | 3: The linear fit is an endpoint with the same input and output shape |
| Step record | `docs/plan/steps/03-linear-endpoint.md`, first committed in 96f75fc of 2026-12-01 |
| State | closed |
| Approved | Kunyang Sun, 2026-12-01; registration hash `0909b514fa6458a8` |
| Accepted | Kunyang Sun, 2026-12-01 |
| Code version | `8fd61c3`, the commit that closed the record |
| Data named in the record | `data/rates.csv`, SHA-256 `d482cab520666d86…` |
| Verdict | `confirmed` |
<!-- /generated -->
## 2. Question and expectation

<!-- generated:question -->
The full registration (investigation, assumptions and expectation) is in `docs/plan/steps/03-linear-endpoint.md`, locked under hash `0909b514fa6458a8`. Its expected outcome and the meaning of each outcome are quoted here word for word.

**Expected outcome**

> | Check | Expected |
> | --- | --- |
> | `uv run python fit_arrhenius.py && git diff --exit-code results/fit.json` | exit 0 |
> | Commit 1 (the move) | 83 of 83 tests pass, unchanged |
> | Worked instance, 21 noise-free rows (Ea = 50.000, A = 1.0e9) | \|Ea − 50.000\| ≤ 1e-9 kJ/mol; \|ln_A − ln(1e9)\| ≤ 1e-9 |
> | 3-row and 100 000-row noise-free cases | \|Ea − 50.000\| ≤ 1e-9 kJ/mol |
> | Noisy fixture of step 2 | Ea within 1e-12 relative of `linregress`; `Ea_se` and `ln_A_se` within 1e-9 relative of `linregress`; more than 0.005 kJ/mol from `fits.nonlinear` on the same file (step 2 measured 0.0143) |
> | Row order | Ea unchanged within 1e-12 relative |
> | Battery: the 7 file cases and 27 row cases of step 2, and the 7 frozen-file cases | raise the same errors as for `fits.nonlinear` |
> | R doubled in a temporary frozen file | Ea doubled within 1e-9 relative |
> | `uv run python contracts/route.py --have rates_csv` | lists `fits.linear` and `fits.nonlinear` as callable |
> | Local CI on the branch | exit 0; 14 pass |
> | Local CI on the break commit | exit 1; `Tests, CI-safe subset` fails, only on linear-fit tests that depend on R; `Adversarial battery` fails only if such a test is marked `adversarial` |
> | Local CI after the revert | exit 0 |
>
> Reason: the endpoint performs the same floating-point operations on the same inputs as the
> script, and the straight-line least-squares solution has a closed form.


**What each outcome will mean**

> | Outcome | What it means | Consequence for the plan |
> | --- | --- | --- |
> | As expected | The linear fit is an endpoint with the shape of the nonlinear fit, reproduces `results/fit.json` exactly, and both fits read the same validated input. | Step 4 is registered next. |
> | Contrary to the expectation | (a) `results/fit.json` changes: the endpoint does not reproduce the reference value of the end goal. (b) The move breaks a test. (c) The linear Ea or its standard errors differ from `linregress`. | (a) The cause is found before step 4; if it cannot be removed, D2 is open again for the user (keep the script as the reference, or accept a changed reference), and step 4 waits. (b), (c): fixed in this step, and the attempt is recorded. |
> | Undecided | A test fails for a reason of the environment, or the local CI does not run. | The attempt is recorded as `inconclusive`, and the user is asked. Step 4 does not start. |

<!-- /generated -->
## 3. Method as run

The machine and the CI workflow are those of steps 1 and 2 (`runs/ci-local/f07f0d2.log`).
No scheduler was used, so there are no job scripts. R = 8.314462618 J/(mol K) comes from
`docs/plan/frozen/fits.yaml`, the same value as the old script. The fixtures are those of
step 2. The step wrote no ledger row: plan row 3 has none, and step 4 records both fits.

Commands, in commit order (step record, Result; `git log --oneline 96f75fc^..8fd61c3`):

```bash
# 25c9595: the move of read_rates, gas_constant and the format constants to rates.py
uv run pytest tests/test_fits.py tests/test_registry.py
# f07f0d2: fits.linear in linear.py; fit_arrhenius.py calls it
uv run python fit_arrhenius.py && git diff --exit-code results/fit.json
uv run pytest tests/test_fits.py
uv run python contracts/route.py --have rates_csv
# Local CI on f07f0d2, 96b52d4 (break: R = 8.314 built in), c3b03f8 (revert), 723fbd7
uv run --frozen python tools/ci_local.py > runs/ci-local/<commit>.log 2>&1
# 723fbd7, in a new virtual environment; rebuilt: the record says "through uv pip" and
# does not give the command line
uv pip install -r requirements.txt
python fit_arrhenius.py && git diff --exit-code results/fit.json
```

The record also reports `build.py`, `selftest.py` and `lint-imports`, without their command
lines.

- **Deviation:** `requirements.txt` gained `-e .`, a change of a user file that the
  registration did not state. Reason: review round 1 found that `python fit_arrhenius.py`
  after `pip install -r requirements.txt` failed with `ModuleNotFoundError`, because the
  script now imports the package. Effect: none on the numbers; the README instruction works
  again (step record, Analysis).
- **Deviation:** tests were added after the result was known. `723fbd7` added the byte test
  of `results/fit.json`, a bit-for-bit test on 22 data sets, a test of `T_ref_K` and four
  degenerate-temperature abstentions; `3675b1b` pinned the byte test to the SHA-256
  `8ee55e5e…`. Reason: reviews 1 and 2. `3675b1b` was not reviewed independently (the
  user's limit of two rounds).
- **Deviation:** the registration did not state the form of the break. The break kept the
  call of `gas_constant(frozen)` and discarded its value, so the frozen-file cases still
  raised and `Adversarial battery` stayed green.

Decision D2 placed the endpoint in `fits.py`; the registration already placed it in
`linear.py`, because the registry collects one contract per module. While running mutants,
the author ran a command that contained `git add -N .`, which the rules forbid; `git diff
--cached` was empty afterwards (step record, Result).

## 4. Results

This step has no ledger row. The numbers below come from the step record unless a log or a
command is given.

| Check | Measured | Registered |
| --- | --- | --- |
| `fit_arrhenius.py` and `git diff --exit-code results/fit.json` | exit 0; printed Ea = 51.826717825499166 kJ/mol, A = 824135872.0786285 s⁻¹, n = 21; SHA-256 `8ee55e5e…`, equal to `git show 46a7205:results/fit.json \| shasum -a 256` | exit 0 |
| The move (`25c9595`) | 83 of 83 tests passed; `git diff 96f75fc 25c9595 -- tests contracts` is empty | 83 of 83, unchanged |
| Worked instance | Ea − 50 = 1.4e-14 kJ/mol; ln_A − ln(1e9) = 7.1e-15 | ≤ 1e-9 |
| Noisy fixture | Ea = 50.379186019 kJ/mol, Ea_se = 0.3605 kJ/mol; relative difference from `linregress` 5.6e-16 (value) and 1.5e-13 (Ea_se) | 1e-12 and 1e-9 relative |
| `fits.nonlinear` − `fits.linear`, noisy fixture | 0.014264 kJ/mol | more than 0.005 kJ/mol |
| `route.py --have rates_csv` | "Callable (2 of 4)": `fits.linear` and `fits.nonlinear` | both listed |
| Tests (`uv run pytest tests/test_fits.py`) | 132 of 132 on `f07f0d2` (100 `adversarial`); 138 of 138 on `723fbd7` (104 `adversarial`) | pass |

Run history of the local CI (`grep -E '^([0-9]+ pass|exit code)' runs/ci-local/<commit>.log`;
sums of step times with the `awk` command of entry 01):

| Commit | Content | Exit code | pass / FAIL / skipped | Failed steps and cases | Sum of step times (s) |
| --- | --- | --- | --- | --- | --- |
| `f07f0d2` | endpoint | 0 | 14 / 0 / 4 | none | 61.3 |
| `96b52d4` | break: R = 8.314 | 1 | 13 / 1 / 4 | `Tests, CI-safe subset` only, 5 cases: the worked instance ("0.0027820078172950957 <= 1e-09"), the 3-row and 100 000-row cases, the noisy fixture against `linregress`, the frozen-R test | 61.1 |
| `c3b03f8` | revert | 0 | 14 / 0 / 4 | none | 61.5 |
| `723fbd7` | tests and fixes after review 1 | 0 | 14 / 0 / 4 | none | 61.2 |
| `3675b1b` | byte test pinned | 0 | 14 / 0 / 4 | none | 61.9 |

The failed cases of `96b52d4` are printed by `grep '^FAILED' runs/ci-local/96b52d4.log`. The
tree of `c3b03f8` equals that of `f07f0d2` (step record). The run on `3675b1b` is not in the
step record; its log exists.

## 5. Analysis

<!-- generated:verdict -->
Verdict: **confirmed** (from the step record).

The state of each assumption, as the record's analysis gives it:

| Assumption | State | Observation |
| --- | --- | --- |
| A1, byte identity | held | `git diff --exit-code results/fit.json` exit 0; the reader gives the same arrays as `DictReader` with `float()` (evidence review: `tobytes()` equal) |
| A2, the move changes no behaviour | held | tests and registry unchanged; definitions identical in their syntax tree; `fit_nonlinear` identical on 8 fixtures (correctness review) |
| A3, agreement with `linregress` | held | 5.6e-16 (value), 1.5e-13 (Ea_se), within 1e-9 (ln_A_se) |
| A4, local CI below 5 minutes | held | 61.1–61.5 s |
| A5, the break caught only by R-dependent linear tests | held at the level of CI steps; the list was narrower than observed | 5 R-dependent linear tests failed (A5 listed the worked instance and the frozen-R test); the form of the break, which kept `gas_constant(frozen)`, decided that `Adversarial battery` stayed green |

<!-- /generated -->
Every row of the expected-outcome table was observed, including the byte identity of
`results/fit.json` on `f07f0d2` and again on `723fbd7`.

A5 needs one comment. The registration listed the worked instance and the frozen-R tests;
5 R-dependent tests failed. The evidence review applied the same break to the final suite
and found 7 failing tests, none marked `adversarial`. This was not run through the local CI.

What the result does not show:

- Anything new about the end goal: the linear Ea of `data/rates.csv` is the known value,
  and the nonlinear fit was not run on the file.
- Byte identity under another numpy or LAPACK: only macOS arm64 with Accelerate was run
  (open item L10).
- That a comparison of |ΔEa| against √(se_lin² + se_nl²) is valid. The two fits share the
  key `Ea_se_kJ_per_mol`, but each standard error assumes its own error model.

## 6. Exploratory analyses

- Exploratory: two rounds of independent review (`.claude/reviews/linear-2026-12-01.md`,
  step record). Both changed the method through the added tests (section 3).

  | Round | Code | Main findings |
  | --- | --- | --- |
  | 1 | `c3b03f8` | Correctness: no CRITICAL finding; `results/fit.json` byte for byte on 800 of 800 random valid files; standard errors within 6e-10 of exact rational arithmetic. MAJOR: the documented `pip` path failed; the RankWarning abstention had no test (with it ignored, T one ulp apart gave Ea = −0.745 kJ/mol). Evidence: 15 of 18 mutants killed; nothing automated protected the bytes of `results/fit.json` |
  | 2 | `723fbd7` | Evidence: 18 of 21 mutants detected. MAJOR: the byte test compared the script output with the working-tree copy that the script overwrites, so a broken script passed. Correctness: MAJOR L6, a version that sorts the rows passes every test and differs in the last bits on 2 443 of 2 959 shuffled files |

- Exploratory: the author applied 8 mutants to the code after round 1, and all were
  detected. A reordered expression, `-slope * (r / 1000)`, was missed with 2 data sets and
  detected with 22 (step record). It led to the 22-set test.
- Exploratory: the local CI ran on the closing commit `8fd61c3` (exit 0, 14 / 0 / 4, 95.5 s)
  and on the merge `0559444` with `--event push` (exit 0, 13 / 0 / 5, 91.0 s)
  (`runs/ci-local/8fd61c3.log`, `0559444-push.log`). `git diff --stat 3675b1b 8fd61c3` lists
  only documents. Yet the two test steps took 53.6 s and 32.4 s, against 35.2 s and 19.7 s
  on `3675b1b`. The cause is not recorded. These runs only added information.

## 7. Consequence for the plan

<!-- generated:consequence -->
> | Plan row | Proposal | Reason, from the analysis above |
> | --- | --- | --- |
> | 3 | close | The verdict is confirmed |
> | 4 | keep; `compare_fits.py` calls `fit_linear` and `fit_nonlinear` and does not read `results/fit.json`; the ledger row holds both Outcomes with their components; the registration states that the two standard errors are not independent and does not judge the difference against √(se_lin² + se_nl²); D3 (the point estimate decides) stays | L2 and the shared keys; D3 |
> | 4 | the registration of step 4 states its expected difference from a simulation of the noise model of D7 at the temperatures of the data (proposed in step record 02) | unchanged |
> | 5 | keep | Nothing in this result changes it |
> | new, any time | a declared field for the error model of a fit in `EndpointContract`, and the open items L1–L5 | Not required for the end goal |
>
> The proposals are under **Proposed steps** in `PLAN.md`. The plan rows are not changed by
> this step.

<!-- /generated -->
Status of the proposals, read from `PLAN.md` on `main` (`4a5cd55`) and from the step 4
record:

| Proposal | Status | Where it is recorded |
| --- | --- | --- |
| Row 3: close | accepted | `python3 tools/step_record.py status` reports record 03 as closed |
| Row 4: call both fits directly, record both Outcomes, do not combine the two standard errors; D3 stays | accepted | the step 4 registration ("The user decided on 2026-12-01 (acceptance of step 3) that `compare_fits.py` calls both fits directly…") |
| Row 4: expected difference from a simulation of D7 | accepted | phase A of the step 4 registration |
| Row 5: keep | accepted | row 5 is unchanged and open |
| New: an error-model field in `EndpointContract`, and L1 to L11 | proposed | Proposed steps in `PLAN.md`; no decision recorded |

Re-evaluation against the end goal: **closer**. Both numbers of the goal now come from
endpoints with the same input, the same validated reader and the same frozen R, so step 4
could compare them in one call. The reference value did not move: Ea = 51.826717825499166
kJ/mol, byte for byte as before.

## 8. Open questions

| Question | What would answer it |
| --- | --- |
| Is `results/fit.json` byte-identical on Linux with OpenBLAS? | The byte test run on `ubuntu-latest`, which needs a remote (L10) |
| Does a reader that sorts the rows change any number of the project? | A bit-for-bit test on shuffled files (L6) |
| Should the output shape declare the error model of each fit? | A decision on the proposed `EndpointContract` field (L1) |
| Does the quoting defect O12 of step 2 change a value of `data/rates.csv`? | A strict CSV reader with a battery case for `"310"5` (L3) |
