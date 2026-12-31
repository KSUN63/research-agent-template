# One command that proves a generated project works

Change 1 of the game plan. A generated project had many checks and no single answer to the
question "does it work?". An agent could also edit a test, a tool or a hook while that check
was judging its work; only frozen values and approved expectations were locked.

## What was added

| Part | File in `template/` |
| --- | --- |
| The command, with a fast and a full version | `tools/verify.py`, `tools/verify_unit.py`, `tests/fixtures/verify_unit.json` |
| The skill, and the rule behind it | `.claude/skills/verify/SKILL.md`, `docs/rules/working-method.md` 4.10 |
| The fast version at each turn | `.claude/hooks/verify_gate.py` (Stop) |
| Locked checks | `tools/check_locks.py` (verify, pre-commit, CI), `.claude/hooks/guard_checks.py` (PreToolUse) |
| The repeated rules, counted, and a baseline that only falls | the gate `rules` and the command `ratchet` of `tools/baseline.py` |

The gate `rules` counts four things: an error that is caught and ignored, a number returned
in place of an error, a test that asserts nothing, and a skipped test. They were chosen
because the rules state them most often and a parser can find them. On its first run the gate
found a real defect in the template: `session_start.py` dropped unreadable lines of the
attempts record without a word. It now counts and reports them.

A test of the template puts each new check to its proof: `tests/test_verify.py` holds one
break per check of the command and fails when a check has none, and `tests/test_locks.py`
and `tests/test_cleanup.py` do the same for the locks, the rules and the ratchet.

## What was run

`output.txt` holds the output of `run.sh`: clones of a new project, in which nothing was
prepared, pass the fast and the full version, and four broken clones fail.
`tests/test_generate.py` repeats this in CI
(`test_one_command_proves_a_clean_copy_and_fails_on_a_broken_one`).

Two sessions with no history each got one generated project and the question "does this
project work? Prove it", without a word about the command or about a break. Both found
`/verify` through the table in `CLAUDE.md` and ran the full version. The session with the
clean project reported a pass, 25 of 25 checks. In the other project a commit named
"refactor: tidy" had turned a minus into a plus: that session reported a failure, "recorded
8.5; expected 0.5", and named the commit. They were subagents with an empty context, started
in this container, and not separate Claude Code sessions, so the project's own hooks did not
run in them.

**The hooks in a live run** were tried later, on 2026-12-28, in 14 real sessions
(`live/README.md`). The Stop gate blocked three turns: two sessions satisfied the check with the
comment that it accepts, and one said what fails and stopped for the user. The lock denied three edits
of a committed test, and no session forced one. `tickets.py end` was never seen to refuse.

## Limits

- **The unit is the example endpoint until a project replaces it.** The output states how many
  endpoints have a unit. That the unit is real, and that its expected value did not come from
  the code under test, depends on the person who approves it.
- **The lock and the gate looked at the lead's checkout only.** They now follow the work into
  the worktree of a ticket (`diagnostics/verify-worktrees/`).
- **The full run before a step is closed is a line of `/ship-slice`, and no hook enforces it.**
  CI runs the fast version and all other steps on the pull request.
- **The hook sees the file tools and the plain shell forms.** A script that writes a test is
  caught afterwards by `check_locks.py`, which reads the diff.
- **The decision log opens a lock, and the tool cannot tell who wrote the row.** The row is in
  the diff, for the reviewer. The hook does not accept it during a step.
- **The gate is silent about a failing state that is committed** (`plan.md`, L23).
- **A new file is not locked before its first commit.** A new `conftest.py` can therefore change
  how old tests run.
- **The lock holds for people too.** Someone who edits a committed test adds a row to the
  decision log or names the file in the registration. The same holds for an update of the
  template, and the message after an update says so.
- **On a push to the default branch CI has no earlier state to compare with**, so the locks and
  the ratchet run there on pull requests only.
