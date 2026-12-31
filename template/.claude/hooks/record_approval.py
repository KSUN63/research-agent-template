#!/usr/bin/env python3
"""PreToolUse and PostToolUse of the question prompt: record what the user approves.

An approval is the decision of a person, and the agent must not write it. The answer to a
question prompt comes from the user and reaches this hook without passing through the agent,
so the hook records it as an entry of ``docs/plan/approvals.jsonl``.

Only one question counts: the one that ``python3 tools/approve.py ask`` prints. It names the
checkout, it lists what the approval covers in the words of the tool, and it is the only
question of its prompt. A question that offers an approval in other words is refused before
it is shown, so that no answer is lost and the user reads the tool's words and not the
agent's. The hook keeps the id of the prompt and of the request. An answer to another prompt,
an answer with a note, and a list that changed while the question was open are not recorded.

A typed message does not count, because the UserPromptSubmit event also fires for the messages
of subagents and of other sessions.

This hook cannot show that a person answered. An agent that sets out to do it can start the
hook with an event that it made up, or add a hook that fills in the answer. The entry is
then a dated line in the diff of ``docs/plan/approvals.jsonl``, which the user reads.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from _common import BadEvent, context, emit, git, project_dir, read_event

MARKER = Path(".claude") / ".approval_question"
STARTS = (
    "Do you approve what waits for you in ",
    "Do you confirm the earlier approvals that stand as text in ",
)
APPROVE = "Approve"
ASK = "`python3 tools/approve.py ask`"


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


def desk(plan_root: Path) -> Any:
    """Return the module ``tools/approve.py`` of the checkout, or ``None`` when it has none."""
    tools = plan_root / "tools"
    if not (tools / "approve.py").is_file():
        return None
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import approve

    return approve


def offers_approval(question: dict[str, Any]) -> bool:
    """Return whether the user could take the question for an approval that is recorded."""
    text = plain(question.get("question"))
    labels = [plain(option.get("label")) for option in question.get("options") or []]
    words = " ".join([text, *labels]).lower()
    in_other_words = re.search(r"\b(approv|accept)", words) and re.search(
        r"\b(plan|task|row|registration)s?\b", words
    )
    return text.startswith(STARTS) or APPROVE in labels or bool(in_other_words)


def refusal(plan_root: Path, tool_input: dict[str, Any]) -> tuple[str | None, str]:
    """Return why the prompt is refused and the id of its request.

    The reason is ``""`` when the prompt asks for an approval in the one way that counts, and
    ``None`` when it does not offer an approval at all.
    """
    questions = [q for q in tool_input.get("questions") or [] if isinstance(q, dict)]
    answers = tool_input.get("answers") or {}
    if not any(offers_approval(q) for q in questions) and not any(
        plain(key).startswith(STARTS) for key in answers
    ):
        return None, ""
    tool = desk(plan_root)
    first = questions[0] if questions else {}
    asked = plain(first.get("question"))
    request = tool.Request.matching(plan_root, asked) if tool is not None else None
    labels = [option.get("label") for option in first.get("options") or []]
    exact = request is not None and APPROVE in labels and not first.get("multiSelect")
    if exact and len(questions) == 1 and len(labels) > 1 and not answers:
        return "", request.id
    return (
        "The answer to this question would not be recorded as an approval. The question that "
        f"counts is the one that {ASK} prints for what waits now. Ask it word for word, as "
        f"the only question of the prompt, with the option `{APPROVE}` and one other option, "
        "one choice, and no answer filled in. A question about something else passes when it "
        "does not speak of approving or accepting a plan, a task, a row or a registration."
    ), ""


def check_question(root: Path, event: dict[str, Any]) -> None:
    """Refuse an unclear question about an approval, and remember the prompt of a clear one."""
    plan_root = checkout(root, event)
    tool_input = event.get("tool_input") or {}
    reason, request = refusal(plan_root, tool_input)
    if reason is None:
        return
    if not reason:
        asked = {
            "prompt": event.get("tool_use_id"),
            "checkout": str(plan_root),
            "question": plain(tool_input["questions"][0].get("question")),
            "request": request,
        }
        (root / MARKER).parent.mkdir(parents=True, exist_ok=True)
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


def approve(plan_root: Path, asked: dict[str, Any]) -> str:
    """Record the approval that the user gave, and return what the agent is told."""
    tool = desk(plan_root)
    request = tool.Request.matching(plan_root, str(asked.get("question"))) if tool else None
    if request is None or request.id != asked.get("request"):
        return (
            "The approval was not recorded, because what waits for the user changed while the "
            f"question was open. The user has to see it again: {ASK} prints the new question."
        )
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        entry = tool.record(plan_root, request.chosen)
    if entry is None:
        return f"The approval was not recorded. {said.getvalue().strip()}"
    return (
        f"The user approved {len(request.chosen)} item(s), and this hook recorded the approval "
        f"as {entry.by} in docs/plan/approvals.jsonl. Commit that file with the files that it "
        "covers."
    )


def record(root: Path, event: dict[str, Any]) -> None:
    """Record the approval when the user chose it, and tell the agent what was recorded."""
    response = event.get("tool_response")
    answers = response.get("answers") if isinstance(response, dict) else None
    if not isinstance(response, dict) or not isinstance(answers, dict):
        return
    asked = read_json(root / MARKER)
    chosen = {plain(text): answer for text, answer in answers.items()}
    if not asked or chosen.get(str(asked.get("question"))) != APPROVE:
        return
    (root / MARKER).unlink(missing_ok=True)
    if not asked.get("prompt") or asked["prompt"] != event.get("tool_use_id"):
        told = "The approval was not recorded, because the answer is not to the last prompt."
    elif has_condition(response):
        told = (
            "The approval was not recorded, because the answer came with a note, or the prompt "
            "closed before the user sent it. The user decides again once that is settled."
        )
    else:
        told = approve(Path(str(asked.get("checkout") or root)), asked)
    context("PostToolUse", told)


def main() -> None:
    try:
        event = read_event()
    except BadEvent:
        return  # nothing is recorded here, so nothing is approved
    root = project_dir(event)
    if event.get("hook_event_name") == "PreToolUse":
        check_question(root, event)
    elif event.get("hook_event_name") == "PostToolUse":
        record(root, event)


if __name__ == "__main__":
    main()
