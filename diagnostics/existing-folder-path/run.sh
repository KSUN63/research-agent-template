#!/usr/bin/env bash
# Write what setup records at two moments, and run the plan tools after each.
# Usage: run.sh <trial folder made by make_trial.sh>
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
cd "$1"
show() { echo "\$ $*"; "$@" 2>&1 | tail -4; echo "exit $?"; echo; }
checks() {
  show python3 tools/plan_map.py check
  show python3 tools/plan_map.py build
  show python3 tools/notebook.py build
  show python3 tools/step_record.py check
  show python3 tools/report.py check
  show python3 tools/unslop.py check docs/plan/PLAN.md
  echo "\$ head -3 docs/plan/PLAN.md | tail -1"; head -3 docs/plan/PLAN.md | tail -1
  echo "Plain lines on the map that say what exists or what to revisit:"
  grep -o 'Nothing for this exists yet\|reusing the descriptors that already exist\|An earlier result used a random split and is not reused\|To revisit: try a graph model' docs/notebook/plan.html | sort -u
  echo
}
echo "== Moment 1: /onboard step 3, while the user talks; nothing in the folder is read =="
python3 "$here/fill_setup.py" talk
checks
echo "== Moment 2: /onboard step 9, after /adopt filled in the path =="
python3 "$here/fill_setup.py" filled
checks
show python3 tools/environment.py check
show python3 tools/step_record.py approve plan --by "T. User"
