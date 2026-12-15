# Notebook entry 01: A local CI script runs the CI-safe subset of .github/workflows/ci.yml and is shown to fail on a deliberately broken commit.

## Summary

Step 1 asked whether a local script, `tools/ci_local.sh`, runs the checks of
`.github/workflows/ci.yml` and stops at the expected check on two commits that are broken on
purpose. The script went through nine versions, driven by ten independent review rounds, and
the green and red runs were repeated on each. The verdict is contradicted: red run B with the
registered input, `assert 1 == 2`, stopped at Types instead of Tests, because mypy strict
rejects that input. On the final
script, 1d248be, the green run passed 14 of 16 steps in 66 s, and red runs A and B stopped at
Lint and at Tests with exit code 1. The step computed no ROC AUC, so the end goal is not closer.
Steps 2 to 6 gain a local check that can fail, and they run under Python 3.12 (decision D10).

## 1. Header

<!-- generated:header -->
| Field | Value |
| --- | --- |
| End goal | On the scikit-learn breast-cancer dataset, logistic regression on standardized features reaches a mean 5-fold cross-validated ROC AUC at least 0.01 higher than the same model on raw features. |
| Plan row | 1: A local CI script runs the CI-safe subset of `.github/workflows/ci.yml` and is shown to fail on a deliberately broken commit. |
| Step record | `docs/plan/steps/01-ci-local.md`, first committed in 92c5cf2 of 2026-11-30 |
| State | closed |
| Approved | Kunyang Sun, 2026-11-30; registration hash `92422950adfbb93f` |
| Accepted | Kunyang Sun, 2026-12-01 |
| Code version | `431895f`, the commit that closed the record |
| Data named in the record | none |
| Verdict | `contradicted` |
<!-- /generated -->
## 2. Question and expectation

<!-- generated:question -->
The full registration (investigation, assumptions and expectation) is in `docs/plan/steps/01-ci-local.md`, locked under hash `92422950adfbb93f`. Its expected outcome and the meaning of each outcome are quoted here word for word.

**Expected outcome**

> - Green run: exit code 0, last line `CI-LOCAL PASS <commit>` without `-dirty`, all 14
>   checks run (12 when HEAD is `main`).
> - Red run A: exit code non-zero, `FAILED: Lint`, and checks 1 and 2 passed before it.
> - Red run B: exit code non-zero, `FAILED: Tests, CI-safe subset`, and checks 1 to 12
>   passed before it.
> - Each run takes less than 5 minutes.
>
> Reason: the script is a sequence of the commands of `ci.yml` with the exit codes kept, and
> the two broken commits each break exactly one of those commands.
>
> What would contradict it: a red run with exit code 0, a red run that fails at a check other
> than the expected one, or a green run that fails.


**What each outcome will mean**

> | Outcome | What it means | Consequence for the plan |
> | --- | --- | --- |
> | As expected | The local script is a check that can fail, at a known point in the sequence. `docs/plan/ci.md` records the local CI as verified for checks 3 and 13, and the repository has 1 verified local CI out of 1. | Step 2 starts on its registration. Every later step runs `bash tools/ci_local.sh` on the clean branch before it is closed, and cites the run. |
> | Contrary to the expectation | Either the script hides a failure (a red run exits 0 or fails elsewhere), or the unchanged repository fails a check (A1 is false). | The script is fixed inside this step, and the runs are repeated; the step does not close with a script that hides a failure. A failure of the unchanged repository outside the script becomes a proposed step under **Proposed steps** in `PLAN.md`, and step 2 waits for the user's decision on it. |
> | Undecided | A run fails for a reason that is not the code: the network, the `uv` cache, or a run longer than 5 minutes. | The run is repeated once and the cause is recorded as an attempt. If it repeats, the step stops, and the cause is reported to the user. |

<!-- /generated -->
## 3. Method as run

**Machine and parameters.** Every run used the user's Mac with uv 0.13.8, git 2.54.0,
`python3` 3.9.6, bash 3.2, CPython 3.13.18 in the project environment, and base `main` at
c7a225b (header of `runs/ci_local/2026-12-01/green-v9.log`). The step has no frozen values,
data files or jobs.

**Commands (rebuilt).** No file records a command line, and an unrecorded wrapper printed
the `exit=<code> seconds=<n>` line of each log. The block is rebuilt from the step record and
`docs/plan/ci.md`. Each broken commit has 1d248be as parent
(`git log -1 --format=%p`) and was made with `git commit --no-verify`, because the pre-commit
hook refuses a lint error.

