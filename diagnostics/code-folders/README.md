# The gates watch the declared code folders

The stop gate, the phase and step gate, and the session start watched `src/` alone. A
project whose code is in another folder, as an adopted project often is, was never gated or
reviewed: the stop gate found no changed file and returned clean (rule 4.6). Section 10 of
the release plan listed this as the first defect that the `sar-explore` trial found, and the
trial's first run confirmed it on 2026-12-11.

## The fix

A project lists its code folders in `pyproject.toml`:

```toml
[tool.research-agent]
source = ["src", "mypackage"]
```

`CodeFolders` in `template/.claude/hooks/_common.py` reads the table with the standard
library, because the hooks run under the system Python, which may lack `tomllib`. Without
the table the hooks watch `src/`, and the session start says that no folder is declared. A
listed folder that does not exist is reported by the stop gate and the session start as
`not-verified`, instead of being passed over. A generated project lists `src`, and `/adopt`
asks the user which folders to list.

## Checks

| Test in `template/tests/test_hooks.py` | Fails when |
| --- | --- |
| `test_stop_gate_watches_a_declared_code_folder_outside_src` | A changed file in a listed folder other than `src/` does not block the turn |
| `test_phase_gate_denies_an_edit_in_a_declared_code_folder` | An edit in a listed folder is not denied before setup, or an edit in an unlisted `src/` is |
| `test_a_declared_code_folder_that_does_not_exist_is_reported` | The stop gate or the session start is silent about a listed folder that does not exist |

## Results on 2026-12-11

All three tests failed on the hooks before the fix and pass after it. In a generated project,
`tests/test_hooks.py` and `tests/test_tools.py` pass, and the 13 template tests pass in 147
seconds. Not run: the fix on the `sar-explore` copy, whose hooks are shared with a session
that is running a step.
