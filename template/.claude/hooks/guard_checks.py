#!/usr/bin/env python3
"""PreToolUse: refuse a change to a committed check while a step is in work.

The step is judged by the tests, the tools, the hooks and the CI workflow that are committed
(``tools/check_locks.py`` lists them). An agent whose change fails a check is under pressure
to change the check, so this rule does not depend on the model resisting it. The lock holds
from the approval of the step's registration until the record is closed.

The approved registration may name checks in the row ``Checks that change`` of its Discretion
part; those are open during the step. A person who needs another edit starts the session with
``UNLOCK_CHECKS=1`` and records the decision in ``docs/plan/README.md``.

This guard fails closed, as ``guard_frozen.py`` does. It sees the file tools and the plain
shell forms only. ``tools/check_locks.py`` reads the diff in ``tools/verify.py``, pre-commit
and CI, and that check holds for every way of writing a file.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from _common import BadEvent, emit, project_dir, read_event

WRITERS = {"rm", "mv", "cp", "tee", "truncate", "patch", "dd", "ln", "install", "rsync"}
IN_PLACE = re.compile(r"^-[a-zA-Z]*i")
REDIRECT = re.compile(r">+[ \t]*([^\s;&|]+)")


def block(reason: str) -> None:
    print(reason, file=sys.stderr)
    raise SystemExit(2)


def written_paths(command: str) -> list[str]:
    """Return the words of a shell command that a plain writer may change."""
    found = REDIRECT.findall(command)
    for part in re.split(r"&&|\|\||[;|\n]", command):
        words = [w.strip("'\"") for w in REDIRECT.sub(" ", part).split()]
        if not words:
            continue
        program = words[0]
        if program == "cp":
            found += words[-1:]  # the other words are read
        elif (
            program in WRITERS
            or (program == "git" and words[1:2] in (["rm"], ["mv"], ["apply"]))
            or (program in ("sed", "perl") and any(IN_PLACE.match(w) for w in words[1:]))
        ):
            found += words[1:]
    return [w.strip("'\"") for w in found]


def locked(locks: Any, root: Path, folder: Path, raw: str) -> str | None:
    """Return the locked path that a write to *raw* would change, or ``None``."""
    import check_locks

    target = Path(raw) if Path(raw).is_absolute() else folder / raw
    try:
        rel = target.resolve().relative_to(root).as_posix()
    except ValueError:
        return None  # outside the project
    names = [rel]
    if target.is_dir():  # a folder that is removed or replaced takes its checks with it
        listing = locks.git("ls-tree", "-r", "--name-only", "HEAD", "--", rel)
        names = listing.splitlines()
    allowed = locks.open_declarations()
    for name in names:
        if (
            check_locks.is_check(name)
            and locks.committed(name)
            and not any(check_locks.covers(a, name) for a in allowed)
        ):
            return str(name)
    return None


def main() -> None:
    try:
        event = read_event()
    except BadEvent as exc:
        block(f"guard_checks could not read its input, so it blocks: {exc}")
    root = project_dir(event)
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        block("guard_checks received no tool_input, so it blocks.")
    if not (root / "tools" / "check_locks.py").is_file():
        return  # a project without the tool has no locks to keep
    sys.path.insert(0, str(root / "tools"))
    import check_locks

    if event.get("tool_name") == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str):
            block("guard_checks received a Bash call with no command text, so it blocks.")
        targets = written_paths(command)
    else:
        raw = tool_input.get("file_path", tool_input.get("notebook_path"))
        if not isinstance(raw, str) or not raw:
            block("guard_checks received a file tool call with no path, so it blocks.")
        targets = [raw]

    locks = check_locks.Locks(root)
    if not targets or not locks.in_force() or not locks.resolves("HEAD"):
        return
    folder = Path(event.get("cwd") or root)
    hit = next((h for h in (locked(locks, root, folder, t) for t in targets) if h), None)
    if hit is None:
        return
    if os.environ.get("UNLOCK_CHECKS") == "1":
        emit(
            {
                "systemMessage": f"UNLOCK_CHECKS=1 is set. A change of {hit} is allowed. "
                "The decision log in docs/plan/README.md needs a row that names it."
            }
        )
        return
    emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": (
                    f"{hit} is a committed check, and it judges the step in work. A check that "
                    "changes during the work that it judges shows nothing. The approved "
                    "registration of the step does not name it in the row 'Checks that change' "
                    "of its Discretion part. Correct the code. When the check itself is wrong, "
                    "report that to the user, who decides (sequencing.md 5.10, second edge). A "
                    "new test goes in a new file."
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
        print(f"guard_checks failed, so it blocks: {exc!r}", file=sys.stderr)
        raise SystemExit(2) from exc
