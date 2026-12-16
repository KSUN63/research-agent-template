#!/usr/bin/env bash
# Make a project in which /onboard is finished, so that a fresh agent can try /plan-project.
# Usage: make_trial.sh <clone of this repository with the branch to try> <new folder>
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
clone="$(cd "$1" && pwd)"
uvx copier copy --defaults --vcs-ref HEAD -d project_name="Faster Log Search" \
  -d end_goal="A small index makes searching a folder of log files faster than reading every file, without missing a match." \
  -d domain=general -d author_name="T. User" -d author_email=t@example.org "$clone" "$2"
cd "$2"
git init -q
uv sync -q --all-extras
python3 "$here/fill_onboarding.py"
mkdir -p .local
python3 tools/environment.py template |
  sed -e 's/"kind": "not-verified"/"kind": "none"/' \
      -e 's/"machine": "not-verified"/"machine": "this computer"/' > .local/environment.json
python3 tools/environment.py check
git add .
git -c user.name=t -c user.email=t@example.org commit -qm "chore: generate, and record the plan of the user"
