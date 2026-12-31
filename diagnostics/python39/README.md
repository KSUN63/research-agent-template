# The hooks and tools under Python 3.9

This folder records the fix of finding 1 of `diagnostics/independent-review/`. The owner asked
for the fix on 2026-12-30 and chose to keep Python 3.9 as the oldest `python3` that the setup
guides allow. Python 3.9 is the `python3` of the macOS developer tools.

## What was wrong

Claude Code starts each hook of a generated project as `python3`, which is the interpreter of
the machine and not the interpreter that `uv` installs for the project. Three lines used
features that came with Python 3.10.

| File | Line before the fix | Effect under Python 3.9 |
| --- | --- | --- |
| `.claude/hooks/_shell.py` | `from itertools import pairwise` | Every hook imports this module through `_common.py`, so every hook stopped with an `ImportError` and exit code 1. Claude Code treats exit code 1 as an error that does not block, so the tool call went on. |
| `tools/plan_steps.py` | `dict(zip(names, found, strict=True))` | A tool that reads a `## Tickets` table with at least one line stopped with a `TypeError`. |
| `tools/memory.py` | `dict(zip(keys, h, strict=True))` | `memory.py search --json` stopped with a `TypeError`. The review had not found this line. |

Two causes let the lines in. The lint settings of a generated project gave ruff the Python
version of the project as its target, so ruff asked for `strict=` in every `zip` call and for
`pairwise`. The tests started every hook and tool with `sys.executable`, which is the
interpreter of the project, so no test ran them under the interpreter of the machine.

## What changed

1. The three lines use forms that Python 3.9 has. In both `zip` calls the two sides have the
   same length by construction, so `strict=True` checked nothing that could fail.
2. `pyproject.toml` gives ruff a Python 3.9 target for `tools/` and `.claude/hooks/`. Ruff then
   asks for no newer form in those folders and reports newer syntax as an error. One `noqa`
   comment in `tools/verify.py` that worked around the old setting is gone.
3. The tests take the interpreter of the hooks and tools from `tests/tools_python.py`. It is the
   interpreter that the variable `TOOLS_PYTHON` names, and the interpreter of the tests without
   the variable. `tests/test_cleanup.py` keeps the interpreter of the project for
   `tools/baseline.py`, which needs ruff and mypy.
4. One new test loads every file of `tools/` and `.claude/hooks/` under that interpreter, so a
   file that no other test starts is covered against a failure at import.
5. In `tests/test_generate.py` of this repository, one of the three generated projects runs its
   suite with `TOOLS_PYTHON` set to a Python 3.9, which `uv` installs when the machine has none.
   A second test fails when `SETUP.md` or `SETUP-EXISTING.md` names another oldest version than
   the one that is tested.

## How it was tested

`run_under.py` generates a project from a clean clone of the current commit, and runs its test
suite with the hooks and tools started under the interpreter that it is given. With
`--code-from <commit>` it first puts back the hooks and tools of an older commit.

```bash
python3 diagnostics/python39/run_under.py --python /usr/bin/python3 --code-from 6b66af4
python3 diagnostics/python39/run_under.py --python /usr/bin/python3
```

Both runs used Python 3.9.6, the `python3` of the macOS developer tools, on 2026-12-30. The
outputs are in `before.txt` and `after.txt`.

| Run | Hooks and tools | Result |
| --- | --- | --- |
| Before | Those of commit `6b66af4`, which is `dev` before the fix | 273 of 829 tests failed: 105 in `test_hooks.py`, 44 in `test_locks.py`, 107 in `test_tickets.py`, 16 in `test_tools.py` and 1 in `test_verify.py`. |
| After | Those of the fix | 0 of 829 tests failed. |

The one failure in `test_verify.py` is not a Python 3.9 failure. Its probable cause is the old
`noqa` comment in `tools/verify.py`, which ruff reports as unused under the new lint target. A
separate run showed that ruff reports this, and the failing test itself was not examined.

Each of the three lines was also put back alone, in a generated project. With only the line of
`plan_steps.py` put back, at least three tests failed, among them
`test_plan_map_lists_the_tickets_of_a_row`. With only the line of `memory.py` put back,
`test_memory_records_a_failure_and_finds_it` failed. The existing tests therefore catch each
line once they start the tools under Python 3.9. These two runs were read from the last lines
of their output, so the full counts were not recorded.

Four further checks passed on the commit of the fix.

- The three generated projects of `tests/test_generate.py` passed all their checks, and one
  of them ran its suite with `TOOLS_PYTHON` set to Python 3.9.6. The run took 5 minutes and 38
  seconds on this machine with the three projects in parallel.
- The test of the guides passed.
- With `TOOLS_PYTHON` unset, the hooks and tools start under the interpreter of the project as
  before, and the other two generated projects ran in that way.
- Five hooks that the review had started by hand under Python 3.9.6 now answer. The three
  guards block an event without input with exit code 2, as designed, and `stop_gate.py` and
  `session_start.py` end with exit code 0. Before the fix all five ended with exit code 1.

## What this does not cover

- The tests show that the tested behavior works under Python 3.9. A line that no test reaches
  can still use a newer feature of the standard library. Ruff checks the syntax of a version and
  not which functions the version has. mypy 2.5 no longer accepts Python 3.9 as a target, so it
  cannot close this gap.
- A hook that stops with an error still does not block the tool call. The fix removes the known
  cause, and a hook that fails for another reason is passed over in the same way. Open
  decision 8 of `plan.md`, which the pull request of the review adds, names this as the part
  that remains.
- No live Claude Code session ran. The hooks were started as a session starts them, by a
  subprocess with the event on standard input.
