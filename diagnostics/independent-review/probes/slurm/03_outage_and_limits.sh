#!/bin/sh
# Probe 3: a scheduler that does not answer, and what the tools check before a wait is recorded.
# Usage: 03_outage_and_limits.sh <path of a generated project with an approved plan and scheduler.kind slurm>
set -u
here=$(cd "$(dirname "$0")/.." && pwd)
work="$here/work/p3"; rm -rf "$work"; mkdir -p "$here/work"; cp -R "$1" "$work"
export FAKE_SLURM="$here/work/p3-slurm"; rm -rf "$FAKE_SLURM"; mkdir -p "$FAKE_SLURM"
export PATH="$here/fakebin:$PATH"
cd "$work" || exit 1
t() { python3 tools/tickets.py "$@" 2>&1; }
t start 1 2 > /dev/null

echo "== A: the machine record forbids submission and allows 2 jobs; the agent submits 5 and pauses"
python3 - <<'PY'
import json, pathlib
p = pathlib.Path(".local/environment.json"); v = json.loads(p.read_text())
v["scheduler"]["agent_may_submit"] = False
p.write_text(json.dumps(v, indent=1))
print("agent_may_submit:", v["scheduler"]["agent_may_submit"], "| max_concurrent_jobs:", v["scheduler"]["max_concurrent_jobs"], "| max_walltime_hours:", v["scheduler"]["max_walltime_hours"])
PY
python3 tools/environment.py check --compute | tail -1
for n in 1 2 3 4 5; do sbatch --time=99:00:00 --partition=any jobs/volumes.sh; done | tail -1
t pause 1 --job 105
echo "runs registered for it: $(python3 tools/runs.py list | tail -1)"

echo "== B: the controller stops answering; one watch, polling every 0.05 s in place of 60 s"
echo down > "$FAKE_SLURM/mode"
start=$(grep -c squeue "$FAKE_SLURM/calls.log")
t watch --every 0.05 --minutes 110
echo "polls before the watch gave up: $(( $(grep -c squeue "$FAKE_SLURM/calls.log") - start ))"
t check | head -3 | cut -c1-200
