#!/usr/bin/env bash
# Runs steps 4 and 5 of SETUP.md into a new folder whose absolute path holds a space, with an
# end goal that holds quotes and a backslash, and prints the result of each step.
# Usage: run_steps.sh <parent folder>
set -u
parent=$(cd "$1" && pwd -P) || exit 2
PROJECT="$parent/setup smoke test"
[ ! -e "$PROJECT" ] || { echo "FAIL $PROJECT exists"; exit 2; }
answers=$(mktemp)
python3 - "$answers" <<'PY'
import json, sys
json.dump({
    "project_name": "Setup Smoke Test",
    "end_goal": 'Method M\'s ranking puts the "true" answer first in 8 of 10 cases (C:\\data).',
    "domain": "computational-chemistry",
    "author_name": "A. Author",
    "author_email": "a@example.org",
    "python_version": "3.12",
    "license": "MIT",
}, open(sys.argv[1], "w"))
PY
log=$(mktemp)  # outside the project, so that `git add .` cannot pick it up
step() { echo "== $1"; shift; "$@" > "$log" 2>&1; rc=$?; tail -3 "$log"; echo "exit $rc"; return $rc; }
step "copier" uvx copier copy --vcs-ref main --defaults --data-file "$answers" gh:KSUN63/research-agent-template "$PROJECT" || exit 1
rm "$answers"
step "git init" git -C "$PROJECT" init -q || exit 1
step "uv python pin" bash -c 'cd "$1" && uv python pin 3.12' _ "$PROJECT" || exit 1
step "uv sync" bash -c 'cd "$1" && uv sync --all-extras' _ "$PROJECT" || exit 1
step "pre-commit install" bash -c 'cd "$1" && uv run pre-commit install' _ "$PROJECT" || exit 1
step "git add" git -C "$PROJECT" add . || exit 1
step "git commit" git -C "$PROJECT" commit -q -m "chore: generate from template" || exit 1
echo "== result"
git -C "$PROJECT" log --oneline -1
echo "tracked: $(git -C "$PROJECT" ls-files uv.lock .python-version .copier-answers.yml | tr '\n' ' ')"
echo "unstaged or untracked: $(git -C "$PROJECT" status --short | wc -l | tr -d ' ')"
echo "environment python: $("$PROJECT/.venv/bin/python" --version)"
grep -n "true" "$PROJECT/CLAUDE.md" | head -1