```bash
# rebuilt; the registered runs on the final script, in this order
git switch step/1-ci-local   && bash tools/ci_local.sh   # green, 1d248be
git switch ci-red/1-lint-v9  && bash tools/ci_local.sh   # red A, 9e59c66: unused import in tests/test_ledger.py
git switch ci-red/1-test-v9  && bash tools/ci_local.sh   # red B, 9992ffb: value = int("1"); assert value == 2
```

The script runs, in a temporary worktree of HEAD, the 16 steps that `tools/ci_plan.py`
derives from `ci.yml`: 14 in mode `pr`, 13 in mode `push` (`green-v9.log`, `main-push.log`).
The three runs were repeated on all nine script versions (section 4).

**Deviation:** the registered red B input, `assert 1 == 2`, stopped at Types (attempt
`2026-12-01-8debae`). Later red B runs used `value = int("1")`, `assert value == 2`, so
they do not test the registered input (record, Amendments 3).

**Deviation:** since ba28809, after review 3, the script derives its commands from `ci.yml`
and runs them in a fresh worktree, where the registration describes 14 restated commands in
the caller's tree (Amendments 4). Checks 3 and 13 became steps 3/16 and 15/16.

**Deviation:** the script no longer prints `-dirty`, so the criterion "a PASS line without
`-dirty`" cannot fail; the record reads it as "exit 0 and a PASS line that holds the commit"
(Amendments 1). Every log from ba28809 on starts with `note: the working tree has changes`,
although the registration specified a clean branch; by design those changes do not reach the
run.

**Deviation:** the registration expects 12 checks on `main`; the scripts ran 13 (Amendments 2).

**Deviation:** after the acceptance, a4a22aa replaced `UV_NO_CONFIG=1` with an empty
`XDG_CONFIG_HOME` (Amendments 5). 1d248be holds no `.python-version` and no uv configuration
(`git ls-tree 1d248be`, `git show 1d248be:pyproject.toml`), so the registered runs were most
likely unaffected (`not-verified`).

## 4. Results

**Run history.** There are no ledger rows. Each run cell holds exit code, stopping step and
the `seconds=` time, from
`grep -E "^FAILED: |^CI-LOCAL PASS|^exit=" <log>` on `green-`, `red-lint-` and `red-test-`
logs (`2026-11-30/*-v2.log`, `2026-12-01/*-v3.log` to `*-v9.log`). The 92c5cf2 row comes
from the step record, because its logs are in the untracked `.scratchpad/ci/`. Commit times
(2026) are from `git log --date=iso`.

| Script | Commit time | Change (cause) | Green | Red A | Red B (second input) |
| --- | --- | --- | --- | --- | --- |
| 92c5cf2 | 11-30 23:36 | Commands restated, caller's tree | 0, PASS, 37 s | 1, Lint, 0.2 s | 1, Tests, 22 s; registered input: 1, Types, 0.5 s |
| b9d7934 | 11-30 23:49 | Tree state read twice (reviews 1, 2) | 0, PASS, 34 s | 1, Lint, 1 s | 1, Tests, 22 s |
| ba28809 | 12-01 00:06 | Fresh worktree; commands from `ci.yml` (review 3) | 2, Sync, 51 s; again: 1, Tests, 23 s | 2, Sync, 47 s; again: 1, Lint, 1 s | 1, Tests, 22 s |
| 204eb1f | 12-01 00:10 | No marker variable | 0, PASS, 35 s | 1, Lint, 1 s | 1, Tests, 23 s |
| add26dd | 12-01 00:32 | Runner and files compared with HEAD (reviews 4, 5) | 0, PASS, 42 s | 1, Lint, 1 s | 1, Tests, 25 s |
| 99e51cf | 12-01 01:07 | Push base; repository `PATH` (reviews 6, 7) | 0, PASS, 48 s | 1, Lint, 1 s | 1, Tests, 28 s |
| c82f845 | 12-01 01:31 | Virtual-environment `PATH` (review 8) | 0, PASS, 52 s | 1, Lint, 1 s | 1, Tests, 29 s |
| a951e95 | 12-01 02:01 | Own `PATH` for steps (review 9) | 0, PASS, 57 s | 1, Lint, 2 s | 1, Tests, 33 s |
| 1d248be | 12-01 02:24 | Steps' bash recorded (review 10) | 0, PASS, 66 s | 1, Lint, 1 s | 1, Tests, 37 s |

On 1d248be the PASS line is `CI-LOCAL PASS 1d248be01e3e… base=main@c7a225b5757d… mode=pr
steps=14/16 … venv_python=3.13.18 …`, ruff reported `Found 1 error.` for red A, and pytest
reported `FAILED tests/test_ci_red.py::test_ci_red - assert 1 == 2` for red B
(`green-v9.log`, `red-lint-v9.log`, `red-test-v9.log`). The closing commit 431895f holds the
same code (`git diff --stat 1d248be 431895f -- tools tests .github src` prints nothing). Of
the 30 runs, no red run ended with exit code 0. The red B input is the same blob, b973b92, on
every version (`git show df756c0`, `git show 9992ffb`).

