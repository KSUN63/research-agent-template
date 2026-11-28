"""Shared helpers for hooks. Standard library only: hooks run before any venv exists."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


class BadEvent(Exception):
    """The hook input is absent or is not a JSON object."""


def read_event() -> dict[str, Any]:
    """Return the hook input.

    Raises
    ------
    BadEvent
        Standard input is empty or does not hold a JSON object. A guard treats this as a
        reason to block, because an input that cannot be read cannot be shown to be safe.
    """
    raw = sys.stdin.read()
    try:
        event = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BadEvent(f"hook input is not JSON: {exc}") from exc
    if not isinstance(event, dict):
        raise BadEvent("hook input is not a JSON object")
    return event


def project_dir(event: dict[str, Any]) -> Path:
    """Return the project root.

    ``CLAUDE_PROJECT_DIR`` is the root even when the session works in a subdirectory or a
    worktree. The event's ``cwd`` follows the working directory, so it is the second choice.
    """
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or ".").resolve()


def emit(payload: dict[str, Any]) -> None:
    json.dump(payload, sys.stdout)
    sys.stdout.flush()


def context(event_name: str, text: str) -> None:
    """Add context for the model. Use statements of fact; the hooks documentation says that
    text framed as a command to the model is treated as a possible prompt injection."""
    emit({"hookSpecificOutput": {"hookEventName": event_name, "additionalContext": text}})


def git(root: Path, *args: str) -> str | None:
    """Return the output of a git command, or ``None`` when git cannot answer.

    ``None`` and ``""`` are different results. ``""`` means that git ran and reported
    nothing. ``None`` means that the question is unanswered, and a caller must not read it
    as "nothing changed".
    """
    try:
        done = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def changed_under(root: Path, folder: str = "src") -> list[str] | None:
    """Return the paths under *folder* that differ from the last commit, untracked included.

    Returns ``None`` when git cannot answer. Before the first commit every file is
    untracked, so every file is reported.
    """
    out = git(root, "status", "--porcelain", "--untracked-files=all", "--", folder)
    if out is None:
        return None
    paths = []
    for line in out.splitlines():
        path = line[3:].split(" -> ")[-1].strip().strip('"')
        if path and "__pycache__" not in path:
            paths.append(path)
    return sorted(set(paths))


def state_of(root: Path, paths: list[str]) -> str:
    """Return a hash of the content of *paths*. A deleted file contributes its absence."""
    digest = hashlib.sha256()
    for rel in sorted(paths):
        target = root / rel
        digest.update(rel.encode())
        digest.update(target.read_bytes() if target.is_file() else b"<absent>")
    return digest.hexdigest()[:16]


def placeholders_in(text: str) -> int:
    """Count the YAML values in *text* that are still ``TODO``. Comments are not values."""
    count = 0
    for line in text.splitlines():
        body = line.split("#", 1)[0].strip()
        if ":" in body:
            value = body.split(":", 1)[1]
        elif body.startswith("-"):
            value = body.lstrip("-")
        else:
            continue
        if value.strip().strip("'\"").upper().startswith("TODO"):
            count += 1
    return count


def phase(root: Path) -> tuple[str, list[str]]:
    """Return the phase of the project and what is still open before the next phase.

    The phases are ``setup``, ``planning`` and ``implementation``. The phase is read from
    two files, so that a new session reaches the same answer as the session before it.
    """
    if not (root / ".local" / "environment.json").is_file():
        return "setup", [".local/environment.json is absent (/onboard writes it)"]
    plan = root / "docs" / "plan" / "PLAN.md"
    if not plan.is_file():
        return "planning", ["docs/plan/PLAN.md is absent (/plan-project writes it)"]
    for line in plan.read_text(errors="replace").splitlines():
        if line.lower().startswith("status:"):
            if line.split(":", 1)[1].strip().lower().startswith("approved"):
                return "implementation", []
            break
    return "planning", ["docs/plan/PLAN.md does not have the line `Status: approved`"]
