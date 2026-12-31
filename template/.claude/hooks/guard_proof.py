#!/usr/bin/env python3
"""PreToolUse: let only the agent that reviewed or recomputed file that it did.

A review and the second computation of a reported number are the proof that somebody other
than the author looked at the work (``docs/rules/working-method.md`` 4.4). The proof is a
receipt in ``docs/reviews/receipts.jsonl`` (``tools/proof.py``). Claude Code states in the
input of this hook which agent makes a tool call, as ``agent_type`` and ``agent_id``. The
guard uses that for three things:

- It admits ``tools/review.py file`` only from the agent ``independent-reviewer``, and
  ``tools/recompute.py file`` only from the agent ``result-verifier``. For an admitted call it
  leaves the filing note that the command needs, with the id of the agent. A call from any
  other agent, or from the session itself, is denied, and without the note the command
  refuses under every other spelling.
- It denies the start of one of the two agents with another prompt than the one sentence
  that ``tools/review.py prompt`` or ``tools/recompute.py prompt`` prints, so the author of
  the work cannot tell the agent what to find.
- It denies a write to the receipts or to the filing note, and an edit that changes the part
  of a review record that the reviewer filed.

This guard fails closed, as ``guard_frozen.py`` does. A shell program that no guard
recognises can still write the receipts; ``tools/review.py check`` shows every new line at
each commit and in CI.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from _common import (
    OWN_PROJECT,
    READ_ONLY_GIT,
    BadEvent,
    emit,
    holding_checkout,
    project_dir,
    read_event,
    shell_may_write,
)
from _shell import Part, ShellError, parts

sys.path.insert(0, str(OWN_PROJECT / "tools"))

TOOLS = {"review": "review.py", "result": "recompute.py"}
STARTERS = ("Agent", "Task")
GIT_ALLOWED = READ_ONLY_GIT | {"add", "commit"}
FILED = "review-"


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


def filing_kind(words: list[str]) -> str:
    """Return the kind of receipt that one simple command files, or ``""``."""
    for at, word in enumerate(words):
        for kind, tool in TOOLS.items():
            if word.rsplit("/", 1)[-1] == tool and "file" in words[at + 1 :]:
                return kind
    return ""


def filed_content(kind: str, part: Part) -> str | None:
    """Return the content that the command files, as the command itself will read it."""
    import proof

    if kind == "review":
        return part.bodies[0] if len(part.bodies) == 1 else None
    after = part.words[part.words.index("file") + 1 :]
    rows = [word for word in after[:1] if word.isdigit()]
    values = [after[at + 1] for at, word in enumerate(after[:-1]) if word == "--value"]
    return proof.result_content(int(rows[0]), values) if rows and values else None


def shell_reason(event: dict[str, Any], command: str, start: Path) -> str | None:
    """Return why a shell command is denied, or ``None``. An admitted filing leaves its note."""
    import proof

    try:
        found = parts(command)
    except ShellError:
        named = any(tool in command for tool in TOOLS.values()) and "file" in command
        return "This command cannot be read, so its filing is not admitted." if named else None
    here = start
    for part in found:
        kind = filing_kind(part.words)
        if kind:
            role = proof.ROLES[kind]
            if event.get("agent_type") != role:
                return (
                    f"`{TOOLS[kind]} file` files the work of the agent `{role}`, and only that "
                    "agent's own call counts. The author of the work does not file it: start "
                    f"the agent with the prompt that `python3 tools/{TOOLS[kind]} prompt` "
                    "prints, and it files by itself."
                )
            content = filed_content(kind, part)
            if content is None:
                return (
                    f"`{TOOLS[kind]} file` is admitted only in the form that the brief "
                    "prints: one command, with the findings in one quoted here-document, or "
                    "with the row and each `--value`."
                )
            root = holding_checkout(project_dir(event), here / "x")
            proof.Filing(root).admit(kind, str(event.get("agent_id") or ""), role, content)
            return None
        if part.words[:1] == ["cd"] and len(part.words) > 1:
            to = here / Path(part.words[-1]).expanduser()
            here = to if to.is_dir() else here
    for path in (proof.RECEIPTS, proof.NOTE):
        if shell_may_write(command, path, GIT_ALLOWED):
            return (
                f"This command may write {path}, which holds the proof that a second agent "
                "looked at the work. Only `tools/review.py file` and `tools/recompute.py file` "
                "write it, as the call of that agent."
            )
    return None


def start_reason(tool_input: dict[str, Any]) -> str | None:
    """Return why the start of a reviewer or a verifier is denied, or ``None``."""
    import proof
    import recompute
    import review

    role = tool_input.get("subagent_type")
    if role not in proof.ROLES.values():
        return None
    prompt = tool_input.get("prompt")
    module = review if role == proof.ROLES["review"] else recompute
    problem = module.prompt_problem(prompt if isinstance(prompt, str) else "")
    if not problem:
        return None
    return (
        f"The agent `{role}` is started with the prompt that `python3 tools/"
        f"{TOOLS['review' if module is review else 'result']} prompt` prints, and with no other "
        f"word: {problem}. The agent reads its brief from the files of the project, so the "
        "author of the work cannot tell it what to find (working-method.md 4.4)."
    )


def file_reason(event: dict[str, Any], tool_input: dict[str, Any], root: Path) -> str | None:
    """Return why a file tool call is denied, or ``None``."""
    import proof
    from guard_step_record import text_after

    raw = tool_input.get("file_path", tool_input.get("notebook_path"))
    if not isinstance(raw, str) or not raw:
        block("guard_proof received a file tool call with no path, so it blocks.")
    target = Path(raw)
    if not target.is_absolute():
        target = Path(event.get("cwd") or root) / target
    root = holding_checkout(root, target)
    try:
        rel = target.resolve().relative_to(root)
    except ValueError:
        return None  # outside the project
    if rel in (proof.RECEIPTS, proof.NOTE):
        return f"{rel} holds the proof that a second agent looked at the work. No agent edits it."
    if rel.parent != proof.RECEIPTS.parent or not rel.name.startswith(FILED):
        return None
    after = text_after(event.get("tool_name"), tool_input, target)
    before = target.read_text(errors="replace") if target.is_file() else None
    if before is None:
        return (
            f"{rel}: `tools/review.py file` writes a record of this name, as the reviewer's call."
        )
    if after is not None and proof.reviewer_part(after) != proof.reviewer_part(before):
        return (
            f"{rel}: the text above `{proof.ANSWERS}` is what the reviewer filed, and it is not "
            "edited. Answer each finding below that heading."
        )
    return None


def main() -> None:
    try:
        event = read_event()
    except BadEvent as exc:
        block(f"guard_proof could not read its input, so it blocks: {exc}")
    root = project_dir(event)
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        block("guard_proof received no tool_input, so it blocks.")
    if not (OWN_PROJECT / "tools" / "proof.py").is_file():
        return  # a project without the tool has no receipts to keep

    name = event.get("tool_name")
    if name == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str):
            block("guard_proof received a Bash call with no command text, so it blocks.")
        reason = shell_reason(event, command, Path(event.get("cwd") or root))
    elif name in STARTERS:
        reason = start_reason(tool_input)
    else:
        reason = file_reason(event, tool_input, root)
    if reason:
        deny(reason)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # a crash must block, never allow
        print(f"guard_proof failed, so it blocks: {exc!r}", file=sys.stderr)
        raise SystemExit(2) from exc
