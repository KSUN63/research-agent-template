# Fresh-use check of 2026-12-11

An independent reviewer, which had not written the template and was not told what to expect,
cloned `main` at 74e1465 from GitHub and followed `README.md` and `ONBOARDING.md` (Case 2, a
new project) as written. Its question was whether a new user can start a project with the
template. This file records what it found and what was changed.

## Findings and their fixes

| # | Severity | Finding | Fix |
| --- | --- | --- | --- |
| 1 | Critical | `uvx copier copy gh:…` without `--vcs-ref` takes the latest tag, `v0.0.1`, which lacks `/adopt`, `/notebook` and five tools that `ONBOARDING.md` uses | Every copy and update command in both guides and the generated README names `--vcs-ref main`, with one line on why |
| 2 | Major | `ONBOARDING.md` told the user to run `approve` before every step; a row locked by the approved plan refuses it | Step 4 explains both routes of 5.8 |
| 3 | Major | `/work`, `/reevaluate`, `/ship-slice` and 5.3 said the next step waits for every acceptance; 5.8 says a `confirmed` record does not hold up the next step | The four texts now follow 5.8 |
| 4 | Major | The phase gate ended setup when `.local/environment.json` existed, even as `{}` | `phase()` runs `environment.py check`; new test |
| 5 | Major | The chemistry writing-style rule held one real project's examples | Rebuilt from the general rule, keeping only examples of the field |
| 6 | Major | `ARCHITECTURE.md` listed two import rules that `pyproject.toml` did not hold | Both rules added; each fails `lint-imports` on a forbidden import |
| 7 | Major | `/onboard`'s closing commit left out `prior-work.md` and `README.md` | Added, with `pyproject.toml` when `/adopt` listed the code folders |
| 8–16 | Minor | `/register-step` description, the template's own figure how-to shipped to every project, the empty `.claude/reviews/` folder, the claim that CI runs every check, the Python prerequisite, the Copier question list, the tools row, the PR checklist, one project's structure path | Each corrected |
| 17 | Minor | The worked example in `ONBOARDING.md` cites a private project | Left as is: the root `CLAUDE.md` allows it there |

The map check that failed for ever on a superseded attempt entry, found in the sar-explore
copy, is fixed in the same change (`notebook.py`, new test).

## Checks run on the changed template

| Check | Result |
| --- | --- |
| New phase-gate test against the old hook | Failed, as expected |
| New map-check test against the old tool | Failed, as expected |
| Generated project: `lint-imports`, ruff, ruff format, mypy, `step_record.py`, `report.py`, `notebook.py`, `task_queue.py` checks, `contracts/selftest.py` | All exit 0 |
| `lint-imports` with `endpoints` importing `ledger`, then `provenance` importing `contracts` | 1 broken each time |
| Generated project: `pytest -m "not compute and not local_data"` | 151 passed |
| `tests/test_generate.py` | 13 passed in 148 s |
| grep of `template/` for the trial project's names | No match |

Not checked: the hooks inside a real Claude Code session, the generated CI on GitHub, and
Case 1 (an existing folder) end to end.
