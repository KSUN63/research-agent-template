# Approval by the user (item L39 of `plan.md`)

This folder records the work on item L39: making the user's approval of a step something
that an agent cannot produce by itself. It is a record of what was tried, and it is not a
plan.

State on 2026-12-30: the design is proposed and waits for the owner's choice. Nothing under
`template/` has changed yet.

## What is here

| File | Content |
| --- | --- |
| `proposal.md` | The design proposal. Part A says what one approval covers: a task with an endpoint, after the owner's request of 2026-12-30. Part B gives three options for where an approval lives and the routes that each one closes. The page ends with the five decisions that we ask for. |
| `replay.py` | A script that replays the eight routes of section 2 of `diagnostics/independent-review/README.md` in a generated project and prints which are open. It uses the helper `lib.py` of the review's registration probes. |
| `before.txt` | The output of `replay.py` on `dev` at commit 4ae1e12, before any change. |

## The result before the change

We generated a project from a clean clone of `dev` at 4ae1e12 and ran `replay.py` with
Python 3.12. The script splits the eight routes into 16 parts, and all 16 were open. The
table at the end of `before.txt` lists them.

The script counts a part as open when the agent ends with an approval, an acceptance or an
exception that the project's own tools believe. The agent acts only through calls that the
project's PreToolUse hooks let pass. No live Claude Code session ran.

## How to run the replay again

```bash
git clone <this repository> clean && cd clean
uvx copier copy --defaults --vcs-ref HEAD -d project_name=Trial -d package_name=verify_me \
    -d "end_goal=State X is reached at a cost below Y on system Z." \
    -d "author_name=A. Author" -d author_email=a@example.org . ../trial
python3.12 diagnostics/approval-by-user/replay.py ../trial ../replay-work
```

The clean clone is needed because `copier copy --vcs-ref HEAD` fails in a checkout that has
a linked worktree (item L50).
