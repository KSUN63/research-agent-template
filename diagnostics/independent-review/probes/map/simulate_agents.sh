#!/bin/sh
# Simulate three ticket agents in their worktrees, then fire the map hook in the main checkout.
# Usage: sh simulate_agents.sh <project>   (rows 3, 4 and 5 must have been started with tickets.py)
set -u
P=$(cd "$1" && pwd)
W3=$(ls -d "$P"/.claude/worktrees/3-*)
W4=$(ls -d "$P"/.claude/worktrees/4-*)
W5=$(ls -d "$P"/.claude/worktrees/5-*)

echo "--- row 3: the agent registers a run, starts it, and pauses until a file exists"
(cd "$W3" && python3 tools/runs.py plan "Measure estimate 3 on the cluster" --step 3 --where "cluster" --cost "4 GPU-hours" | tail -1 \
  && python3 tools/runs.py start R1 --by "job 1234" | tail -1 \
  && git add memory/runs.jsonl && git commit -qm "run R1 starts" \
  && python3 tools/tickets.py pause 3 --until "test -f runs/DONE" | tail -1)

echo "--- row 4: the agent asks the user a question"
(cd "$W4" && python3 tools/tickets.py ask 4 "May estimate 4 use the larger basis set?" --needed-by "before the run" | tail -1)

echo "--- row 5: the agent writes a contradicted result and commits it"
(cd "$W5" && python3 - <<'EOF'
from pathlib import Path
path = next(Path("docs/plan/steps").glob("05-*.md"))
text = path.read_text().replace("## Result\n", "## Result\n\nError 9.3 K.\n", 1)
text = text.replace("Verdict: —", "Verdict: contradicted", 1)
text = text.replace("## Consequence for the plan\n", "## Consequence for the plan\n\nNone.\n", 1)
path.write_text(text)
EOF
git add -A && git commit -qm "row 5 result" && python3 tools/step_record.py check | tail -1)

echo "--- the hook, as PostToolUse fires it in the lead's session"
before=$(shasum "$P/docs/notebook/index.html" "$P/docs/notebook/plan.html")
printf '{"hook_event_name":"PostToolUse","tool_name":"Bash","cwd":"%s"}' "$P" \
  | CLAUDE_PROJECT_DIR="$P" python3 "$P/.claude/hooks/update_map.py"
echo "hook exit: $?"
after=$(shasum "$P/docs/notebook/index.html" "$P/docs/notebook/plan.html")
[ "$before" = "$after" ] && echo "PAGES UNCHANGED by the hook" || echo "pages changed"
