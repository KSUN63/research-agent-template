#!/usr/bin/env python3
"""PreToolUse: refuse an edit of the code before the work is planned and registered.

The code is in the folders that ``pyproject.toml`` declares under ``[tool.research-agent]``,
and in ``src/`` when it declares none (``_common.CodeFolders``).

The work has three phases, each in its own session: setup, planning, implementation.
``_common.phase`` reads the phase from files. Implementation starts when
``.local/environment.json`` exists and ``docs/plan/PLAN.md`` has ``Status: approved``.

A person who needs to edit the code earlier starts the session with ``SKIP_PHASE_GATE=1``.
Exploratory code belongs in ``.scratchpad/``, which this gate does not cover.

In the implementation phase the gate also needs one step record in ``docs/plan/steps/`` that
a person approved and that is not closed (Rule 5.8). The expectation of a step is written
and examined before its code. A person who needs an edit outside a step, such as a typo in a
comment, starts the session with ``SKIP_STEP_GATE=1``. A ticket that was reopened for a
follow-up (Rule 5.12) may also edit the code in its worktree while it is reopened, although
its record is settled.

The gate judges a file in the checkout that holds it, so a parallel row in a worktree needs a
record in that worktree.

This gate is advisory about order and does not protect a result, so it fails open: input
that it cannot read lets the tool call proceed.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import (
    BadEvent,
    CodeFolders,
    emit,
    holding_checkout,
    phase,
    project_dir,
    read_event,
    reopened,
    step_records,
)


def step_gate(root: Path, rel: Path) -> None:
    """Deny the edit when no step record is approved and open."""
    records = step_records(root)
    if records is None or os.environ.get("SKIP_STEP_GATE") == "1" or records.in_work():
        return
    if reopened(root):
        return
    states = ", ".join(f"{r.name} is {r.state}" for r in records.all()) or "there is no record"
    emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": (
                    f"{rel} is implementation, and no step record in docs/plan/steps/ is "
                    f"approved and open: {states}. /register-step writes the investigation, "
                    "the assumptions, the expected outcome and what each outcome will mean. "
                    "Inside a task that the user approved, `python3 tools/step_record.py "
                    "register <number>` locks the record. Otherwise the user reads it and "
                    "approves it; `python3 tools/approve.py` lists it for them. "
                    "Exploratory code goes in .scratchpad/."
                ),
            }
        }
    )


def main() -> None:
    try:
        event = read_event()
    except BadEvent:
        # Fails open, unlike guard_frozen.py and guard_step_record.py, which block: this gate
        # keeps the order of the work and protects no result (see the module docstring).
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
    root = holding_checkout(root, target)
    try:
        rel = target.resolve().relative_to(root)
    except ValueError:
        return
    if not CodeFolders(root).holds(rel):
        return

    name, missing = phase(root)
    if name == "implementation":
        step_gate(root, rel)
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
