#!/bin/sh
# What tools/tickets.py and tools/runs.py say about a Slurm job in each end state.
# Usage: job_end.sh <generated project with an approved plan> <empty work folder>
# It works on a copy of the project in the work folder and uses the stand-ins in fakebin/,
# so no scheduler is needed. Run it against a project of the code before the change and
# against one of the code after it: the two outputs are the record in README.md.
set -u
here=$(cd "$(dirname "$0")" && pwd)
work="$2/project"; rm -rf "$2"; mkdir -p "$2"; cp -R "$1" "$work"
export FAKE_SLURM="$2/slurm"; mkdir -p "$FAKE_SLURM/queue" "$FAKE_SLURM/acct" "$FAKE_SLURM/ctl"
export PATH="$here/fakebin:$PATH"
cd "$work" || exit 1
python3 - <<'PY'
import json, pathlib
path = pathlib.Path(".local/environment.json")
record = json.loads(path.read_text())
record["scheduler"]["kind"] = "slurm"
path.write_text(json.dumps(record))
PY
t() { python3 tools/tickets.py "$@" 2>&1; }
r() { python3 tools/runs.py "$@" 2>&1; }
t start 1.2 > /dev/null
tree=$(python3 -c 'import json; print(json.load(open(".local/tickets/1.2.json"))["worktree"])')
job=500
echo "== 1. The message of \`wake\` for each end state that the accounting holds"
for state in "COMPLETED|0:0" "FAILED|1:0" "TIMEOUT|0:15" "OUT_OF_MEMORY|0:125" "CANCELLED by 1000|0:15" "NODE_FAIL|0:0"; do
  job=$((job + 1))
  echo PENDING > "$FAKE_SLURM/queue/$job"
  t pause 1.2 --job $job > /dev/null
  rm "$FAKE_SLURM/queue/$job"; echo "$state" > "$FAKE_SLURM/acct/$job"
  printf '%-22s -> ' "$state"; t wake 1.2 | grep '^MESSAGE' | cut -c1-330
done
echo "== 2. A job that squeue still lists in a state that is an end"
job=$((job + 1)); echo PENDING > "$FAKE_SLURM/queue/$job"; t pause 1.2 --job $job > /dev/null
echo FAILED > "$FAKE_SLURM/queue/$job"; echo "FAILED|2:0" > "$FAKE_SLURM/acct/$job"
t watch --minutes 0
t wake 1.2 | grep -e '^MESSAGE' -e 'still waits' | cut -c1-330
echo "== 3. A cluster without accounting: scontrol answers, and then nothing does"
touch "$FAKE_SLURM/acct_off"
rm -f "$FAKE_SLURM/queue/$job"; t wake 1.2 > /dev/null 2>&1
job=$((job + 1)); echo RUNNING > "$FAKE_SLURM/queue/$job"; t pause 1.2 --job $job > /dev/null
rm "$FAKE_SLURM/queue/$job"; echo "JobId=$job JobState=TIMEOUT Reason=TimeLimit ExitCode=0:15" > "$FAKE_SLURM/ctl/$job"
t wake 1.2 | grep '^MESSAGE' | cut -c1-330
job=$((job + 1)); echo RUNNING > "$FAKE_SLURM/queue/$job"; t pause 1.2 --job $job > /dev/null
rm "$FAKE_SLURM/queue/$job"
t wake 1.2 | grep '^MESSAGE' | cut -c1-400
rm "$FAKE_SLURM/acct_off"
echo "== 4. What the ticket keeps of the job after the wake"
grep -e '"job"' -e '"last_job"' -e '"job_end"' .local/tickets/1.2.json
echo "== 5. The run record of a failed job"
cd "$tree" || exit 1
mkdir -p runs/R1; echo "step 3 of 9, then killed" > runs/R1/log.txt
r plan "Fit the model" --step 1 --where "the cluster" --cost "2 hours" > /dev/null
r start R1 --by "job 601" --job 601 > /dev/null 2>&1 || { echo "(start takes no --job here)"; r start R1 --by "job 601" > /dev/null; }
echo "FAILED|1:0" > "$FAKE_SLURM/acct/601"
echo "-- finish --outcome done, with evidence that exists:"
r finish R1 --outcome done --cost "1 hour" --result "The fit converged" --evidence runs/R1/log.txt
echo "-- finish --outcome done, with evidence that does not exist:"
r finish R1 --outcome done --cost "1 hour" --result "The fit converged" --evidence runs/R1/table.csv
echo "-- finish --outcome failed:"
r finish R1 --outcome failed --cost "1 hour" --result "Killed at step 3 of 9" --evidence runs/R1/log.txt
tail -1 memory/runs.jsonl
echo "== 6. The scheduler commands that the tools ran"
sed 's/ -j [0-9_]*//; s/ job [0-9_]*//' "$FAKE_SLURM/calls.log" | sort | uniq -c
