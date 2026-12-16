#!/usr/bin/env python3
"""PreToolUse and PostToolUse of the question prompt: record the user's approval of the plan.

The approval of the plan is the decision of a person, and the agent must not write it. The
answer to a question prompt comes from the user and reaches this hook without passing through
the agent, so the hook can record it.

Only one question counts, and it names the project, because a session in an outer folder may
hold several. Before the question is shown, the hook refuses one that offers the approval in
other words, that lets several answers be chosen, or that brings its own answer. It also keeps
a hash of the plan, so that a plan that changed while the question was open is not approved.

A typed message does not count, because the UserPromptSubmit event also fires for the messages
of subagents and of other sessions.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from _common import BadEvent, context, emit, git, project_dir, read_event, state_of

PLAN = "docs/plan/PLAN.md"
MARKER = Path(".claude") / ".approval_question"
APPROVE = "Approve the plan"
START, END = "Do you approve the plan of ", " and the resources that it uses?"


def refuse(reason: str) -> None:
    emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }
    )


def check_question(root: Path, tool_input: dict[str, Any]) -> None:
    """Refuse an unclear question about the approval, and remember the plan of a clear one."""
    for question in tool_input.get("questions") or []:
        labels = [option.get("label") for option in question.get("options") or []]
        text = str(question.get("question"))
        if APPROVE not in labels and not text.startswith(START):
            continue
        clear = text.startswith(START) and text.endswith(END) and APPROVE in labels
        if not clear or question.get("multiSelect") or tool_input.get("answers"):
            refuse(
                "The answer to this question would not be recorded as the approval of the plan. "
                f"The question that counts is `{START}{root.name}{END}`, with the option "
                f"`{APPROVE}`, one choice, and no answer filled in."
            )
            return
        if text == f"{START}{root.name}{END}":
            (root / MARKER).write_text(state_of(root, [PLAN]), encoding="utf-8")


def record(root: Path, answers: dict[str, Any]) -> None:
    """Approve the plan when the user chose to, and tell the agent what was recorded."""
    marker = root / MARKER
    asked = marker.read_text(encoding="utf-8") if marker.is_file() else ""
    answer = answers.get(f"{START}{root.name}{END}")
    if answer is None:
        return  # another question, or the plan of another project
    marker.unlink(missing_ok=True)
    if answer != APPROVE:
        return
    name = (git(root, "config", "user.name") or "").strip()
    if asked != state_of(root, [PLAN]):
        outcome = f"{PLAN} changed while the question was open, so the user has to see it again."
    elif not name:
        outcome = "git has no user.name here, so the approval has no name to be recorded under."
    else:
        tool = str(root / "tools" / "step_record.py")
        done = subprocess.run(
            [sys.executable, tool, "approve", "plan", "--by", name],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if done.returncode == 0:
            context(
                "PostToolUse",
                f"The user approved the plan, and this hook recorded it in {PLAN} under the "
                f"name {name}.",
            )
            return
        outcome = (done.stdout or done.stderr).strip()
    context("PostToolUse", f"The approval was not recorded. {outcome}")


def main() -> None:
    try:
        event = read_event()
    except BadEvent:
        return  # nothing is recorded, so the plan stays unapproved
    root = project_dir(event)
    if event.get("hook_event_name") == "PreToolUse":
        check_question(root, event.get("tool_input") or {})
        return
    response = event.get("tool_response")
    answers = response.get("answers") if isinstance(response, dict) else None
    if isinstance(answers, dict):
        record(root, answers)


if __name__ == "__main__":
    main()