**Failed and uninterpretable runs.** At ba28809, two runs stopped at Sync on a connect timeout
to `pypi.org` (`green-v3.log`, `red-lint-v3.log`; attempt `2026-12-01-28b32a`). The repeated
green run stopped at Tests on a defect of the script that 204eb1f fixed
(`green-v3-retry.log`). `2026-11-30/redA2-invalid-uncommitted.log` ends with `exit=1
seconds=1796111485`; the time cannot be interpreted, and the record declares the run
invalid (uncommitted tree).

## 5. Analysis

<!-- generated:verdict -->
Verdict: **contradicted** (from the step record).

The state of each assumption, as the record's analysis gives it:

| Assumption | State | Observation |
| --- | --- | --- |
| A1. Every check passes on the content of `main` | held | Every green run passed on a branch that holds `main` plus the step's files; no check failed outside a deliberate break or a defect of the script |
| A2. uv resolves and syncs from `uv.lock` with internet access | held, with one transient failure | Two runs at ba28809 failed at Sync on a connect timeout to pypi.org; the next runs passed (attempt `2026-12-01-28b32a`) |
| A3. The tools run under the system `python3` 3.9.6 | held | Every PASS line since add26dd records `python3=3.9.6`; since 99e51cf also `python3_path=/usr/bin/python3`; the tool steps passed. The project's own steps run under the venv Python 3.13.18 that uv selects, which the registration did not consider |
| A4. The base checks accept a local base | held | Steps 10 to 12 passed with the base `main`, and since ba28809 with the base commit |
| A5. One run takes less than 5 minutes | held | The longest run took 66 s; a green run takes 34 to 66 s |

<!-- /generated -->
The registration counts "a red run that fails at a check other than the expected one" as a
contradiction, and red run B with the registered input stopped at Types instead of Tests. The
cause was the input, which mypy strict rejects, and not the script, which stopped at the first
failing step as registered (attempt `2026-12-01-8debae`).

A1 held only indirectly: no run used c7a225b alone, and the green runs that passed were on
c7a225b plus the step's files (`green-v4.log` to `green-v9.log`). The Sync timeouts of A2 are
in `green-v3.log` and `red-lint-v3.log`; the longest run of A5 is in `green-v9.log`, and one
log holds a time that cannot be interpreted (`redA2-invalid-uncommitted.log`).

**Not shown:** The runs do not show that `ci.yml` works on GitHub Actions (O8), that other
steps fail through the script, or that the registered red B input reaches Tests (it ran only
on 92c5cf2). They also do not show that the script resists deliberate manipulation (O3,
outside D8 (a)), or that the unreviewed change a951e95..1d248be is free of defects (O5).

## 6. Exploratory analyses

**Exploratory: review rounds; changed the method.** Ten rounds by subagents that did not
write the code caused most script changes in section 4. Counts are rows of the findings
tables in `.claude/reviews/ci-local-2026-12-01.md`; a row can hold several findings.
Command: `awk '/^## /{s=$0} /^\| [0-9]/{split($0,a,"|"); gsub(/ /,"",a[3]);
n[s" "a[3]]++} END{for(k in n) print k, n[k]}' .claude/reviews/ci-local-2026-12-01.md`.

| Rounds | Script | CRITICAL | MAJOR | MINOR |
| --- | --- | --- | --- | --- |
| 1, 2 | 92c5cf2 | 0 | 6 | 2 |
| 3 | b9d7934 | 1 | 4 | 3 |
| 4, 5 | 204eb1f | 0 | 7 | 9 |
| 6, 7 | add26dd | 0 | 4 | 9 |
| 8 | 99e51cf | 0 | 1 | 3 |
| 9 | c82f845 | 0 | 1 | 4 |
| 10 | a951e95 | 0 | 3 | 5 |

The record reports more than 20 ways to a false PASS over all rounds, and no failing step
that ended with exit code 0. The user ended the rounds on 2026-12-01 ("Round cap").

**Exploratory: red runs A2 and C; added information.** Red A2 (c6b0017, a format-only break)
stopped at Lint, exit code 1, 1 s (`red-format-v9.log`), as on all seven scripts from
ba28809. Red C (21b30b1, a test that imports a module that only an ignored folder provides)
stopped at Types, exit code 1, 3 s, while `uv run mypy` in the caller's tree reported
`Success: no issues found in 24 source files` (`red-ignored-v9.log`); the same on all six
scripts from 204eb1f. Only the logs from add26dd on record that the ignored module was
present (record, Result).

