# The generality hook in a linked worktree

The PreToolUse hook `.claude/hooks/generality.py` takes its root from `CLAUDE_PROJECT_DIR`,
which names the main checkout. A session that works in a linked worktree, such as one under
`.claude/worktrees/`, met three faults on 2026-12-12:

| Fault | Effect |
| --- | --- |
| The hook read the main checkout's log | An entry recorded in the worktree was invisible, and shell commands that named a guarded path were denied |
| A file tool's path was taken relative to the main checkout | A write to `.claude/worktrees/<name>/template/...` was not a guarded path, so it passed without an entry |
| The commit check read the main checkout's staged files | A commit in the worktree was not checked |

The untracked list of private terms exists only in the main checkout, so `check` in a
worktree scanned against no terms and did not say so.

## The fix

`Checkouts` finds the checkout of the same repository (the same `git rev-parse
--git-common-dir`) that holds the written file, or the folder of a shell command: its
leading `cd`, else the event's `cwd`. That checkout's log, paths and staged files decide.
The private terms are read from the checkout and from the main checkout. `check` warns when
it loaded no terms. The CLI commands act on the checkout of the folder they run from.

## Tests

Six tests in `tests/test_generality.py` build a repository with a linked worktree:

| Test | Shows |
| --- | --- |
| `test_an_entry_recorded_in_a_worktree_goes_to_its_own_log` | `add` in a worktree writes the worktree's log, and a shell write there is judged by it |
| `test_a_file_write_in_a_worktree_is_guarded_by_that_worktree` | A file-tool write in a worktree needs an entry in that worktree's log |
| `test_a_command_that_moves_into_a_worktree_is_judged_there` | A leading `cd` into a worktree moves the judgment there |
| `test_a_commit_in_a_worktree_checks_the_files_staged_there` | A commit in a worktree is checked against its staged files |
| `test_the_private_terms_of_the_main_checkout_reach_a_worktree` | The hook and `check` in a worktree use the main checkout's private terms |
| `test_a_scan_without_private_terms_says_so` | `check` warns when no term was loaded |

Against the unfixed hook, these 6 failed and the 12 earlier tests passed. After the fix, 18
passed. The same 18 passed under Python 3.9, which is the system `python3` that runs the
hook on the machine where this was written. Both runs are in the tag `v0.0.2`:

```bash
git show v0.0.2:diagnostics/generality-worktrees/before-fix.txt
git show v0.0.2:diagnostics/generality-worktrees/after-fix.txt
```

Run against the real repository, from the main checkout's hook: a file-tool write to
`template/` in a worktree is now denied without an entry (it passed before), and `check`
run in a worktree loaded the main checkout's terms (it loaded none before).

## Limits

A shell command that names a guarded file in another checkout by an absolute path, without
a leading `cd`, is judged in the session's own checkout. The fix takes effect for a session
only when the main checkout holds it, because the hook runs the main checkout's copy.
