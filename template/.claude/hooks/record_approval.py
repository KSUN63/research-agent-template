#!/usr/bin/env python3
"""PreToolUse and PostToolUse of the question prompt: record the user's approval of the plan.

The approval of the plan is the decision of a person, and the agent must not write it. The
answer to a question prompt comes from the user and reaches this hook without passing through
the agent, so the hook can record it.

Only one question counts. It names the project, because a session in an outer folder may hold
several, and it is the only question of its prompt. A question that offers the approval in
another way is refused before it is shown, so that no answer is lost. The hook keeps the id of
the prompt and a hash of the plan and its resources. An answer to another prompt, an answer
with a condition, and a plan that changed while the question was open are not recorded.

A typed message does not count, because the UserPromptSubmit event also fires for the messages
of subagents and of other sessions.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from _common import BadEvent, context, emit, git, project_dir, read_event, state_of

PLAN = "docs/plan/PLAN.md"
ASKED_ABOUT = [PLAN, "docs/plan/README.md", "memory/runs.jsonl"]  # the plan and its resources
MARKER = Path(".claude") / ".approval_question"
PROJECTS = Path(".claude") / "research-projects.json"
APPROVE = "Approve the plan"
START, END = "Do you approve the plan of ", " and the resources that it uses?"
COMMAND = '`python3 tools/step_record.py approve plan --by "<name>"`'


def plain(text: object) -> str:
    """Return *text* with one encoding for each accented letter."""
    return unicodedata.normalize("NFC", str(text))


def read_json(path: Path) -> dict[str, Any]:
    """Return the object that *path* holds, or an empty one when it holds none."""
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def offers_approval(question: dict[str, Any], draft: bool) -> bool:
    """Return whether the user could take the question for the approval of the plan."""
    text = plain(question.get("question"))
    labels = [plain(option.get("label")) for option in question.get("options") or []]
    words = " ".join([text, *labels]).lower()
    in_other_words = re.search(r"\bapprov", words) and re.search(r"\bplan\b", words)
    return text.startswith(START) or APPROVE in labels or bool(draft and in_other_words)


def checkout(root: Path, event: dict[str, Any]) -> Path:
    """Return the checkout in which the session works.

    In a worktree session, ``CLAUDE_PROJECT_DIR`` may name the main checkout, while ``cwd`` is
    in the worktree that holds the plan of the session.
    """
    folder = Path(str(event.get("cwd") or root))

    def shared(place: Path) -> Path | None:
        found = git(place, "rev-parse", "--git-common-dir")
        return (place / found.strip()).resolve() if found else None

    top = git(folder, "rev-parse", "--show-toplevel") if folder.is_dir() else None
    if not top or os.path.samefile(top.strip(), root):
        return root
    same = shared(folder) is not None and shared(folder) == shared(root)
    return Path(top.strip()).resolve() if same else root


def refusal(root: Path, plan_root: Path, tool_input: dict[str, Any]) -> str | None:
    """Return why the prompt is refused, ``""`` when it asks for this approval, or ``None``."""
    questions = tool_input.get("questions") or []
    answers = tool_input.get("answers") or {}
    plan = plan_root / PLAN
    text = plan.read_text(encoding="utf-8", errors="replace") if plan.is_file() else ""
    draft = re.search(r"^Status:[ \t]*draft\b", text.split("\n## ", 1)[0], re.MULTILINE)
    if not any(offers_approval(q, bool(draft)) for q in questions) and not any(
        plain(key).startswith(START) for key in answers
    ):
        return None
    projects = {
        (parent / name).resolve()
        for parent in root.parents
        for name in read_json(parent / PROJECTS).get("projects", {})
    }
    name = plain(root.name)
    others = [plain(project.name) for project in projects if project != root]
    first = questions[0] if questions else {}
    asked = plain(first.get("question"))
    if asked in [f"{START}{other}{END}" for other in others if other != name]:
        return None  # the hook of that project answers
    labels = [option.get("label") for option in first.get("options") or []]
    exact = asked == f"{START}{name}{END}" and APPROVE in labels and not first.get("multiSelect")
    if not exact or len(questions) != 1 or answers:
        return (
            "The answer to this question would not be recorded as the approval of the plan. The "
            f"question that counts is `{START}{name}{END}`, with the option `{APPROVE}`, one "
            "choice, no other question in the prompt, and no answer filled in. A question about "
            "something else passes when it does not speak of approving a plan."
        )
    if name in others:
        return (
            f"Two projects here have a folder named {name}, so the question does not say which "
            f"plan it means. The user runs {COMMAND} in the project instead."
        )
    return ""


def check_question(root: Path, event: dict[str, Any]) -> None:
    """Refuse an unclear question about the approval, and remember the prompt of a clear one."""
    plan_root = checkout(root, event)
    reason = refusal(root, plan_root, event.get("tool_input") or {})
    if reason is None:
        return
    if not reason:
        asked = {
            "prompt": event.get("tool_use_id"),
            "checkout": str(plan_root),
            "state": state_of(plan_root, ASKED_ABOUT),
        }
        (root / MARKER).write_text(json.dumps(asked), encoding="utf-8")
        return
    emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }
    )


def has_condition(response: dict[str, Any]) -> bool:
    """Return whether the prompt returned anything beside the chosen option."""
    notes = response.get("annotations") or {}
    said = [n.get("notes") or n.get("unanswered") for n in notes.values() if isinstance(n, dict)]
    return bool(response.get("response") or response.get("afkTimeoutMs") is not None or any(said))


def approve(root: Path) -> str:
    """Run the approval command, and return what the agent is told."""
    name = (git(root, "config", "user.name") or "").strip()
    if not name:
        return "The approval was not recorded, because git has no user.name here."
    tool = str(root / "tools" / "step_record.py")
    done = subprocess.run(
        [sys.executable, tool, "approve", "plan", "--by", name],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if done.returncode != 0:
        return f"The approval was not recorded. {(done.stdout or done.stderr).strip()}"
    return f"The user approved the plan, and this hook recorded it in {root / PLAN} as {name}."


def record(root: Path, event: dict[str, Any]) -> None:
    """Approve the plan when the user chose to, and tell the agent what was recorded."""
    response = event.get("tool_response")
    answers = response.get("answers") if isinstance(response, dict) else None
    if not isinstance(response, dict) or not isinstance(answers, dict):
        return
    chosen = {plain(text): answer for text, answer in answers.items()}
    answer = chosen.get(f"{START}{plain(root.name)}{END}")
    if answer != APPROVE:
        return
    asked = read_json(root / MARKER)
    plan_root = Path(str(asked.get("checkout") or root))
    (root / MARKER).unlink(missing_ok=True)
    if not asked.get("prompt") or asked["prompt"] != event.get("tool_use_id"):
        told = "The approval was not recorded, because the answer is not to the last prompt."
    elif has_condition(response):
        told = (
            "The approval was not recorded, because the answer came with a note, or the prompt "
            "closed before the user sent it. The user decides again once that is settled."
        )
    elif asked.get("state") != state_of(plan_root, ASKED_ABOUT):
        told = (
            "The approval was not recorded, because the plan or its resources changed while the "
            "question was open. The user has to see them again."
        )
    else:
        told = approve(plan_root)
    context("PostToolUse", told)


def main() -> None:
    try:
        event = read_event()
    except BadEvent:
        return  # nothing is recorded, so the plan stays unapproved
    root = project_dir(event)
    if event.get("hook_event_name") == "PreToolUse":
        check_question(root, event)
    else:
        record(root, event)


if __name__ == "__main__":
    main()
