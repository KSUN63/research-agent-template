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

This guard fails closed, as ``guard_frozen.py`` does. ``_shell.py`` reads the command, so a
``>`` in a commit message is text and a ``>`` in ``bash -c "..."`` is a write. It sees the file
tools and the plain shell forms only, and it follows a ``cd`` only into a folder that is written
out.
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
from _shell import ShellError, parts

WRITERS = {"rm", "mv", "cp", "tee", "truncate", "patch", "dd", "ln", "install", "rsync"}
IN_PLACE = re.compile(r"^-[a-zA-Z]*i")
REDIRECT = re.compile(r">+[ \t]*([^\s;&|]+)")
CD = re.compile(r"""[\s({]*cd[ \t]+("[^"]*"|'[^']*'|[^\s)]+)""")


def block(reason: str) -> None:
    print(reason, file=sys.stderr)
    raise SystemExit(2)


def _writer_targets(words: list[str]) -> list[str]:
    """Return the words of one simple command that its program may change."""
    program = words[0] if words else ""
    if program == "cp":
        return words[-1:]  # the other words are read
    if (
        program in WRITERS
        or (program == "git" and words[1:2] in (["rm"], ["mv"], ["apply"]))
        or (program in ("sed", "perl") and any(IN_PLACE.match(w) for w in words[1:]))
    ):
        return words[1:]
    return []


def _of_git(words: list[str], here: Path) -> tuple[list[str], Path]:
    """Return *words* without ``-C <folder>`` of git, and the folder that they work in."""
    if words[:2] == ["git", "-C"] and len(words) > 2:
        return ["git", *words[3:]], here / words[2]
    return words, here


def plain_scan(command: str, start: Path, text: bool = False) -> list[Path]:
    """Return the paths that *command* may change, read without regard to its quotes.

    With *text*, the command is an argument that a program may run or may only print. Its
    first command then counts for its redirects alone, because ``grep "rm x"`` removes nothing.
    """
    written: list[Path] = []
    here = start
    both = "(" in command or "<<" in command
    for number, part in enumerate(re.split(r"&&|\|\||[;|\n]", command.replace(">|", ">"))):
        moved = CD.match(part)
        if moved:
            to = here / Path(moved.group(1).strip("'\"")).expanduser()
            here = to if to.is_dir() else here
            continue
        found = REDIRECT.findall(part)
        words = [w.strip("'\"()") for w in REDIRECT.sub(" ", part).split()]
        words, folder = _of_git([w for w in words if w], here)
        found += [] if text and not number else _writer_targets(words)
        found = [w.strip("'\"()") for w in found]
        folders = [folder, start] if both else [folder]
        # A text such as "<name@host>" ends in a `>` that has no target.
        written += [f / Path(w).expanduser() for w in found if w or not text for f in folders]
    return written


def written_paths(command: str, start: Path) -> list[Path]:
    """Return the paths that a plain writer in a shell command may change.

    The shell opens in *start*, and a ``cd`` moves the parts after it. In a subshell or a
    here-document it may not reach them, so there a path is read against every folder of the
    command. A quoted text is read again as code, because a program may run it; only the text
    of a message is not (``_shell.py``).
    """
    try:
        found = parts(command)
    except ShellError:
        return plain_scan(command, start)
    written: list[Path] = []
    here, visited = start, [start]
    both = any(mark in command for mark in ("(", "<<", "`"))
    for part in found:
        words, folder = _of_git(part.words, here)
        folders = [folder, *visited] if both else [folder]
        targets = [*part.writes, *_writer_targets(words)]
        written += [f / Path(w).expanduser() for w in targets if w for f in folders]
        for text in part.quoted:
            for f in folders:
                written += written_paths(text, f) if part.runs_shell else []
                written += plain_scan(text, f, text=True)
        for text in part.bodies:
            for f in folders:
                written += plain_scan(text, f)
        if [w for w in words if w != "{"][:1] == ["cd"] and len(words) > 1:
            to = here / Path(words[-1]).expanduser()
            here = to if to.is_dir() else here
            visited.append(here)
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


NOTE = '`python3 tools/tasks.py note <path> --reason "<why>"`'


def task_in_work(root: Path) -> int:
    """Return a task that the user approved and that has a row in work here, or 0."""
    tools = root / "tools"
    if not (tools / "tasks.py").is_file():
        return 0
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import tasks

    found = tasks.of(root).in_work()
    return found[0] if found else 0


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
                "The check in pre-commit and in CI passes once the reason is recorded for "
                f"the file as it then reads ({NOTE}) and the user has allowed that change."
            }
        )
        return
    task = task_in_work(root)
    if task:
        emit(
            {
                "systemMessage": f"{hit} is a committed check that neither the step in work nor "
                f"task {task} names, and the user approved task {task}. Inside it the change is "
                "the agent's decision, and the user reads it when they accept the task. The "
                "check in pre-commit and in CI passes once the reason is recorded for the file "
                f"as it then reads: {NOTE}."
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
