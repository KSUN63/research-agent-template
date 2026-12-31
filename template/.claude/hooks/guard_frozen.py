#!/usr/bin/env python3
"""PreToolUse: refuse a change to ``docs/plan/frozen/`` unless a person unlocked it.

Pressure to adjust a frozen value arrives both when results are encouraging and when they
are disappointing, so this rule does not depend on the model remembering it.

This guard fails closed. Input that it cannot read, and a crash, both block the tool call
with exit code 2, because Claude Code treats every other failure of a hook as "proceed".

The guard covers the file tools and the plain shell forms. Reading a frozen value is allowed:
through a program that only reads, or through Python code in the command that opens, parses
and prints and does nothing else. A script that is named by its path is refused, because the
guard does not see what it does. A shell command can still write
a file in ways that no pattern sees. ``tools/check_frozen.py`` reads the diff in pre-commit
and in CI, and that check is the one that holds for every author.

To change a frozen value, a person starts the session with ``UNFREEZE=1`` in the
environment and records the decision in ``docs/plan/README.md``.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import (
    BadEvent,
    emit,
    holding_checkout,
    project_dir,
    read_event,
    shell_may_write,
)

GUARDED = Path("docs") / "plan" / "frozen"


def block(reason: str) -> None:
    print(reason, file=sys.stderr)
    raise SystemExit(2)


NOTE = '`python3 tools/tasks.py note <path> --reason "<why>"`'


def task_in_work(root: Path, rel: Path) -> tuple[int, bool]:
    """Return a task in work that the user approved, and whether it names *rel* as its own.

    A shell command names no single file, so for the whole folder the task counts when it
    names any frozen file, and the check at the commit holds the change to the named ones.
    """
    tools = root / "tools"
    if not (tools / "tasks.py").is_file():
        return 0, False
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import tasks

    held = tasks.of(root)
    found = held.in_work()
    for number in found:
        task = held.table[number]
        if bool(task.frozen) if rel == GUARDED else task.names(rel.as_posix()):
            return number, True
    return (found[0] if found else 0), False


def main() -> None:
    try:
        event = read_event()
    except BadEvent as exc:
        block(f"guard_frozen could not read its input, so it blocks: {exc}")
    root = project_dir(event)
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        block("guard_frozen received no tool_input, so it blocks.")

    if event.get("tool_name") == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str):
            block("guard_frozen received a Bash call with no command text, so it blocks.")
        if not shell_may_write(command, GUARDED):
            return
        rel = GUARDED
    else:
        raw = tool_input.get("file_path", tool_input.get("notebook_path"))
        if not isinstance(raw, str) or not raw:
            block("guard_frozen received a file tool call with no path, so it blocks.")
        target = Path(raw)
        if not target.is_absolute():
            target = Path(event.get("cwd") or root) / target
        root = holding_checkout(root, target)
        try:
            rel = target.resolve().relative_to(root)
        except ValueError:
            return  # outside the project
        if GUARDED not in rel.parents:
            return

    if os.environ.get("UNFREEZE") == "1":
        emit(
            {
                "systemMessage": f"UNFREEZE=1 is set. A change under {rel} is allowed. "
                "The decision log in docs/plan/README.md needs an entry, and the check in "
                "pre-commit and in CI passes once the reason is recorded for the file as it "
                f"then reads ({NOTE}) and the user has allowed that change."
            }
        )
        return

    task, named = task_in_work(root, rel)
    if named:
        emit(
            {
                "systemMessage": f"{rel} holds frozen values, and task {task}, which the user "
                "approved and which is in work, names frozen files that it may change. A "
                "change of a file that it names is the agent's decision, and the user reads "
                "it when they accept the task. The decision log in docs/plan/README.md needs "
                "an entry, and the check in pre-commit and in CI passes once the reason is "
                f"recorded for the file as it then reads: {NOTE}. A frozen file that the task "
                "does not name still needs the user."
            }
        )
        return
    unnamed = (
        f" Task {task} is in work, and it does not name this file among its frozen files, so "
        "the change is not the agent's decision."
        if task
        else ""
    )

    emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": (
                    f"{rel} holds frozen values. A change during a run makes every result that "
                    f"was recorded under the old value unreproducible.{unnamed} A change is a "
                    "decision that a person takes, unless a task that the user approved names "
                    "the file among its frozen files: the session starts with UNFREEZE=1, and "
                    "the decision log in docs/plan/README.md records the reason. Without that, "
                    "report the problem and leave the value as it is."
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
        print(f"guard_frozen failed, so it blocks: {exc!r}", file=sys.stderr)
        raise SystemExit(2) from exc
