#!/bin/sh
# Probe E. Usage: sh e_system_python.sh <project whose plan holds a line under "## Tickets">
# Runs the plan tools under the Python that `python3` names on this machine, and under 3.12.
cd "$1" || exit 2
for python in python3 python3.12; do
  echo "== $python: $($python --version 2>&1)"
  for tool in "tools/tickets.py next" "tools/step_record.py ready" "tools/plan_map.py check"; do
    out=$($python $tool 2>&1); code=$?
    echo "$tool -> exit $code: $(echo "$out" | tail -1 | cut -c1-110)"
  done
done
grep -n "strict=True" tools/plan_steps.py tools/memory.py
grep -n "system python3" -A1 pyproject.toml
