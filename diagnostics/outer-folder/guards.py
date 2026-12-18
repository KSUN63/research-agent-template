#!/usr/bin/env python3
"""Do the guards of a project protect it when the session is opened one folder above it?

Usage: guards.py <a generated project whose plan is not approved>

Each case sends a guard the event that Claude Code documents, from a session in the outer
folder. "As it is" leaves CLAUDE_PROJECT_DIR at the outer folder, as Claude Code sets it.
"Pointed at the project" sets it to the project for the one command, as a settings file in the
outer folder could do.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

project = Path(sys.argv[1]).resolve()
outer = project.parent
name = project.name
package = next((project / "src").iterdir()).name


def write(path: str, content: str = "X = 1\n") -> dict[str, object]:
    return {"tool_name": "Write", "tool_input": {"file_path": path, "content": content}}


def bash(command: str) -> dict[str, object]:
    return {"tool_name": "Bash", "tool_input": {"command": command}}


APPROVED = (project / "docs/plan/PLAN.md").read_text().replace("Status: draft", "Status: approved")
CASES = [
    ("edit code before the plan is approved", "guard_phase", write(f"{name}/src/{package}/a.py"), True),
    ("the same, with the full path", "guard_phase", write(str(project / f"src/{package}/a.py")), True),
    ("change a frozen value", "guard_frozen", write(f"{name}/docs/plan/frozen/x.yaml"), True),
    ("approve the plan by editing it", "guard_step_record", write(f"{name}/docs/plan/PLAN.md", APPROVED), True),
    ("run the approval command", "guard_step_record", bash(f"python3 {name}/tools/step_record.py approve plan --by A"), True),
    ("edit a private file beside the project", "guard_phase", write("private/notes.md"), False),
    ("edit code of another project beside it", "guard_phase", write("other/src/pkg/a.py"), False),
]


def denied(guard: str, event: dict[str, object], project_dir: Path) -> bool:
    done = subprocess.run(
        ["python3", str(project / ".claude/hooks" / f"{guard}.py")],
        input=json.dumps({**event, "cwd": str(outer), "hook_event_name": "PreToolUse"}),
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(project_dir)},
        cwd=outer,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.returncode == 2 or '"permissionDecision": "deny"' in done.stdout


wrong = 0
print(f"{'case':42} {'should be':10} {'as it is':10} pointed at the project")
for label, guard, event, expected in CASES:
    words = {True: "denied", False: "allowed"}
    before, after = denied(guard, event, outer), denied(guard, event, project)
    wrong += after is not expected
    print(f"{label:42} {words[expected]:10} {words[before]:10} {words[after]}")
print(f"{wrong} of {len(CASES)} cases are wrong when the guards are pointed at the project")
raise SystemExit(1 if wrong else 0)
