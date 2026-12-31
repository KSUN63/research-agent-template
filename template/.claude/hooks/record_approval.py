#!/usr/bin/env python3
"""PreToolUse of the question prompt: a question cannot record the approval of the plan.

The approval of the plan is the decision of a person. It is an entry of
``docs/plan/approvals.jsonl`` that the user signs with a key of their own, in a terminal of
their own (``python3 tools/approve.py``). An answer to a question prompt is not a signature:
a hook can fill in such an answer, and this hook runs as the same user of the machine as the
agent's shell, so nothing that it wrote would show who decided.

A question that offers the approval is therefore refused before it is shown, so that the user
is not asked for a click that counts for nothing. A question about something else passes when
it does not speak of approving a plan.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from _common import BadEvent, emit, project_dir, read_event

PLAN = "docs/plan/PLAN.md"
APPROVE = "Approve the plan"
START = "Do you approve the plan of "
COMMAND = "`python3 tools/approve.py`"


def plain(text: object) -> str:
    """Return *text* with one encoding for each accented letter."""
    return unicodedata.normalize("NFC", str(text))


def offers_approval(question: dict[str, Any], draft: bool) -> bool:
    """Return whether the user could take the question for the approval of the plan."""
    text = plain(question.get("question"))
    labels = [plain(option.get("label")) for option in question.get("options") or []]
    words = " ".join([text, *labels]).lower()
    in_other_words = re.search(r"\bapprov", words) and re.search(r"\bplan\b", words)
    return text.startswith(START) or APPROVE in labels or bool(draft and in_other_words)


def refusal(root: Path, event: dict[str, Any]) -> str | None:
    """Return why the prompt is refused, or ``None`` when it does not offer the approval."""
    tool_input = event.get("tool_input") or {}
    questions = tool_input.get("questions") or []
    answers = tool_input.get("answers") or {}
    folder = Path(str(event.get("cwd") or root))
    plan = next((p for p in (folder / PLAN, root / PLAN) if p.is_file()), root / PLAN)
    text = plan.read_text(encoding="utf-8", errors="replace") if plan.is_file() else ""
    draft = re.search(r"^Status:[ \t]*draft\b", text.split("\n## ", 1)[0], re.MULTILINE)
    offered = any(offers_approval(q, bool(draft)) for q in questions if isinstance(q, dict))
    if not offered and not any(plain(key).startswith(START) for key in answers):
        return None
    return (
        "An answer to this question would not approve the plan. The approval is an entry that "
        "the user signs with a key of their own, and a question prompt cannot sign. Show the "
        f"plan and its resources to the user, give them {COMMAND} to run in a terminal of "
        "their own, and end the turn. The command lists what waits, with what each item "
        "covers, and one passphrase signs what the user chooses. A question about something "
        "else passes when it does not speak of approving a plan."
    )


def main() -> None:
    try:
        event = read_event()
    except BadEvent:
        return  # nothing is recorded here, so the plan stays unapproved
    if event.get("hook_event_name") != "PreToolUse":
        return
    reason = refusal(project_dir(event), event)
    if reason:
        emit(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason,
                }
            }
        )


if __name__ == "__main__":
    main()
