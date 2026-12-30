#!/bin/sh
# Probe 6: a Slurm cluster that is reached from another machine, which has no squeue.
# Usage: 06_remote_cluster.sh <path of a generated project with an approved plan and scheduler.kind slurm>
# Run it on a machine without squeue on PATH.
set -u
here=$(cd "$(dirname "$0")/.." && pwd)
work="$here/work/p6"; rm -rf "$work"; mkdir -p "$here/work"; cp -R "$1" "$work"
cd "$work" || exit 1
python3 tools/tickets.py start 1 > /dev/null 2>&1
grep '"kind"' .local/environment.json; command -v squeue || echo "squeue is not on PATH"
python3 tools/tickets.py pause 1 --job 4242
python3 tools/tickets.py pause 1 --until "ssh no-such-host.invalid test -f /scratch/run/DONE"
python3 tools/tickets.py watch --minutes 0
