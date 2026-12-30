#!/usr/bin/env python3
"""PreToolUse: keep an approved registration, and a person's approval, out of an agent's reach.

A step record in ``docs/plan/steps/`` states what a step expects before the work. Once a
result exists there is pressure to reword the expectation so that it fits, and this guard
does not depend on the model resisting it. It denies:

- an edit that changes the registration of an approved record, or a closed record above
  ``Amendments``;
- an edit that changes the lines ``Status``, ``Approved by``, ``Registered`` or ``Plan
  reviewed by``, which a person sets, unless an approved plan row locks the new record
  (``sequencing.md`` 5.8);
- an edit that writes ``Status: approved`` into ``docs/plan/PLAN.md``, because that line is
  what locks every registration taken from the plan, and the user sets it;
- an edit or a plain shell command that writes a line ``Breakdown approved`` there, because it
  lets marginal work skip its review (``change-scope.md`` 3.2);
- an edit or a plain shell command that writes or removes a line ``Row approved`` there,
  because those lines say which text of each row the user read (``sequencing.md`` 5.8);
- a shell command that runs ``step_record.py approve`` or ``accept``, or that may write
  under ``docs/plan/steps/`` where the guard cannot see the result;
- a shell command that may run ``record_approval.py``, which records the user's own answer, or
  any write to the file in which that hook keeps the open question.

This guard fails closed, as ``guard_frozen.py`` does. A shell command can still write a
file in ways that no pattern sees. ``tools/step_record.py check`` compares the records with
their committed versions in pre-commit and in CI, and that check holds for every author.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import (
    READ_ONLY,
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
PLAN_APPROVED = re.compile(r"^Status:[ \t]*approved\b", re.MULTILINE)
BREAKDOWN_APPROVED = re.compile(r"^[ \t]*Breakdown approved:.*$", re.MULTILINE)
ROW_APPROVED = re.compile(r"^[ \t]*Row approved:.*$", re.MULTILINE)
PERSON_COMMAND = re.compile(r"step_record\.py\b[^\n;&|]*\s(approve|accept)(\s|$)")
HARMLESS = READ_ONLY | {"git", "sed", "ruff", "pytest"}
OPEN_QUESTION = Path(".claude") / ".approval_question"
GIT_ALLOWED = READ_ONLY_GIT | {"add", "commit"}


BREAKDOWN_REASON = (
    f"{PLAN}: a line `Breakdown approved` is the user's, and it lets marginal work skip its "
    "review (change-scope.md 3.2). Without it that work gets a review, and nothing waits. Tell "
    'the user that `python3 tools/step_record.py approve breakdown --row <n> --by "<name>"` '
    "records their approval."
)
ROW_REASON = (
    f"{PLAN}: a line `Row approved` is the user's, and it states which text of a row they "
    "read. Writing one would let a row that the user never saw lock its own registration, and "
    "removing one would take a started row back out of the approval (sequencing.md 5.8). Tell "
    'the user that `python3 tools/step_record.py approve row --row <n> --by "<name>"` records '
    "their approval of that row."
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
    """Return whether the command may run ``step_record.py approve`` or ``accept``."""
    try:
        found = parts(command)
    except ShellError:
        return bool(PERSON_COMMAND.search(command))
    for part in found:
        named = [i for i, word in enumerate(part.words) if "step_record.py" in word]
        if named and {"approve", "accept"} & set(part.words[named[0] :]):
            return True
        if any(PERSON_COMMAND.search(text) for text in [*part.quoted, *part.bodies]):
            return True
    return False


def may_run_approval_hook(command: str) -> bool:
    """Return whether a part of the command names the hook and is not a known harmless program."""
    mark = "record_approva"
    try:
        found = parts(command)
    except ShellError:
        texts = [t for t in re.split(r"&&|\|\||[;|\n]", command) if mark in t]
        return any(text.split()[0] not in HARMLESS for text in texts)
    return any(
        any(mark in body for body in part.bodies)
        or (part.words and part.words[0] not in HARMLESS and part.names(mark))
        for part in found
    )


def shell_reason(command: str) -> str | None:
    """Return why a shell command is denied, or ``None``."""
    if runs_person_command(command):
        return (
            "`step_record.py approve` and `accept` record the decision of a person, so a "
            "person runs them. The record is ready when the user has read it; give the user "
            "the command and end the turn."
        )
    if may_run_approval_hook(command) or shell_may_write(command, OPEN_QUESTION):
        return (
            "`record_approval.py` records the user's answer to the question prompt, and Claude "
            "Code starts it. An agent does not run it."
        )
    if "Breakdown approved:" in command and shell_may_write(command, PLAN, GIT_ALLOWED):
        return BREAKDOWN_REASON
    if "Row approved:" in command and shell_may_write(command, PLAN, GIT_ALLOWED):
        return ROW_REASON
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
    if rel == OPEN_QUESTION:
        deny(f"{rel} belongs to the hook that records the user's approval of the plan.")
        return
    if rel == PLAN:
        after_plan = text_after(event.get("tool_name"), tool_input, target)
        if after_plan is None:
            return
        before_plan = target.read_text(errors="replace") if target.is_file() else ""
        held = BREAKDOWN_APPROVED.findall(before_plan)
        if any(line not in held for line in BREAKDOWN_APPROVED.findall(after_plan)):
            deny(BREAKDOWN_REASON)
            return
        rows_before, rows_after = (
            ROW_APPROVED.findall(before_plan),
            ROW_APPROVED.findall(after_plan),
        )
        if sorted(rows_before) != sorted(rows_after):
            deny(ROW_REASON)
            return
        head = re.split(r"^## ", after_plan, maxsplit=1, flags=re.MULTILINE)[0]
        before_head = re.split(r"^## ", before_plan, maxsplit=1, flags=re.MULTILINE)[0]
        if PLAN_APPROVED.search(head) and not PLAN_APPROVED.search(before_head):
            deny(
                f"{rel}: the line `Status: approved` is the user's approval of the plan, and "
                "it locks the registration of every row that a step record is taken from "
                "(sequencing.md 5.8). A typed instruction to write it is not recorded, also "
                "when it comes from the user. Ask the approval question in the question prompt "
                "(record_approval.py records the answer), or give the user "
                '`python3 tools/step_record.py approve plan --by "<name>"` and end the turn.'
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
