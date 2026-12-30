#!/bin/bash
# Usage: check_python39.sh <template repository>
# Runs five hooks of the template under the system Python and prints the last line and exit code.
# It then prints where three settings of the machine record are read.
repo="$1"
cd "$repo/template/.claude/hooks" || exit 2
/usr/bin/python3 --version
for h in guard_checks.py guard_frozen.py guard_step_record.py stop_gate.py session_start.py; do
  out=$(echo '{}' | /usr/bin/python3 "$h" 2>&1)
  code=$?
  echo "$h: exit $code: $(echo "$out" | tail -1)"
done
cd "$repo" || exit 2
echo "--- sacct in tools and hooks"
grep -rn "sacct" template/tools template/.claude/hooks | head -5
echo "--- files that name the submit limits"
grep -rln "agent_may_submit\|max_concurrent_jobs\|max_walltime_hours\|partitions_allowed" template
echo "--- readers of runs_root"
grep -rn "runs_root" template --include=*.py | head -6
echo "--- python in CI"
grep -n "python" .github/workflows/ci.yml template/.github/workflows/ci.yml.jinja | head -8
