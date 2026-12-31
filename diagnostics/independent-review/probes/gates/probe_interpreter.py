#!/usr/bin/env python3
"""GATE-1: the guards crash under the interpreter that settings.json runs them with.

settings.json wires every hook as ``"command": "python3"``. ``.claude/hooks/_shell.py``
imports ``from itertools import pairwise``, which needs Python 3.10, while SETUP.md and
docs/GUIDE.md state that the template supports a system ``python3`` of 3.9 or later. On a
machine whose ``python3`` is 3.9 (stock macOS), the hook raises ImportError at import time and
exits 1. Claude Code treats a hook exit of 1 as a non-blocking error and lets the tool call
proceed, so every PreToolUse guard and every Stop gate is silently off.

Usage: ``python3 probe_interpreter.py <path-to-generated-project>``. It runs one guard with the
``python3`` of PATH (as settings.json does) and with the project's own venv, and prints both.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def run(python: str, hook: Path, root: Path) -> tuple[int, str]:
    event = '{"tool_name":"Write","tool_input":{"file_path":"docs/plan/frozen/example.yaml","content":"a: 2"}}'
    done = subprocess.run(
        [python, str(hook)], input=event, cwd=root,
        env={"CLAUDE_PROJECT_DIR": str(root), "PATH": __import__("os").environ["PATH"]},
        capture_output=True, text=True, check=False,
    )
    tail = (done.stdout or done.stderr).strip().splitlines()[-1:] or [""]
    return done.returncode, tail[0][:100]


def main() -> int:
    root = Path(sys.argv[1]).resolve()
    hook = root / ".claude" / "hooks" / "guard_frozen.py"
    system = shutil.which("python3") or "python3"
    sys_ver = subprocess.run([system, "--version"], capture_output=True, text=True).stdout.strip()
    print(f"settings.json runs the hooks with: python3 -> {system} ({sys_ver})")
    rc, msg = run(system, hook, root)
    blocked = rc == 2
    print(
        f"GATE-1 (frozen write, system python3) | expected block(exit 2) | "
        f"actual exit {rc}: {msg}  -> {'PASS' if blocked else 'GAP: guard is bypassed'}"
    )
    venv = root / ".venv" / "bin" / "python"
    if venv.is_file():
        rc2, msg2 = run(str(venv), hook, root)
        print(f"same guard, project venv python           | exit {rc2}: {msg2[:60]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