**Exploratory: tests and mutations of the script; added information** (record, Result).
`tests/test_ci_local.py` grew from 33 tests at ba28809 to 106 at 1d248be, all passing. At
1d248be, 63 of 65 mutations made a test fail. The survivors remove `--no-filters` from the
runner comparison and the final status check of the worktree (open item O6).

**Exploratory: run time; added information.** The Tests step of red B took 22 s at b9d7934
and 36 s at 1d248be (`FAILED:` lines of `redB-v2.log`, `red-test-v9.log`); the growth of
`tests/test_ci_local.py` is a likely cause (`not-verified`).

**Exploratory: runs after the acceptance; added information.** With later scripts, the
closing commit 431895f passed 14 of 16 steps (`green-final-431895f.log`), and `main` at
7e8305b passed 13 of 16 in mode `push`, the first push-mode run (`main-push.log`). The pin
commit 32e1634 still ran under 3.13.18 because `UV_NO_CONFIG=1` hid `.python-version`
(`green-python312.log`; attempt `2026-12-01-e719cd`); after the fix, a4a22aa ran under 3.12.16
(`green-python312-fixed.log`). These logs have no `exit=` line, so exit codes are
`not-verified`.

## 7. Consequence for the plan

<!-- generated:consequence -->
> | Plan row | Proposal | Reason, from the analysis above |
> | --- | --- | --- |
> | 2 to 6 | keep; each step closes with `bash tools/ci_local.sh` on its clean commit, and its record cites the PASS line | The script is a check that can fail at the expected step (red runs A, A2, B, C). |
> | new, before row 2 | After step 1 is merged, run `bash tools/ci_local.sh` on `main` (mode push) and record the PASS line in `docs/plan/ci.md` | Push mode has no run on this repository. |
> | new, open decision D8 | The threat model of the local CI: (a) it protects against accidental divergence from a clean checkout; deliberate manipulation is out of scope; (b) it also protects against deliberate manipulation, which needs a machine that the author does not control | Ten review rounds found more than 20 ways to a false PASS; most are fixed, and those left in O3 need a deliberate act. Recommendation: (a). |
> | new, open decision D9 | Keep the `ci-red/*` branches as evidence, or delete them once the user accepts this record | Their commits are the evidence of `docs/plan/ci.md`; there is no remote. |
> | new, open decision D10 | Pin the Python of the project's checks (for example a committed `.python-version`), or keep it unpinned and read `venv_python` on each PASS line | Open item O1: a 3.13-only feature passes here and most likely fails on the runner. Step 2 is the first step with project code, so the decision is needed before it. Recommendation: pin, with the version that the user selects. |
> | 2 to 6 | at most two review rounds per step unless a finding is CRITICAL; the rest become open items in the step record | The user's instruction of 2026-12-01, after ten rounds on this step. |

<!-- /generated -->
**Status of the proposals.**

| Proposal | Status | Where recorded |
| --- | --- | --- |
| Rows 2 to 6 close with a local CI PASS | proposed | `PLAN.md` |
| Push-mode run on `main` | done, 7e8305b | `main-push.log`; uncommitted change to `PLAN.md` |
| D8, threat model | accepted: (a) | `PLAN.md` |
| D9, `ci-red/*` branches | accepted, changed: keep `ci-red/1-*-v9` (`PLAN.md` states five; `git branch` lists four) | `PLAN.md` |
| D10, Python of the checks | accepted: (a), 3.12; merged in 7e8305b | `PLAN.md`, `git log` |
| Two review rounds per step | accepted | `memory/PROJECT.md` |

**Re-evaluation against the end goal: no change.** The step computed no ROC AUC, as its
registration expected. Rows 2 to 6 gain a local check that is shown to fail at Lint, Types
and Tests, and through D10 steps 2 to 4 will compute the fold AUCs under Python 3.12.16
instead of 3.13.18 (`main-push.log`, `green-v9.log`). The end goal, data and frozen values
did not change.

## 8. Open questions

| Question | What would answer it |
| --- | --- |
| Does `ci.yml` pass, and fail when broken, on GitHub Actions? | A remote and the procedure in `docs/plan/ci.md`, "This workflow is not trusted yet" |
| Do the steps other than Lint, Types and Tests fail through the script? | One broken commit per step |
| Are a951e95..1d248be and 1d248be..a4a22aa free of defects? | One independent review of each (O5) |
| Why does the mutation that removes `--no-filters` survive? | The probe that the permission system denied, run with permission (O6) |
| Does the run time grow because of `tests/test_ci_local.py`? | The per-test durations of one green run, with `--durations=0` |
| Can the superseded runs be reproduced? Their commits are unreachable (`git cat-file -t 4d29f48` returns `commit`) and their logs untracked (D7). | A decision to tag them before the next `git gc` |
