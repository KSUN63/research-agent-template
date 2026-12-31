#!/bin/sh
# Probe 5: a project whose scheduler is not Slurm, and a run that outlives its estimate.
# Usage: 05_other_schedulers.sh <path of a generated project with an approved plan>
set -u
here=$(cd "$(dirname "$0")/.." && pwd)
work="$here/work/p5"; rm -rf "$work"; mkdir -p "$here/work"; cp -R "$1" "$work"
cd "$work" || exit 1
t() { python3 tools/tickets.py "$@" 2>&1; }
setkind() { python3 - "$1" <<'PY'
import json, pathlib, sys
p = pathlib.Path(".local/environment.json"); v = json.loads(p.read_text())
v["scheduler"]["kind"] = sys.argv[1]; p.write_text(json.dumps(v, indent=1))
PY
}
t start 1 > /dev/null
echo "== A: scheduler kinds that the machine record accepts"
for kind in pbs lsf htcondor kubernetes aws-batch; do setkind $kind; printf '%-11s ' $kind; python3 tools/environment.py check 2>&1 | grep -E "FAIL|failures" | tr '\n' ' '; echo; done
echo "== B: on PBS, the wait for job 4242"
setkind pbs
t pause 1 --job 4242
t pause 1 --until "! qstat 4242"
echo "== C: a run that has been running for 30 days against an estimate of 3 minutes"
python3 tools/runs.py plan "Compute the densities" --step 1 --where "the cluster" --cost "3 minutes" > /dev/null
python3 - <<'PY'
import datetime, json
old = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30)).isoformat(timespec="seconds")
with open("memory/runs.jsonl", "a") as log:
    log.write(json.dumps({"id": "R1", "kind": "start", "recorded_at": old, "by": "job 4242"}) + "\n")
PY
python3 tools/runs.py list
python3 tools/runs.py check
python3 tools/waiting.py
