#!/bin/sh
# Probe 1: what tools/tickets.py says about a Slurm job in each end state.
# Usage: 01_job_states.sh <path of a generated project with an approved plan and scheduler.kind slurm>
# It works on a copy of the project, and it uses the fake squeue and sacct beside this folder.
set -u
here=$(cd "$(dirname "$0")/.." && pwd)
work="$here/work/p1"; rm -rf "$work"; mkdir -p "$here/work"; cp -R "$1" "$work"
export FAKE_SLURM="$here/work/p1-slurm"; rm -rf "$FAKE_SLURM"; mkdir -p "$FAKE_SLURM"
export PATH="$here/fakebin:$PATH"
cd "$work" || exit 1
t() { python3 tools/tickets.py "$@" 2>&1; }
t start 1 > /dev/null
echo "== while the job is listed, by the state that squeue prints"
for state in PENDING RUNNING COMPLETED FAILED TIMEOUT OUT_OF_MEMORY CANCELLED NODE_FAIL PREEMPTED "RUNNING
FAILED
PENDING"; do
  printf '%s\n' "$state" > "$FAKE_SLURM/501"
  if [ "$state" = PENDING ]; then t pause 1 --job 501; fi
  printf '%-14s -> ' "$(echo $state | cut -c1-14)"; t watch --minutes 0
done
echo "== once the job has left the queue, whatever its end state was"
rm "$FAKE_SLURM/501"
t watch --minutes 0
t wake 1 | sed -n '3p' | cut -c1-200
echo "== scheduler commands that the tool ran"
sort "$FAKE_SLURM/calls.log" | uniq -c
echo "== the job id in the ticket after the wake"
grep '"job"' .local/tickets/1.json
