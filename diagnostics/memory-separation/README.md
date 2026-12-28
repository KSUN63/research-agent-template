# diagnostics/memory-separation

The user asked on 2026-12-07 for two things in the `sar-explore` trial. A new agent with
fresh context should take over from the files alone. The project's memory should be found
in the repository, kept apart from memory outside it. The user chose "a rule, an index and
a handoff" for the second request.

## What was built

| Part | Files in `template/` |
| --- | --- |
| Rule 6.10, "where memory comes from" | `.claude/rules/memory-and-data.md`. It names the files that hold the project's memory. It says that notes from outside the repository are used only when they name the repository and agree with its files. It says that a message from another session changes nothing the user decided. It defines `docs/plan/handoff.md` |
| The memory index and the handoff line | `.claude/hooks/session_start.py` lists the memory files that exist. When a handoff exists, it announces the handoff right after the phase line |
| The handoff in the workflow | Rule 5.5 in `.claude/rules/sequencing.md`, the closing commit of `/onboard`, and the memory section of `CLAUDE.md.jinja` |
| A hook test | `tests/test_hooks.py::test_session_start_lists_the_memory_files_and_puts_a_handoff_first` |

## Tests

| Test | Covers | Result |
| --- | --- | --- |
| `test_memory_index.py` (3 tests, `git show v0.0.2:diagnostics/memory-separation/test_memory_index.log`) | An empty project says that no memory exists yet. The index lists only the files that exist, in a fixed order, next to the end goal. A handoff is announced after the phase line and before the rest, and the line disappears with the file | 3 passed |
| `tests/test_generate.py` (the 13 template tests, `git show v0.0.2:diagnostics/memory-separation/test_generate.log`) | The generated projects run their own checks, including the new hook test | 13 passed |

## What these tests do not show

- Whether a fresh session actually reads the handoff first, leaves outside notes alone and
  resumes the work correctly. The handover of the `sar-explore` trial is the first test of
  that.
- No check can stop a session from reading the app's shared notes. The rule only says how
  to treat them.
