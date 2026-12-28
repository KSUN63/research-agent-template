# The cleanup row 0 of an adopted folder

`/adopt` now gives every existing folder a row 0 that only cleans up, before any research
row. That row archives superseded plans, handoffs and drafts, and it installs pre-commit. It
also makes CI pass from the first push against a committed baseline of the findings that
already exist.
This diagnostic runs that row on a generated project, end to end.

The change came from a trial adoption, where the reorganization of old plans and the repair
of CI each arrived as an unplanned request late in the work, and CI had never passed. The
trial's own gate parsed the text output of the tools. The gates here read JSON and refuse a
failure that lists no finding, because a text parser can count zero findings without notice
when a tool version changes its wording.

## What was added

| File | Role |
| --- | --- |
| `template/tools/baseline.py` | `check`, `update` and `init` of `.baseline.json`: lint (`ruff check`), format (`ruff format --check`) and types (`mypy`) counted per file and per code from JSON output. Any difference from the baseline fails; `update` writes back counts that fell and refuses a rise |
| `template/tests/known_failures.py` | A pytest plugin, registered in `tests/conftest.py`, that marks each test listed in `.baseline.json` as `xfail(strict=True)`, refuses a listed test that no longer exists, and writes the failing node ids with `--known-failures-out` |
| `template/tools/archive.py` | `move` and `check` of `docs/archive/` and its index. A file that any tracked file outside the planning records still cites is not moved |
| `template/tools/check_large_files.py` | Each line of `.largefiles-allow` must state its reason |
| CI and pre-commit | Lint, format and types run through `tools/baseline.py`. Without `.baseline.json`, every finding fails, as before |

## How to run it

```bash
mkdir -p /tmp/cleanup
python3 diagnostics/adopt-cleanup/run_cleanup.py . /tmp/cleanup
```

The script needs `uvx` and `uv`. It generates a project from the working tree with Copier
and checks thirteen expectations after it adds earlier work to the project. The earlier work
is three old notes that cite each other, a note that a test cites, a module with one lint
finding, one type error and unformatted code, a failing test, and a 1.6 MB results file.

## Result on 2026-12-12

All thirteen expectations held. `git show v0.0.2:diagnostics/adopt-cleanup/output.txt` prints
the run, with the local folders replaced by `<work>` and `<home>`.

| Expectation | Held |
| --- | --- |
| before row 0, the baseline check fails on the earlier findings | yes |
| before row 0, the CI tests fail | yes |
| before row 0, the large file is refused | yes |
| a document that a test cites is not archived | yes |
| a plan that a current note cites is not archived alone | yes |
| the superseded plans and the handoff move together | yes |
| the baseline is recorded | yes |
| the done-condition of row 0 passes | yes |
| a new finding fails | yes |
| update refuses a rise | yes |
| a fixed finding fails until it is written back | yes |
| after update, the check passes | yes |
| a known failing test that passes fails the run | yes |

The first run found one defect of this change: `template/tests/test_cleanup.py` was not
formatted by ruff, so the recorded baseline of the generated project held it. The file was
reformatted and the run repeated.

## What is not covered

- The done-condition's last line, the CI run on the default branch after the merge, needs a
  pushed repository and was not run.
- `archive.py` finds a citation by the whole path from the repository root. A relative link
  and a bare file name are not found.
- The gates were run with ruff 0.14 or later and mypy 1.11 or later, as `pyproject.toml`
  requires. An older ruff makes the format gate refuse with a clear reason, which the unit
  tests show with a stub; it was not run against an older ruff.
