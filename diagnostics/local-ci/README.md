# The CI steps on one machine, for a project without a remote

Step 1 of every plan shows that the checks fail on a broken commit. The template accepted "the
local script instead" when the repository has no remote, but no such script existed. A trial
of `/plan-project` on a project without a remote found this on 2026-12-15: the agent had to
plan its own script. This folder records the fix. It is not copied into generated projects.

## What `tools/local_ci.py` does

It reads the steps from `.github/workflows/ci.yml` and runs those that a push runs, in order, in a
temporary clone of the last commit. It stops at the first step that fails and names it.

| Choice | Reason |
| --- | --- |
| The steps are read from the workflow | A second list of the checks would differ from the first one sooner or later |
| It runs on a clone of the last commit | A file that was never committed would otherwise hide a failure that CI shows |
| It refuses a workflow that it cannot run as CI would | A step that is left out without a word would look like a pass |

## Checks

| Check | Result |
| --- | --- |
| A generated project without a remote, first commit | Every step passed |
| The same project after a commit that breaks the contract registry | It failed at "Contract registry is current", as expected |
| A break that is not committed | Not seen, and the output says how many changes were left out |
| Six workflows with a setting, a condition or a format that it does not know, and a missing and an empty workflow | Each is refused with its reason |

The tests are `test_local_ci_*` in `template/tests/test_tools.py`, and
`test_a_project_without_a_remote_sees_its_checks_pass_and_then_fail` in `tests/test_generate.py`.

## Limits

- A pass holds for this machine and its operating system. The CI service runs Linux.
- The steps that only a pull request has do not run. They compare records with the base branch,
  and pre-commit runs most of these checks on each commit.
- It needs `bash`, `git` and `uv`.
