#!/usr/bin/env python3
"""Stop: block the end of a turn while a finished piece of work has no analysis.

Rule 5.8 puts three things in order: the result, the analysis of the result against the
registration, and the change of the plan. This gate looks for a result that the second and
third did not follow. It blocks in two cases:

- a step record holds a result, and its analysis has no verdict or its consequence for the
  plan is empty;
- ``memory/attempts.jsonl`` gained an entry in this working tree, and the record of the
  step in work still holds no result.

The gate judges the lead's checkout, and the linked worktree in which the session works a row by
hand, whose work counts from the commit where its branch left the main checkout.

The gate blocks once per state, as ``stop_gate.py`` does. When a record waits for a person,
the gate blocks nothing and shows the user the command that approves or accepts it.

This gate is about order and protects no result, so it fails open.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import (
    BadEvent,
    emit_together,
    git,
    hand_worktree,
    project_dir,
    read_event,
    state_of,
    step_records,
    work_base,
)

MARKER = Path(".claude") / ".reevaluate_gate_state"
STEPS = "docs/plan/steps"
ATTEMPTS = "memory/attempts.jsonl"


def entries_in(text: str) -> int:
    """Return the number of lines of *text* that hold an entry."""
    return sum(1 for line in text.splitlines() if line.strip())


def new_attempts(root: Path) -> int:
    """Return how many entries the attempts record gained in the work of this checkout.

    Before the first commit, and when git cannot answer, every entry counts as new.
    """
    log = root / ATTEMPTS
    if not log.is_file():
        return 0
    committed = git(root, "show", f"{work_base(root)}:{ATTEMPTS}") or ""
    present = log.read_text(errors="replace")
    return max(0, entries_in(present) - entries_in(committed))


def judge(root: Path, lead: Path) -> dict[str, str]:
    """Return what the gate says about the checkout *root*, or an empty answer.

    A record that another checkout holds in the same words as the *lead*'s is reported there.
    """
    records = step_records(root)
    if records is None:
        return {}

    found = records.all()
    same = {r.text for r in step_records(lead).all()} if root != lead else set()
    waiting = [r for r in found if r.state == "awaiting analysis" and r.text not in same]
    attempts = [ATTEMPTS] if new_attempts(root) else []
    unreported = [r for r in found if r.state == "open"] if attempts else []

    if not waiting and not unreported:
        notes = []
        for record in found:
            if record.text in same:
                continue
            if record.state == "awaiting acceptance":
                notes.append(
                    f"{record.name} holds a result, the verdict `{record.verdict}` and a "
                    "consequence for the plan. The user accepts it, or the task of its row at "
                    "its endpoint; `python3 tools/approve.py` lists what waits for them."
                )
            elif record.state == "draft" and not record.unfinished_parts():
                notes.append(
                    f"{record.name} holds a complete registration. Inside a task that the "
                    f"user approved, `python3 tools/step_record.py register {record.number}` "
                    "locks it. Otherwise the user approves it; `python3 tools/approve.py` lists "
                    "it for them."
                )
        return {"systemMessage": " ".join(notes)}

    names = [f"{STEPS}/{r.name}" for r in waiting + unreported]
    state = state_of(root, sorted({*names, *attempts}))
    marker = root / MARKER
    if marker.exists() and marker.read_text().strip() == state:
        return {
            "systemMessage": f"{', '.join(names)} has no complete analysis. The gate "
            "blocked once for this state and does not block again."
        }
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(state)

    reasons = [
        f"{STEPS}/{r.name} holds a result, and its analysis has no verdict or its "
        "consequence for the plan is empty."
        for r in waiting
    ] + [
        f"memory/attempts.jsonl gained an entry, and {STEPS}/{r.name} holds no result."
        for r in unreported
    ]
    return {
        "reason": " ".join(reasons) + "\n\n"
        "/reevaluate appends the result, compares it with the locked expectation, and "
        "proposes the changes to the remaining plan. The registration stays as it was "
        "written. This gate does not block the same state twice.",
    }


def main() -> None:
    try:
        event = read_event()
    except BadEvent:
        event = {}
    if event.get("stop_hook_active"):
        return  # this turn already continued after a block
    root = project_dir(event)
    hand = hand_worktree(event)
    emit_together(root, {folder: judge(folder, root) for folder in (root, hand) if folder})


if __name__ == "__main__":
    main()
