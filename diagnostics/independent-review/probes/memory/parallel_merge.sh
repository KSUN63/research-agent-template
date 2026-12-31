#!/bin/sh
# Probe: what does merge=union do to the three records when two worktrees append at once?
# Usage: sh parallel_merge.sh <generated project with one commit> <python of 3.10 or later>
# The project is a throwaway: this script commits to it and adds branches and worktrees.
set -u
P=$(cd "$1" && pwd)
PY=${2:-python3}
G="git -c user.name=t -c user.email=t@example.org"
cd "$P" || exit 1
wt() { rm -rf "$P.wt-$1"; $G worktree add -q -b "$1" "$P.wt-$1" "$2"; }
commit() { (cd "$1" && $G add memory && $G commit -qm "$2" --no-verify); }
hook() { (cd "$P" && echo "$2" | CLAUDE_PROJECT_DIR="$P" "$PY" ".claude/hooks/$1" | cut -c1-420); }

echo "== A. feedback: two worktrees each add a note =="
$PY tools/feedback.py add "Stage files by explicit path" --topic "staging commit" --quote q >/dev/null
$PY tools/feedback.py confirm F1 --quote "again" >/dev/null
commit "$P" "base: F1 given twice"
BASE=$(git rev-parse HEAD)
wt a1 "$BASE"; wt b1 "$BASE"
(cd "$P.wt-a1" && $PY tools/feedback.py add "Figures are SVG" --topic "figure format" --quote q)
(cd "$P.wt-b1" && $PY tools/feedback.py add "Tables state units" --topic "table units" --quote q)
(cd "$P.wt-b1" && $PY tools/feedback.py confirm F2 --quote "again" && $PY tools/feedback.py confirm F2 --quote "again")
commit "$P.wt-a1" a1; commit "$P.wt-b1" b1
$G merge -q --no-edit a1 && $G merge -q --no-edit b1; echo "merge exit: $?"
cat memory/feedback.jsonl | cut -c1-70
echo "-- check:"; $PY tools/feedback.py check; echo "exit $?"
echo "-- summary:"; $PY tools/feedback.py summary; echo "exit $?"
echo "-- a new note:"; $PY tools/feedback.py add "x" --topic "anything else" --quote q; echo "exit $?"
echo "-- UserPromptSubmit on an unrelated message:"; hook feedback_recall.py '{"prompt":"hello there"}'; echo

echo "== B. feedback: one worktree confirms, the other revises, no id collides =="
git checkout -q -b caseB "$BASE"
wt a2 "$BASE"; wt b2 "$BASE"
(cd "$P.wt-a2" && $PY tools/feedback.py revise F1 "Stage with git add -p instead" --quote "use add -p now")
(cd "$P.wt-b2" && $PY tools/feedback.py confirm F1 --quote "explicit paths, as always")
commit "$P.wt-a2" a2; commit "$P.wt-b2" b2
$G merge -q --no-edit a2 && $G merge -q --no-edit b2; echo "merge exit: $?"
python3 -c "
import json,sys
for l in open('memory/feedback.jsonl'): e=json.loads(l); print(e['id'], e['kind'], e.get('statement',''), '|', e['quote'])"
$PY tools/feedback.py check; $PY tools/feedback.py summary

echo "== C. append-only check against the base after the base is merged into a branch =="
git checkout -q -b caseC "$BASE"
wt pr "$BASE"
$PY tools/feedback.py confirm F1 --quote "third time" >/dev/null; commit "$P" "base moves on: confirm F1"
(cd "$P.wt-pr" && $PY tools/runs.py plan "Time the baseline" --step 3 --where here --cost "30 minutes" >/dev/null)
(cd "$P.wt-pr" && $PY tools/feedback.py revise F1 "Stage by path, one commit per step" --quote q >/dev/null)
commit "$P.wt-pr" "pr: one revise"
(cd "$P.wt-pr" && $G merge -q --no-edit caseC; echo "merge of the base into the branch, exit: $?"
 $PY tools/feedback.py check --base caseC; echo "feedback.py check --base, exit $?"
 $PY tools/memory.py validate --base caseC; echo "memory.py validate --base, exit $?")

echo "== D. attempts: two worktrees each record one =="
git checkout -q -b caseD "$BASE"
wt a4 "$BASE"; wt b4 "$BASE"
for w in a4 b4; do (cd "$P.wt-$w" && $PY tools/memory.py record --author agent:x --step 3 --goal "g $w" --approach a --outcome failed --observed o --evidence e --interpretation i --lesson l --retry-if r); commit "$P.wt-$w" "$w"; done
$G merge -q --no-edit a4 && $G merge -q --no-edit b4; echo "merge exit: $?"
$PY tools/memory.py validate --base "$BASE"; echo "exit $?"

echo "== E. memory/PROJECT.md: two rows each add a finding =="
git checkout -q -b caseE "$BASE"
wt a5 "$BASE"; wt b5 "$BASE"
for w in a5 b5; do (cd "$P.wt-$w" && $PY - "$w" <<'EOF'
import sys, pathlib
p = pathlib.Path("memory/PROJECT.md"); t = p.read_text()
head = "| Date | Finding | Verdict | Source |\n| --- | --- | --- | --- |\n"
p.write_text(t.replace(head, head + f"| 2026-12-30 | Finding of {sys.argv[1]} | confirmed | steps/0{sys.argv[1][-1]} |\n"))
EOF
); commit "$P.wt-$w" "$w"; done
$G merge -q --no-edit a5; $G merge --no-edit b5 2>&1 | tail -2; echo "merge exit: $?"
git merge --abort 2>/dev/null
