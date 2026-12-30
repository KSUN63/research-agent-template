#!/usr/bin/env python3
"""PreToolUse: refuse a change to a committed check while a step is in work.

The step is judged by the tests, the tools, the hooks and the CI workflow that are committed
(``tools/check_locks.py`` lists them). An agent whose change fails a check is under pressure
to change the check, so this rule does not depend on the model resisting it. The lock holds
from the approval of the step's registration until the record is closed.

The approved registration may name checks in the row ``Checks that change`` of its Discretion
part; those are open during the step. A person who needs another edit starts the session with
``UNLOCK_CHECKS=1`` and records the decision in ``docs/plan/README.md``.

A file is judged in the checkout that holds it: the last commit there says which checks are
committed, and the step records there say whether a step is in work and what it may change.
The agent of a ticket works in a worktree of its own while its shell opens in the lead's
checkout, so a relative path is read after the ``cd`` of its command. A ticket that was
reopened for a follow-up (``sequencing.md`` 5.12) keeps its lock, although its record is settled.

This guard fails closed, as ``guard_frozen.py`` does. It sees the file tools and the plain
shell forms only, and it follows a ``cd`` only into a folder that is written out.
``tools/check_locks.py`` reads the diff in ``tools/verify.py``, pre-commit and CI, and that
check holds for every way of writing a file.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import (
    BadEvent,
    emit,
    holding_checkout,
    project_dir,
    read_event,
    reopened,
)

WRITERS = {"rm", "mv", "cp", "tee", "truncate", "patch", "dd", "ln", "install", "rsync"}
IN_PLACE = re.compile(r"^-[a-zA-Z]*i")
REDIRECT = re.compile(r">+[ \t]*([^\s;&|]+)")
CD = re.compile(r"""[\s({]*cd[ \t]+("[^"]*"|'[^']*'|[^\s)]+)""")
ENDS_A_WORD = " \t;&|\n"


def quoted(part: str) -> list[bool]:
    """Return, for each character of *part*, whether it stands inside quotes.

    The quote characters themselves count as inside. A quote that is never closed holds to
    the end of the part, as a shell would read the rest of the line.
    """
    inside: list[bool] = []
    open_quote = ""
    for letter in part:
        if open_quote:
            inside.append(True)
            open_quote = "" if letter == open_quote else open_quote
        elif letter in "\"'":
            open_quote = letter
            inside.append(True)
        else:
            inside.append(False)
    return inside


def redirect_targets(part: str) -> list[str]:
    """Return the files that the redirects of *part* write, in the order they appear.

    An angle bracket inside quotes is text and not a redirect, so a commit message such as
    ``-m "... <noreply@example.org>"`` names no file. A quoted target is taken whole, spaces
    included. A redirect with no target after it is left out: an empty name would otherwise
    be read as the folder the shell stands in, and every file under it would count as
    written.
    """
    inside = quoted(part)
    targets: list[str] = []
    at = 0
    while at < len(part):
        if part[at] != ">" or inside[at]:
            at += 1
            continue
        while at < len(part) and part[at] == ">":
            at += 1
        while at < len(part) and part[at] in " \t":
            at += 1
        start = at
        while at < len(part) and (inside[at] or part[at] not in ENDS_A_WORD):
            at += 1
        if name := part[start:at].strip("'\""):
            targets.append(name)
    return targets


def block(reason: str) -> None:
    print(reason, file=sys.stderr)
    raise SystemExit(2)


def written_paths(command: str, start: Path) -> list[Path]:
    """Return the paths that a plain writer in a shell command may change.

    The shell opens in *start*, and a ``cd`` moves the parts after it. In a subshell or a
    here-document it may not reach them, so there a path is read against both folders.
    """
    written: list[Path] = []
    here = start
    for part in re.split(r"&&|\|\||[;|\n]", command):
        moved = CD.match(part)
        if moved:
            to = here / Path(moved.group(1).strip("'\"")).expanduser()
            here = to if to.is_dir() else here
            continue
        found = redirect_targets(part)
        words = [w.strip("'\"()") for w in REDIRECT.sub(" ", part).split()]
        words = [w for w in words if w]
        folder = here
        if words[:2] == ["git", "-C"] and len(words) > 2:
            folder = here / words[2]
            words = ["git", *words[3:]]
        program = words[0] if words else ""
        if program == "cp":
            found += words[-1:]  # the other words are read
        elif (
            program in WRITERS
            or (program == "git" and words[1:2] in (["rm"], ["mv"], ["apply"]))
            or (program in ("sed", "perl") and any(IN_PLACE.match(w) for w in words[1:]))
        ):
            found += words[1:]
        folders = [folder, start] if "(" in command or "<<" in command else [folder]
        # A name that is empty once its quotes and brackets are gone would stand for the
        # folder itself, and every file under it would then count as written.
        names = [name for w in found if (name := w.strip("'\"()"))]
        written += [f / Path(name).expanduser() for name in names for f in folders]
    return written


def locked(project: Path, target: Path) -> str | None:
    """Return the locked path that a write to *target* would change, or ``None``."""
    import check_locks
    import step_record

    # A folder is judged with its content, also when it is the root of a worktree.
    root = holding_checkout(project, target / "x" if target.is_dir() else target)
    locks = check_locks.Locks(root)
    try:
        rel = target.resolve().relative_to(root).as_posix()
    except ValueError:
        return None  # outside the project
    follow_up = reopened(root)
    if not (follow_up or locks.in_force()) or not locks.resolves("HEAD"):
        return None
    names = [rel]
    if target.is_dir():  # a folder that is removed or replaced takes its checks with it
        listing = locks.git("ls-tree", "-r", "--name-only", "HEAD", "--", rel)
        names = listing.splitlines()
    allowed = locks.open_declarations()
    for record in step_record.StepRecords(root).all():
        if record.name == follow_up:  # settled, and its agreement holds for the follow-up
            allowed |= check_locks.declared_by(record)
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
    folder = Path(event.get("cwd") or root)

    if event.get("tool_name") == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str):
            block("guard_checks received a Bash call with no command text, so it blocks.")
        targets = written_paths(command, folder)
    else:
        raw = tool_input.get("file_path", tool_input.get("notebook_path"))
        if not isinstance(raw, str) or not raw:
            block("guard_checks received a file tool call with no path, so it blocks.")
        targets = [folder / raw]

    hit = next((h for h in (locked(root, t) for t in dict.fromkeys(targets)) if h), None)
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
