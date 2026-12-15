# One-line setup through an agent

`SETUP.md` at the root of the repository tells a fresh Claude Code session how to set up a
new project, and the README gives the line that the user pastes to start it. This folder
records how both were tested before they were merged. It is not copied into generated
projects.

## Test 1: the commands of steps 3 and 4, scripted

`run_steps.sh <empty folder>` runs steps 3 and 4 of `SETUP.md` with an answers file whose end
goal holds an apostrophe and double quotes. `run_steps.out` holds the recorded output.

| Check | Result |
| --- | --- |
| Copier generates from GitHub `main` with `--data-file` | exit 0, `_commit: v0.0.1-41-g9556025` |
| `git init`, `uv sync --all-extras`, `uv run pre-commit install` | exit 0 each |
| The first commit passes every pre-commit hook of the new project | exit 0, and the tree is clean after it |
| `uv.lock` and `.copier-answers.yml` are in the commit | both tracked |
| The quotes in the end goal survive | the answers file and `CLAUDE.md` hold them unchanged |

The first version of the script wrote its log inside the new project, so `git add .` staged
the log and the commit failed. The log now goes to a `mktemp` file. The defect was in the
script, not in `SETUP.md`.

## Test 2: a fresh agent follows the line

A subagent with none of the template session's context was given the line, with the local
path of `SETUP.md` in place of the GitHub address, and a fixed set of user replies. It
reported each question it would ask, each command and its exit code, the hand-over message,
and each place where `SETUP.md` was unclear.

Result: [RESULT NEEDED: the subagent's report]

## Not tested

- The line itself, with the GitHub address, in a real new Claude Code session. That needs
  `SETUP.md` on `main`, so it is tried after the push.
- Step 5, the push to GitHub, because it needs the user's repository and word.
- Linux. Both tests ran on macOS.
