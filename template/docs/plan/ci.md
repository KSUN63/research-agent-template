# CI

Per `docs/rules/sequencing.md` 5.2, CI is step 1 of every plan, before any feature work.

## The CI-safe subset

What runs on every pull request and every push to the default branch is what needs **no
accelerator, no model weights, no private dependency, no shared filesystem and no data
file**.

Everything else carries `@pytest.mark.compute` and runs on the compute node. Record where
its result lives in the table below — an unrecorded result is `not-verified`, not a pass.

| Suite | Where it runs | Where its result lives |
| --- | --- | --- |
| the real unit and the fast checks of `tools/verify.py` | CI | the workflow run |
| lint, the repeated rules, types, import boundaries | CI | the workflow run |
| contract registry `--check`, `selftest` | CI | the workflow run |
| tests marked `not compute` | CI | the workflow run |
| large files, data manifest, attempts record, frozen diff | CI | the workflow run |
| tests marked `compute` | compute node | `not-verified` |
| tests marked `local_data` | a machine that holds the data | `not-verified` |

## Findings that existed before the template

A folder that adopts the template records the findings that it already has in
`.baseline.json`, in row 0 of its plan (`/adopt`), so that CI passes from the first push:

```bash
uv run pytest -m "not compute and not local_data" -n auto --maxprocesses 8 \
    --known-failures-out .scratchpad/failing.json
uv run python tools/baseline.py init --failing-tests .scratchpad/failing.json
uv run python tools/baseline.py check     # what CI and pre-commit run
uv run python tools/baseline.py update    # after a fix, writes back the counts that fell
```

The gates compare lint, format, rule and type findings per file and per code, and fail on any
count that differs from the baseline. A rise is a new finding, and a fall must be written
back with `update`, which refuses a rise. The tests that the file lists run as strict
expected failures, so one that starts to pass fails the run until its entry is removed.
Each gate reads its tool's JSON output and refuses a failure that lists no finding. A new
project has no `.baseline.json`, and every finding fails. `baseline.py ratchet` refuses a
count that was raised by hand. When an update of the template adds a gate, record its section
once with `uv run python tools/baseline.py --only <gate> init`.

## This workflow is not trusted yet

Rule 4.6 applies to CI itself: **a workflow is not trusted until it has been seen to go red
on a deliberately broken commit.** Until that has happened, this repository is
`not-verified` on CI, never "passing".

To establish it, once:

1. Branch. Break one thing deliberately — delete a validation line, or bump a contract
   version without regenerating `capabilities.json`.
2. Push and confirm the workflow goes **red**, and that it fails on the step you expect
   rather than an unrelated one.
3. Revert. Confirm green.
4. Record the date and the run URL here.

**Without a remote**, run `python3 tools/local_ci.py` after each commit of steps 1 and 3 in
place of the push. It reads the steps from the workflow file and runs them on a clean copy of
the last commit. Record the last line that it prints in place of the URL. That shows that the
checks can fail. It does not show that they run on a CI service, so run the four steps again
when the project gets a remote.

| Checked | Date | Run | Failed on the expected step? |
| --- | --- | --- | --- |
| Workflow goes red when broken | `not-verified` | — | — |

## Denominator

State it whenever CI status is reported: how many repositories this plan touches, and how
many of them have a trusted workflow. "CI passes" without that denominator is a claim about
one repository presented as a claim about the project.

| Repositories the plan touches | With a workflow | With a *verified* workflow |
| --- | --- | --- |
| 1 | 1 | 0 |

## Credentials

CI credentials are the user's to create and grant. Never commit a token, and never work
around a missing one.
