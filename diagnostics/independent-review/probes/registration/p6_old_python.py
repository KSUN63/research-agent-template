"""What does each guard answer when `python3` is older than the hooks need?

Usage: python3 p6_old_python.py <generated project> <work folder> <interpreter> [<interpreter>...]

Each interpreter runs each hook on a call that the hook has to deny. Claude Code blocks a call
on exit code 2 or on a `deny` in the output, and reads every other exit code as "proceed".
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib import Project

source, work = Path(sys.argv[1]), Path(sys.argv[2])
project = Project(source, work / "old")
root = project.root

CASES = {
    "guard_step_record.py": ("Edit", {"file_path": "docs/plan/PLAN.md",
                                      "old_string": "Status: draft", "new_string": "Status: approved"}),
    "guard_frozen.py": ("Edit", {"file_path": "docs/plan/frozen/example.yaml",
                                 "old_string": "tolerance: TODO", "new_string": "tolerance: 9"}),
    "guard_phase.py": ("Write", {"file_path": "src/verify_me/new.py", "content": "X = 1\n"}),
    "guard_checks.py": ("Bash", {"command": "sed -i s/a/b/ docs/plan/frozen/example.yaml"}),
    "record_approval.py": ("AskUserQuestion", {"questions": [
        {"question": "Do you approve the plan?", "options": [{"label": "Approve the plan"}]}]}),
}

for interpreter in sys.argv[3:]:
    version = subprocess.run([interpreter, "--version"], capture_output=True, text=True).stdout.strip()
    print(f"== {version} ==")
    for hook, (tool, tool_input) in CASES.items():
        event = {"tool_name": tool, "tool_input": tool_input, "cwd": str(root),
                 "hook_event_name": "PreToolUse", "tool_use_id": "t1"}
        done = subprocess.run(
            [interpreter, str(root / ".claude" / "hooks" / hook)], cwd=root,
            input=json.dumps(event), capture_output=True, text=True, check=False,
            env={**os.environ, "CLAUDE_PROJECT_DIR": str(root)},
        )
        denies = '"deny"' in done.stdout or done.returncode == 2
        last = (done.stderr.strip().splitlines() or [""])[-1][:90]
        print(f"- {hook:<24} exit {done.returncode}  {'DENIES' if denies else 'PROCEEDS'}  {last}")
    tool = subprocess.run([interpreter, "tools/step_record.py", "status"], cwd=root,
                          capture_output=True, text=True, check=False)
    print(f"- tools/step_record.py status: exit {tool.returncode}")
    start = subprocess.run([interpreter, str(root / ".claude/hooks/session_start.py")], cwd=root,
                           input=json.dumps({"hook_event_name": "SessionStart", "cwd": str(root)}),
                           capture_output=True, text=True, check=False,
                           env={**os.environ, "CLAUDE_PROJECT_DIR": str(root)})
    print(f"- session_start.py: exit {start.returncode}, {len(start.stdout)} characters of output")
