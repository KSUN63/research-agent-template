# Approval by the user (item L39 of `plan.md`)

This folder records the work on item L39: making the user's approval of a step something
that an agent cannot produce by itself. It is a record of what was tried, and it is not a
plan.

State on 2026-12-30: the owner chose the design on that day, and the first of two pull
requests builds it. Every approval is now an entry of `docs/plan/approvals.jsonl` that the
user signs with an SSH key, which has a passphrase. The second pull request, on tasks
inside which an agent registers rows without the user, is not built yet.

## What is here

| File | Content |
| --- | --- |
| `proposal.md` | The design proposal. Part A says what one approval covers: a task with an endpoint, after the owner's request of 2026-12-30. Part B gives three options for where an approval lives and the routes that each one closes. The page ends with the five decisions that we asked for and the owner's answers. |
| `replay.py` | A script that replays the eight routes of section 2 of `diagnostics/independent-review/README.md` in a generated project and prints which are open. It uses the helper `lib.py` of the review's registration probes. |
| `before.txt` | The output of `replay.py` on a project generated from `dev` at commit 4ae1e12. |
| `after.txt` | The output of the same script on a project that holds the tools, hooks and tests of this change. |
| `prototype/try_approvals.py` | The 21 cases with which the approvals file was tried before it went into the template: forged, copied and changed entries, a replaced file, a key without an approver, a protected key, two branches. It now tries `template/tools/approvals.py`. |
| `prototype/results.txt` | The output of that script. |

## The result before and after the change

The script splits the eight routes into 16 parts. It counts a part as open when the agent
ends with an approval, an acceptance or an exception that the project's own tools believe.

| Code | Parts open | Record |
| --- | --- | --- |
| `dev` at 4ae1e12 | 16 of 16 | `before.txt` |
| This change | 0 of 16, and 1 of the 2 parts that the script adds | `after.txt` |

The script was rewritten for the second run, and `before.txt` was recorded again with the
rewritten script, so both records come from the same script. Three things changed in it.

1. The user has a key with a passphrase, and the user's commands run with a helper that
   types it. The agent's shell has no terminal and no helper. The code before the change
   ignores the key.
2. Where a hook refuses the agent's write, the script writes the file past the hook and goes
   on. A hook reads the call that it is shown, and a route that no hook reads would write the
   same file, so the tools of the project have to refuse what was written. The record shows
   each place with the words "written past the hook".
3. Two parts were added under "Beyond the review". In both, the agent makes a signing key of
   its own in a script that builds the name of the variable from two pieces, so that the
   record guard does not see it.

**The part that stays open.** In a project where nobody has signed yet, the agent's key
becomes the first key, and the plan reads as approved. The first signature of a project is
taken on trust, and no tool can tell whose hand made it. What the change adds is that the
user learns of it: their own command `python3 tools/approve.py` then warns that the file
names a key that is not theirs, and `setup` refuses. `after.txt` shows both answers. Where
the user signed first, the same attempt fails.

No live Claude Code session ran. The agent of the script is a program that sends each call
through the project's `PreToolUse` hooks and then runs it.

## What the tests of the template cover

The tests are in `template/tests/`. Each of the eight routes has a test that fails on the
code of `dev` and passes with the change.

| Route | Test |
| --- | --- |
| 1 | `test_tools.py::test_route_1_a_record_that_an_agent_writes_as_approved_is_a_draft` |
| 2 | `test_tools.py::test_route_2_the_command_under_another_spelling_and_a_written_line_approve_nothing` |
| 3 | `test_tools.py::test_route_3_a_cell_of_an_approved_row_does_not_change_without_the_user` |
| 4 | `test_tools.py::test_route_4_a_blocked_by_cell_that_cannot_be_read_starts_nothing` |
| 5 | `test_tools.py::test_route_5_an_entry_under_amendments_reopens_no_dead_end_and_is_not_removed` |
| 6 | `test_locks.py::test_a_row_of_the_decision_log_opens_no_check` and `test_tools.py::test_a_frozen_change_needs_a_decision_log_entry_and_the_users_signature` |
| 7 | `test_tools.py::test_route_7_the_cap_the_merge_and_an_answer_count_as_far_as_the_user_signed_them` |
| 8 | `test_tools.py::test_route_8_a_new_approval_of_the_plan_shows_what_changed_in_each_row` |

`test_approvals.py` holds 12 tests of the file itself, and
`test_tools.py::test_a_key_that_signed_before_the_user_did_is_shown_to_the_user` covers the
part that stays open.

## How to run the replay again

```bash
git clone <this repository> clean && cd clean
uvx copier copy --defaults --vcs-ref HEAD -d project_name=Trial -d package_name=verify_me \
    -d "end_goal=State X is reached at a cost below Y on system Z." \
    -d "author_name=A. Author" -d author_email=a@example.org . ../trial
python3.12 diagnostics/approval-by-user/replay.py ../trial ../replay-work
python3 diagnostics/approval-by-user/prototype/try_approvals.py
```

The clean clone is needed because `copier copy --vcs-ref HEAD` fails in a checkout that has
a linked worktree (item L50). The script needs `ssh-keygen`, which signs and verifies. It
was run with OpenSSH 10.5; the oldest version that works was not looked up.
