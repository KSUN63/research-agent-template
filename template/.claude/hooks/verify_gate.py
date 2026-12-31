#!/usr/bin/env python3
"""Stop: run the fast version of ``tools/verify.py`` when a turn changed the work.

The gate acts in the implementation phase, and only when the code, the checks or the records
of the plan differ from the last commit, or when commits changed them since the state that the
gate judged last. ``session_start.py`` notes the commit that a session starts from, so a turn
that commits all of its work is judged too. It runs once per state of those files. A failure
blocks the end of the turn once, with the output; when the same state returns, the turn ends
and a message says that the state still fails, so that a person decides.

The gate judges the checkout in which the session works, by its working folder, because a
row that is worked by hand may lie in a linked worktree. The worktree of a ticket is the
exception: its agent owns the unfinished work there, and ``tools/tickets.py end`` runs the
form that the importance of the ticket asks for before it ends. The lead is therefore
judged on its own checkout, wherever its shell stands. Claude Code runs no Stop hook as a
subagent finishes, so the agent of a ticket may pause or ask while the check fails.

When the check cannot run, for example because ``uv`` is absent, the turn ends and a message
states that the result is not-verified. CI runs the same checks for every author.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import (
    VERIFY_MARKER,
    BadEvent,
    CodeFolders,
    changed_under,
    differing,
    emit,
    git,
    hand_worktree,
    note_start,
    phase,
    project_dir,
    read_event,
    state_of,
    work_base,
)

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


def committed_since(root: Path, head: str, before: list[str]) -> list[str] | None:
    """Return the watched paths that commits changed since the state in the marker.

    *before* holds the lines of the marker. Without one, the work of a linked worktree counts
    from the commit where its branch left the main checkout, and in the main checkout the
    present commit becomes the start. ``None`` says that git cannot compare the two commits.
    """
    last = before[0].split(" ")[0] if before else work_base(root)
    if last in ("HEAD", head):
        return []
    return differing(root, last, [*CodeFolders(root).folders, *WATCHED])


def main() -> None:
    try:
        event = read_event()
    except BadEvent:
        event = {}
    root = hand_worktree(event) or project_dir(event)
    if event.get("stop_hook_active") or not (root / "tools" / "verify.py").is_file():
        return
    head = git(root, "rev-parse", "HEAD")
    if head is None or phase(root)[0] != "implementation":
        return
    head = head.strip()
    changed = changed_under(root, [*CodeFolders(root).folders, *WATCHED])
    marker = root / VERIFY_MARKER
    before = marker.read_text().split("\n") if marker.is_file() else []
    state = f"{head} {state_of(root, changed or [])}"
    if not changed:
        moved = committed_since(root, head, before)
        if moved == [] and before[:1] != [state]:
            if not before:
                note_start(root, head)
            return
        if moved and before and before[0].split(" ")[1:] == [state_of(root, moved)]:
            before[0] = state  # the state that was judged is now committed, and no other work
            marker.write_text("\n".join(before))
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
