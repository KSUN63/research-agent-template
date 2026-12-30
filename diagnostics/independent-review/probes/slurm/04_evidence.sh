#!/bin/sh
# Probe 4: what the record of a run holds, and where the output of a job ends up.
# Usage: 04_evidence.sh <path of a generated project with an approved plan>
set -u
here=$(cd "$(dirname "$0")/.." && pwd)
work="$here/work/p4"; rm -rf "$work"; mkdir -p "$here/work"; cp -R "$1" "$work"
cd "$work" || exit 1
python3 tools/tickets.py start 1 > /dev/null 2>&1
one=$(python3 -c "import json;print(json.load(open('.local/tickets/1.json'))['worktree'])")
cd "$one" || exit 1
echo "== A: a run is registered and started in the ticket's worktree, with an uncommitted change of the job script"
python3 tools/runs.py plan "Compute the densities" --step 1 --where "the cluster" --cost "3 minutes"
echo "# edited after the last commit" >> jobs/densities.sh
python3 tools/runs.py start R1 --by "job 501"; echo "exit $?"
echo "the start event: $(tail -1 memory/runs.jsonl)"
echo "== B: the lead's checkout, where the research map is built, during the job"
(cd "$work" && python3 tools/runs.py list)
echo "== C: the run is closed as done with no evidence, and then with a path that does not exist"
python3 tools/runs.py finish R1 --outcome done --cost not-verified --result "It worked." --evidence not-verified; echo "exit $?"
python3 tools/runs.py finish R1 --outcome done --cost "64 seconds" --result "It worked." --evidence runs/R1/no-such-file.log; echo "exit $?"
python3 tools/runs.py check
echo "== D: the output of the job lies below runs/ of the worktree, as the brief says; then the worktree is removed"
git checkout -q -- jobs/densities.sh
mkdir -p runs/R1 && echo "all samples written" > runs/R1/job-501.log && cp jobs/densities.sh runs/R1/submitted.sh
git add memory/runs.jsonl docs && git -c user.name=t -c user.email=t@example.org commit -qm "row 1: records and memory"
git status --porcelain | wc -l | xargs echo "untracked or changed files that git reports, as at the end of a ticket:"
git status --porcelain --ignored | sed 's/^/  ignored: /'
cd "$work" && git worktree remove "$one"; echo "git worktree remove: exit $?"
ls "$one/runs/R1" 2>&1 | head -2
