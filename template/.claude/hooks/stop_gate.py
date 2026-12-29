#!/usr/bin/env python3
"""Stop: block the end of a turn while changed code has no review record of its state.

The code is in the folders that ``pyproject.toml`` declares under ``[tool.research-agent]``,
and in ``src/`` when it declares none (``_common.CodeFolders``).

Rule 4.4 requires a review by a pass that did not produce the work. This gate checks for
the record of that review. A setup row needs no review (``change-scope.md`` 3.2), so the
gate does not block while every step record of the present work belongs to a setup row, also
after ``step_record.py done`` has closed it and before the commit. Records are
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

The gate judges the lead's checkout, and the linked worktree in which the session works a row by
hand. There the work is on a branch of its own, so its state covers everything since the branch
left the main checkout, and a commit neither hides the work nor changes the state.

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
    emit_together,
    hand_worktree,
    holding_checkout,
    project_dir,
    read_event,
    review_lines,
    state_of,
    step_records,
    work_base,
    work_under,
)

MARKER = Path(".claude") / ".stop_gate_state"
REVIEWS = Path("docs") / "reviews"
STEPS = "docs/plan/steps"
EARLIER_REVIEWS = Path(".claude") / "reviews"


def reviewed(root: Path, state: str) -> bool:
    """Return whether a review record holds the hash of the present state."""
    needle = f"reviewed-state: {state}"
    return any(
        needle in f.read_text(errors="replace")
        for folder in (REVIEWS, EARLIER_REVIEWS)
        for f in (root / folder).glob("*.md")
    )


def setup_work(root: Path) -> str:
    """Return the records of the present work when each one is a setup row's, else ``""``.

    They are the records in work, and the ones that the uncommitted work has closed: a setup
    row is closed by ``step_record.py done`` before its work is committed.
    """
    records = step_records(root)
    if records is None:
        return ""
    names = {record.name for record in records.in_work()}
    touched = {Path(path).name for path in work_under(root, [STEPS]) or []}
    names |= {r.name for r in records.all() if r.name in touched and r.state != "draft"}
    found = [record for record in records.all() if record.name in names]
    if found and all(record.kind == "setup" for record in found):
        return ", ".join(record.name for record in found)
    return ""


def judge(root: Path) -> dict[str, str]:
    """Return what the gate says about the checkout *root*, or an empty answer."""
    code = CodeFolders(root)
    changed = work_under(root, code.folders)
    if changed is None:
        return {
            "systemMessage": f"The Stop gate could not ask git about {code.label()}. "
            "Whether they hold unreviewed changes is not-verified."
        }
    if not changed:
        problem = code.problem()
        return {"systemMessage": problem} if problem else {}

    state = state_of(root, changed)
    if reviewed(root, state):
        return {}
    setup = setup_work(root)
    if setup:
        return {
            "systemMessage": f"{len(changed)} changed files in {code.label()} have no review "
            f"record, and the step of this work is a setup row ({setup}). A setup row needs lint "
            "and its done-condition, not a review (change-scope.md 3.2)."
        }

    marker = root / MARKER
    if marker.exists() and marker.read_text().strip() == state:
        return {
            "systemMessage": f"{len(changed)} changed files in {code.label()} have no review "
            f"record for state {state}. The gate blocked once for this "
            "state and does not block again."
        }
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(state)

    files = ", ".join(changed[:8]) + (" …" if len(changed) > 8 else "")
    since = "the last commit" if work_base(root) == "HEAD" else "the commit it started from"
    return {
        "reason": (
            f"{len(changed)} files in {code.label()} differ from {since} and no "
            f"record in {REVIEWS}/ holds `reviewed-state: {state}`: {files}.\n\n"
            "/review-component dispatches a reviewer that did not write the code, and "
            "writes the record. A marginal change (Rule 3.2: a row that the plan marks "
            "marginal and whose breakdown the user approved, or a comment, a docstring, "
            "formatting) needs no review: state that it is marginal, and finish. This gate "
            "does not block the same state twice."
        ),
    }


def main() -> None:
    if "--state" in sys.argv:
        named = project_dir({})
        root = holding_checkout(named, Path.cwd() / "x")
        ticket = review_lines(root)
        if ticket is not None:
            print(ticket)
            return
        changed = work_under(root, CodeFolders(root).folders)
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
    hand = hand_worktree(event)
    emit_together(root, {folder: judge(folder) for folder in (root, hand) if folder})


if __name__ == "__main__":
    main()
