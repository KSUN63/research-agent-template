#!/usr/bin/env python3
"""PreToolUse: refuse a change to ``docs/plan/frozen/`` unless a person unlocked it.

Pressure to adjust a frozen value arrives both when results are encouraging and when they
are disappointing, so this rule does not depend on the model remembering it.

This guard fails closed. Input that it cannot read, and a crash, both block the tool call
with exit code 2, because Claude Code treats every other failure of a hook as "proceed".

The guard covers the file tools and the plain shell forms. A shell command can still write
a file in ways that no pattern sees. ``tools/check_frozen.py`` reads the diff in pre-commit
and in CI, and that check is the one that holds for every author.

To change a frozen value, a person starts the session with ``UNFREEZE=1`` in the
environment and records the decision in ``docs/plan/README.md``.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import BadEvent, emit, project_dir, read_event

GUARDED = Path("docs") / "plan" / "frozen"
READ_ONLY = {"cat", "ls", "head", "tail", "grep", "rg", "wc", "diff", "sha256sum", "stat", "file"}
READ_ONLY_GIT = {"diff", "log", "show", "status", "blame"}


def block(reason: str) -> None:
    print(reason, file=sys.stderr)
    raise SystemExit(2)


def shell_may_write(command: str) -> bool:
    """Return whether a shell command that mentions the frozen folder may write to it."""
    if ">" in command:
        return True
    for part in re.split(r"&&|\|\||[;|\n]", command):
        words = part.split()
        if not words or GUARDED.as_posix() not in part:
            continue
        if words[0] == "git" and len(words) > 1 and words[1] in READ_ONLY_GIT:
            continue
        if words[0] not in READ_ONLY:
            return True
    return False


def main() -> None:
    try:
        event = read_event()
    except BadEvent as exc:
        block(f"guard_frozen could not read its input, so it blocks: {exc}")
    root = project_dir(event)
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        block("guard_frozen received no tool_input, so it blocks.")

    if event.get("tool_name") == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str):
            block("guard_frozen received a Bash call with no command text, so it blocks.")
        if GUARDED.as_posix() not in command or not shell_may_write(command):
            return
        rel = GUARDED
    else:
        raw = tool_input.get("file_path", tool_input.get("notebook_path"))
        if not isinstance(raw, str) or not raw:
            block("guard_frozen received a file tool call with no path, so it blocks.")
        target = Path(raw)
        if not target.is_absolute():
            target = Path(event.get("cwd") or root) / target
        try:
            rel = target.resolve().relative_to(root)
        except ValueError:
            return  # outside the project
        if GUARDED not in rel.parents:
            return

    if os.environ.get("UNFREEZE") == "1":
        emit(
            {
                "systemMessage": f"UNFREEZE=1 is set. A change under {rel} is allowed. "
                "The decision log in docs/plan/README.md needs an entry."
            }
        )
        return

    emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": (
                    f"{rel} holds frozen values. A change during a run makes every result that "
                    "was recorded under the old value unreproducible. A change is a decision "
                    "that a person takes: the session starts with UNFREEZE=1, and the decision "
                    "log in docs/plan/README.md records the reason. Without that, report the "
                    "problem and leave the value as it is."
                ),
            }
        }
    )


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # a crash must block, never allow
        print(f"guard_frozen failed, so it blocks: {exc!r}", file=sys.stderr)
        raise SystemExit(2) from exc
