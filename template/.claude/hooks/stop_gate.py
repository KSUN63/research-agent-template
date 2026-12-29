#!/usr/bin/env python3
"""Stop: block the end of a turn while changed code has no review record of its state.

The code is in the folders that ``pyproject.toml`` declares under ``[tool.research-agent]``,
and in ``src/`` when it declares none (``_common.CodeFolders``).

Rule 4.4 requires a review by a pass that did not produce the work. This gate checks for
the record of that review. A setup row needs no review (``change-scope.md`` 3.2), so the
gate does not block while every step record in work belongs to a setup row. Records are
written to ``docs/reviews/``, which every session can write; a session that shares a folder
may be refused writes under ``.claude/``. Records in the
earlier folder ``.claude/reviews/`` are still read.

A review record clears the gate only when it holds the line ``reviewed-state: <hash>`` for
the present content of the changed files. ``python3 .claude/hooks/stop_gate.py --state``
prints that hash. A record of an earlier state, an empty file, and a file with a later
date do not clear the gate.

In the worktree of a ticket, ``--state`` prints the state of its committed work instead, which
``tools/tickets.py end`` asks for (``sequencing.md`` 5.12). Elsewhere it refuses when nothing
differs from the last commit, because the hash of nothing would fit any work.

The gate blocks once per state. When the same unreviewed state returns, the turn ends and a
message states that the source is unreviewed, so that a person decides. A record can be
written without a review; the gate cannot detect that, and the record is in the pull
request for a person to read.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import (
    BadEvent,
    CodeFolders,
    changed_under,
    emit,
    holding_checkout,
    project_dir,
    read_event,
    review_lines,
    state_of,
    step_records,
)

MARKER = Path(".claude") / ".stop_gate_state"
REVIEWS = Path("docs") / "reviews"
EARLIER_REVIEWS = Path(".claude") / "reviews"


def reviewed(root: Path, state: str) -> bool:
    """Return whether a review record holds the hash of the present state."""
    needle = f"reviewed-state: {state}"
    return any(
        needle in f.read_text(errors="replace")
        for folder in (REVIEWS, EARLIER_REVIEWS)
        for f in (root / folder).glob("*.md")
    )


def setup_in_work(root: Path) -> str:
    """Return the records in work when every one of them belongs to a setup row, else ``""``."""
    records = step_records(root)
    working = records.in_work() if records is not None else []
    if working and all(record.kind == "setup" for record in working):
        return ", ".join(record.name for record in working)
    return ""


def main() -> None:
    if "--state" in sys.argv:
        named = project_dir({})
        root = holding_checkout(named, Path.cwd() / "x")
        ticket = review_lines(root)
        if ticket is not None:
            print(ticket)
            return
        changed = changed_under(root)
        if changed is None:
            print(f"git could not report the state of {CodeFolders(root).label()}", file=sys.stderr)
            raise SystemExit(2)
        if not changed:
            print(
                f"Nothing in {CodeFolders(root).label()} differs from the last commit, so there "
                "is no state to review. Write the record before the work is committed; for a "
                "ticket, run this in its worktree.",
                file=sys.stderr,
            )
            raise SystemExit(1)
        print(f"reviewed-state: {state_of(root, changed)}")
        for path in changed:
            print(f"  {path}")
        return

    try:
        event = read_event()
    except BadEvent:
        event = {}
    if event.get("stop_hook_active"):
        return  # this turn already continued after a block

    root = project_dir(event)
    code = CodeFolders(root)
    changed = changed_under(root, code.folders)
    if changed is None:
        emit(
            {
                "systemMessage": f"The Stop gate could not ask git about {code.label()}. "
                "Whether they hold unreviewed changes is not-verified."
            }
        )
        return
    if not changed:
        problem = code.problem()
        if problem:
            emit({"systemMessage": problem})
        return

    state = state_of(root, changed)
    if reviewed(root, state):
        return
    setup = setup_in_work(root)
    if setup:
        emit(
            {
                "systemMessage": f"{len(changed)} changed files in {code.label()} have no review "
                f"record, and the step in work is a setup row ({setup}). A setup row needs lint "
                "and its done-condition, not a review (change-scope.md 3.2)."
            }
        )
        return

    marker = root / MARKER
    if marker.exists() and marker.read_text().strip() == state:
        emit(
            {
                "systemMessage": f"{len(changed)} changed files in {code.label()} have no review "
                f"record for state {state}. The gate blocked once for this "
                "state and does not block again."
            }
        )
        return
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(state)

    files = ", ".join(changed[:8]) + (" …" if len(changed) > 8 else "")
    emit(
        {
            "decision": "block",
            "reason": (
                f"{len(changed)} files in {code.label()} differ from the last commit and no "
                f"record in {REVIEWS}/ holds `reviewed-state: {state}`: {files}.\n\n"
                "/review-component dispatches a reviewer that did not write the code, and "
                "writes the record. A marginal change (Rule 3.2: a row that the plan marks "
                "marginal and whose breakdown the user approved, or a comment, a docstring, "
                "formatting) needs no review: state that it is marginal, and finish. This gate "
                "does not block the same state twice."
            ),
        }
    )


if __name__ == "__main__":
    main()
