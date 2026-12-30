#!/usr/bin/env python3
"""Run two hooks of a generated project under a given interpreter and print their exit codes.

Usage: python3 hooks_under_python.py <project> <interpreter> [<interpreter> ...]

The first event is a write to a frozen file, which guard_frozen.py must refuse with exit 2.
The second is the PostToolUse event that makes update_map.py build the map again.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
frozen = {
    "hook_event_name": "PreToolUse",
    "tool_name": "Write",
    "tool_input": {"file_path": str(root / "docs/plan/frozen/example.yaml"), "content": "x: 1"},
    "cwd": str(root),
}
after = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "cwd": str(root)}
for interpreter in sys.argv[2:]:
    version = subprocess.run([interpreter, "--version"], capture_output=True, text=True).stdout.strip()
    for name, event in (("guard_frozen.py", frozen), ("update_map.py", after)):
        done = subprocess.run(
            [interpreter, str(root / ".claude/hooks" / name)],
            input=json.dumps(event), capture_output=True, text=True, cwd=root,
            env={**os.environ, "CLAUDE_PROJECT_DIR": str(root)},
        )
        last = (done.stderr.strip() or done.stdout.strip() or "(no output)").splitlines()[-1]
        print(f"{version}: {name} exit {done.returncode} :: {last[:150]}")
