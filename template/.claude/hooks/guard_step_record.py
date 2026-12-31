#!/usr/bin/env python3
"""PreToolUse: keep an approved registration, and the user's approvals, out of an agent's reach.

A step record in ``docs/plan/steps/`` states what a step expects before the work. Once a
result exists there is pressure to reword the expectation so that it fits, and this guard
does not depend on the model resisting it. It denies:

- an edit that changes the registration of an approved record, a closed record above
  ``Amendments``, or an entry that stands under the ``Amendments`` of a closed record;
- an edit that changes the lines ``Status``, ``Approved by``, ``Registered`` or ``Plan
  reviewed by``, unless the new record states the registration of a plan row that the user
  approved (``sequencing.md`` 5.8);
- an edit that writes ``Status: approved`` into ``docs/plan/PLAN.md``;
- an edit of ``docs/plan/approvals.jsonl`` or of ``docs/plan/task-log.jsonl``, or a shell
  command that may write one of them;
- a shell command that runs ``step_record.py approve`` or ``accept``, or ``approve.py sign``
  or ``adopt``, which are the user's terminal commands, that starts the hook
  ``record_approval.py``, or that may write under ``docs/plan/steps/`` where the guard cannot
  see the result.

An approval is an entry of ``docs/plan/approvals.jsonl`` (``tools/approvals.py``), so a line
of text that passes this guard still approves nothing, and ``tools/step_record.py check``
says so in pre-commit and in CI. The guard reads commands by their text. An agent that sets
out to write an entry can still do it, for example with a script, and the entry is then a
dated line in the diff that the user reads. The guard tells an agent that does not set out
to do it where the user's approval comes from, before it has written a line that will not
count.

This guard fails closed, as ``guard_frozen.py`` does.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import (
    READ_ONLY_GIT,
    BadEvent,
    emit,
    holding_checkout,
    project_dir,
    read_event,
    shell_may_write,
    step_records,
)
from _shell import ShellError, parts

GUARDED = Path("docs") / "plan" / "steps"
PLAN = Path("docs") / "plan" / "PLAN.md"
APPROVALS = Path("docs") / "plan" / "approvals.jsonl"
TASK_LOG = Path("docs") / "plan" / "task-log.jsonl"
PLAN_APPROVED = re.compile(r"^Status:[ \t]*approved\b", re.MULTILINE)
PERSON_COMMAND = re.compile(
    r"(step_record\.py\b[^\n;&|]*\s(approve|accept)|"
    r"approve\.py\b[^\n;&|]*\s(sign|adopt))(\s|$)"
)
PERSON_WORDS = {"step_record.py": {"approve", "accept"}, "approve.py": {"sign", "adopt"}}
# The hook that records the user's answer. Only the question prompt starts it.
APPROVAL_HOOK = re.compile(r"\bpython[0-9.]*\b[^\n;&|]*\brecord_approval\.py\b")
GIT_ALLOWED = READ_ONLY_GIT | {"add", "commit"}
SIGNED = (
    "An approval is an entry of docs/plan/approvals.jsonl, which is written when the user "
    "chooses `Approve` in the question prompt, or approves in a terminal of their own. A line "
    "that an agent writes approves nothing. Show the user what `python3 tools/approve.py` "
    "lists, and ask them with the question that `python3 tools/approve.py ask` prints."
)
LOGGED = (
    "It is the record of what an agent decided inside an approved task, and the acceptance of "
    "the task shows it to the user. The tools write it: `python3 tools/tasks.py drop`, `note`, "
    "`stop` and `end`, and `python3 tools/step_record.py register`. The file only grows, so a "
    "correction is a new entry."
)


def block(reason: str) -> None:
    print(reason, file=sys.stderr)
    raise SystemExit(2)


def deny(reason: str) -> None:
    emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }
    )


def runs_person_command(command: str) -> bool:
    """Return whether the command may run a command that approves in the name of the user."""
    try:
        found = parts(command)
    except ShellError:
        return bool(PERSON_COMMAND.search(command))
    for part in found:
        for tool, verbs in PERSON_WORDS.items():
            named = [i for i, word in enumerate(part.words) if tool in word]
            if named and verbs & set(part.words[named[0] :]):
                return True
        if any(PERSON_COMMAND.search(text) for text in [*part.quoted, *part.bodies]):
            return True
    return False


def shell_reason(command: str) -> str | None:
    """Return why a shell command is denied, or ``None``."""
    if runs_person_command(command):
        return f"This command approves in the name of the user, so the user runs it. {SIGNED}"
    if APPROVAL_HOOK.search(command):
        return f"This command starts the hook that records the user's answer. {SIGNED}"
    if shell_may_write(command, APPROVALS, GIT_ALLOWED):
        return f"This command may write {APPROVALS}. {SIGNED}"
    if shell_may_write(command, TASK_LOG, GIT_ALLOWED):
        return f"This command may write {TASK_LOG}. {LOGGED}"
    if shell_may_write(command, GUARDED, GIT_ALLOWED):
        return (
            f"This command may write under {GUARDED}, where this guard cannot compare the "
            "result with the locked registration. The Write and Edit tools change a step "
            "record, and `git add` and `git commit` stage it."
        )
    return None


def text_after(tool_name: object, tool_input: dict[str, object], target: Path) -> str | None:
    """Return the text that the file would hold after the tool call, or ``None``."""
    if tool_name == "Write":
        content = tool_input.get("content")
        return content if isinstance(content, str) else None
    old, new = tool_input.get("old_string"), tool_input.get("new_string")
    if not (isinstance(old, str) and isinstance(new, str) and target.is_file()):
        return None
    current = target.read_text(errors="replace")
    if old not in current:
        return None  # the Edit tool refuses this call itself
    return (
        current.replace(old, new) if tool_input.get("replace_all") else current.replace(old, new, 1)
    )


def main() -> None:
    try:
        event = read_event()
    except BadEvent as exc:
        block(f"guard_step_record could not read its input, so it blocks: {exc}")
    root = project_dir(event)
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        block("guard_step_record received no tool_input, so it blocks.")

    if event.get("tool_name") == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str):
            block("guard_step_record received a Bash call with no command text, so it blocks.")
        reason = shell_reason(command)
        if reason:
            deny(reason)
        return

    raw = tool_input.get("file_path", tool_input.get("notebook_path"))
    if not isinstance(raw, str) or not raw:
        block("guard_step_record received a file tool call with no path, so it blocks.")
    target = Path(raw)
    if not target.is_absolute():
        target = Path(event.get("cwd") or root) / target
    root = holding_checkout(root, target)
    try:
        rel = target.resolve().relative_to(root)
    except ValueError:
        return  # outside the project
    if rel == APPROVALS:
        deny(f"{rel} holds what the user approved. {SIGNED}")
        return
    if rel == TASK_LOG:
        deny(f"{rel} is written by the tools. {LOGGED}")
        return
    if rel == PLAN:
        after_plan = text_after(event.get("tool_name"), tool_input, target)
        if after_plan is None:
            return
        before_plan = target.read_text(errors="replace") if target.is_file() else ""
        head = re.split(r"^## ", after_plan, maxsplit=1, flags=re.MULTILINE)[0]
        before_head = re.split(r"^## ", before_plan, maxsplit=1, flags=re.MULTILINE)[0]
        if PLAN_APPROVED.search(head) and not PLAN_APPROVED.search(before_head):
            deny(
                f"{rel}: the line `Status: approved` shows the user's approval of the plan, and "
                "the tools write it together with the entry of the approval. A typed "
                "instruction to write it approves nothing, also when it comes from the user. "
                f"{SIGNED}"
            )
        return
    if rel.parent != GUARDED or rel.suffix != ".md" or rel.name == "README.md":
        return
    if step_records(root) is None:
        return  # a project without the tool has no locks to keep

    import step_record

    after_text = text_after(event.get("tool_name"), tool_input, target)
    if after_text is None:
        return
    before = step_record.StepRecord.read(target) if target.is_file() else None
    reason = step_record.agent_change(before, step_record.StepRecord(rel.name, after_text), root)
    if reason:
        deny(f"{rel}: {reason}.")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # a crash must block, never allow
        print(f"guard_step_record failed, so it blocks: {exc!r}", file=sys.stderr)
        raise SystemExit(2) from exc
