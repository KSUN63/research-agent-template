#!/usr/bin/env python3
"""PreToolUse: refuse an edit under ``src/`` before setup and planning are complete.

The work has three phases, each in its own session: setup, planning, implementation.
``_common.phase`` reads the phase from files. Implementation starts when
``.local/environment.json`` exists and ``docs/plan/PLAN.md`` has ``Status: approved``.

A person who needs to edit ``src/`` earlier starts the session with ``SKIP_PHASE_GATE=1``.
Exploratory code belongs in ``.scratchpad/``, which this gate does not cover.

This gate is advisory about order and does not protect a result, so it fails open: input
that it cannot read lets the tool call proceed.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import BadEvent, emit, phase, project_dir, read_event


def main() -> None:
    try:
        event = read_event()
    except BadEvent:
        return
    if os.environ.get("SKIP_PHASE_GATE") == "1":
        return
    root = project_dir(event)
    tool_input = event.get("tool_input")
    raw = tool_input.get("file_path") if isinstance(tool_input, dict) else None
    if not isinstance(raw, str) or not raw:
        return
    target = Path(raw)
    if not target.is_absolute():
        target = Path(event.get("cwd") or root) / target
    try:
        rel = target.resolve().relative_to(root)
    except ValueError:
        return
    if rel.parts[:1] != ("src",):
        return

    name, missing = phase(root)
    if name == "implementation":
        return
    emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": (
                    f"This repository is in the {name} phase, and {rel} is implementation. "
                    f"Still open: {'; '.join(missing)}. Setup, planning and implementation "
                    "each run in their own session, and the plan file carries the result "
                    "from one session to the next. Exploratory code goes in .scratchpad/."
                ),
            }
        }
    )


if __name__ == "__main__":
    main()
