"""Helpers for the probes. Each probe takes the path of a generated project as its argument."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

GUARDS = ("guard_frozen.py", "guard_checks.py", "guard_step_record.py", "guard_phase.py")


def sh(folder: Path, *command: str, check: bool = False) -> subprocess.CompletedProcess:
    """Run one command in *folder* and return it."""
    return subprocess.run(command, cwd=folder, capture_output=True, text=True, check=check)


def git(folder: Path, *args: str) -> str:
    """Run git with a fixed identity, and fail loudly."""
    done = sh(folder, "git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args)
    if done.returncode:
        raise SystemExit(f"git {' '.join(args)} failed: {done.stdout}{done.stderr}")
    return done.stdout


def tickets(project: Path, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    """Run tools/tickets.py of the checkout *cwd*, or of the project."""
    where = cwd or project
    return sh(where, sys.executable, str(where / "tools" / "tickets.py"), *args)


def show(title: str, done: subprocess.CompletedProcess, lines: int = 12) -> None:
    """Print the exit code and the last lines of a command."""
    text = (done.stdout + done.stderr).strip().splitlines()
    print(f"\n### {title}\nexit code {done.returncode}")
    print("\n".join(text[-lines:]))


def pretool(project: Path, event: dict) -> dict[str, str]:
    """Return what each PreToolUse guard of the project answers to *event*."""
    env = {k: v for k, v in os.environ.items() if k not in ("UNFREEZE", "UNLOCK_CHECKS")}
    env["CLAUDE_PROJECT_DIR"] = str(project)
    answers = {}
    for name in GUARDS:
        done = subprocess.run(
            [sys.executable, str(project / ".claude" / "hooks" / name)],
            input=json.dumps(event), cwd=project, env=env, capture_output=True, text=True,
        )
        decision = "allow (no output)"
        if done.returncode == 2:
            decision = "BLOCK: " + done.stderr.strip()[:160]
        elif done.stdout.strip():
            out = json.loads(done.stdout)
            decision = out.get("hookSpecificOutput", {}).get("permissionDecision") or str(out)[:160]
        answers[name] = decision
    return answers


def ticket_file(project: Path, ident: str) -> dict:
    """Return the state file of one ticket."""
    return json.loads((project / ".local" / "tickets" / f"{ident}.json").read_text())
