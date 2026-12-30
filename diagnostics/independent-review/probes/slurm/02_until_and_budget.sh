#!/bin/sh
# Probe 2: waits that can never end, and what a wait costs of the budget of a run.
# Usage: 02_until_and_budget.sh <path of a generated project with an approved plan and scheduler.kind slurm>
set -u
here=$(cd "$(dirname "$0")/.." && pwd)
work="$here/work/p2"; rm -rf "$work"; mkdir -p "$here/work"; cp -R "$1" "$work"
export FAKE_SLURM="$here/work/p2-slurm"; rm -rf "$FAKE_SLURM"; mkdir -p "$FAKE_SLURM"
export PATH="$here/fakebin:$PATH"
cd "$work" || exit 1
t() { python3 tools/tickets.py "$@" 2>&1; }
t start 1 2 > /dev/null
one=$(python3 -c "import json;print(json.load(open('.local/tickets/1.json'))['worktree'])")

echo "== A: --until with a shell operator is accepted, and is still false when both files exist"
t pause 1 --until "test -f runs/a.done && test -f runs/b.done"
mkdir -p "$one/runs"; touch "$one/runs/a.done" "$one/runs/b.done"
(cd "$one" && sh -c 'test -f runs/a.done && test -f runs/b.done'; echo "the shell says: exit $?")
t watch --minutes 0
python3 - <<'PY'
import json, pathlib
p = pathlib.Path(".local/tickets/1.json"); v = json.loads(p.read_text())
v.update(state="working", until=""); p.write_text(json.dumps(v))
PY
echo "== B: a pipe is accepted too"
t pause 1 --until "squeue -h -j 777 | grep -q ."
t watch --minutes 0
python3 - <<'PY'
import json, pathlib
p = pathlib.Path(".local/tickets/1.json"); v = json.loads(p.read_text())
v.update(state="working", until=""); p.write_text(json.dumps(v))
PY

echo "== C: a job that waits for a dependency that failed stays PENDING; 15 watch-and-check turns"
echo PENDING > "$FAKE_SLURM/502"
t pause 2 --job 502
t pause 1 --until "test -f runs/never.done" > /dev/null
i=0; while [ $i -lt 15 ]; do i=$((i+1)); t watch --minutes 0 > /dev/null; last=$(t check | head -1); done
echo "after $i turns in which nothing changed: $last"
t check | sed -n '1,4p' | cut -c1-230
echo "== scheduler commands that were run in all of this"
cut -d' ' -f1 "$FAKE_SLURM/calls.log" | sort | uniq -c
