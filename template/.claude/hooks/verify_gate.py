#!/usr/bin/env python3
"""Stop: run the fast version of ``tools/verify.py`` when a turn changed the work.

The gate acts in the implementation phase, and only when the code, the checks or the records
of the plan differ from the last commit. It runs once per state of those files. A failure
blocks the end of the turn once, with the output; when the same state returns, the turn ends
and a message says that the state still fails, so that a person decides.

The gate judges the checkout in which the session works, by its working folder, because a
row that is worked by hand may lie in a linked worktree. The worktree of a ticket is the
exception: its agent owns the unfinished work there, and ``tools/tickets.py end`` runs the
form that the importance of its row asks for before the ticket ends. The lead is therefore judged on its own checkout, wherever
its shell stands. Claude Code runs no Stop hook as a subagent finishes, so the agent of a
ticket may pause or ask while the check fails.

When the check cannot run, for example because ``uv`` is absent, the turn ends and a message
states that the result is not-verified. CI runs the same checks for every author.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from _common import (
    BadEvent,
    CodeFolders,
    changed_under,
    emit,
    git,
    has_ticket,
    holding_checkout,
    phase,
    project_dir,
    read_event,
    state_of,
)

MARKER = Path(".claude") / ".verify_gate_state"
WATCHED = (
    "tests",
    "tools",
    "contracts",
    ".claude/hooks",
    ".claude/settings.json",
    ".github/workflows",
    "docs/plan/frozen",
    "docs/plan/steps",
    "docs/plan/PLAN.md",
    "docs/plan/README.md",
    "pyproject.toml",
    "uv.lock",
    ".baseline.json",
    ".pre-commit-config.yaml",
)
TIMEOUT = 240


def judged_checkout(event: dict[str, Any]) -> Path:
    """Return the checkout whose work the end of this turn is judged on."""
    root = project_dir(event)
    folder = holding_checkout(root, Path(event.get("cwd") or root) / "x")
    return root if folder != root and has_ticket(folder) else folder


def main() -> None:
    try:
        event = read_event()
    except BadEvent:
        event = {}
    root = judged_checkout(event)
    if event.get("stop_hook_active") or not (root / "tools" / "verify.py").is_file():
        return
    head = git(root, "rev-parse", "HEAD")
    if head is None or phase(root)[0] != "implementation":
        return
    changed = changed_under(root, [*CodeFolders(root).folders, *WATCHED])
    if not changed:
        return

    state = f"{head.strip()} {state_of(root, changed)}"
    marker = root / MARKER
    before = marker.read_text().split("\n") if marker.is_file() else []
    if before[:1] == [state]:
        if before[1:2] == ["fail"]:
            emit(
                {
                    "systemMessage": "`python3 tools/verify.py --fast` fails on this state of "
                    "the files. The gate blocked once for it and does not block again."
                }
            )
        return
    try:
        done = subprocess.run(
            [sys.executable, str(root / "tools" / "verify.py"), "--fast"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            check=False,
        )
        output = done.stdout + done.stderr
    except (OSError, subprocess.SubprocessError) as error:
        done, output = None, str(error)
    if done is None or "uv could not run" in output:
        emit(
            {
                "systemMessage": "The Stop gate could not run `python3 tools/verify.py --fast`, "
                f"so whether this state works is not-verified: {output[-300:]}"
            }
        )
        return
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(f"{state}\n{'fail' if done.returncode else 'pass'}\n")
    if done.returncode == 0:
        return
    emit(
        {
            "decision": "block",
            "reason": (
                "`python3 tools/verify.py --fast` fails on the present state of the files:\n\n"
                f"{output[-6000:].strip()}\n\n"
                "Correct the cause, and not the check. When the work stops here on purpose, say "
                "in one sentence what fails. This gate does not block the same state twice."
            ),
        }
    )


if __name__ == "__main__":
    main()
