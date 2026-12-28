# Row 0 of a plan

`/adopt` can now propose a row 0 that reorganizes an existing folder before step 1. This
diagnostic checks that the tools on `main` accept a plan row numbered 0.

## How to run it

```bash
git clone -q . /tmp/row0/clone
python3 diagnostics/row-zero/run_row_zero.py /tmp/row0/clone /tmp/row0
```

The script generates a project from the clone with Copier, adds a row 0 above row 1 of the
plan's Steps table, and runs four tools on it. It fails when any of these is true:

| Check | Fails when |
| --- | --- |
| `step_record.py new 0 reorganise` | The command exits non-zero, or `docs/plan/steps/00-reorganise.md` is not written |
| `step_record.py status` | The output does not list the record |
| `notebook.py build` | The page has no node `step-0` |
| `.claude/hooks/session_start.py` | The hook exits non-zero |

## Result on 2026-12-11

All four checks passed. The output is in the tag `v0.0.2`
(`git show v0.0.2:diagnostics/row-zero/output.txt`). The map had nodes `step-0`, `step-1`
and `step-2`, and `step_record.py check` accepted the record. The approval route
(`step_record.py approve`) was not run, because a person runs it.
