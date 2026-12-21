#!/usr/bin/env python3
"""SessionStart: state where the project stands. Non-blocking.

Reports how many of the project's hooks the session's settings wire, the end goal, unpinned
frozen values, the step records, uncommitted source, the review records, and the most recent
attempts that did not work, so that a session starts from what earlier sessions learned.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import (
    BadEvent,
    CodeFolders,
    changed_under,
    context,
    feedback_text,
    hook_wiring,
    phase,
    placeholders_in,
    project_dir,
    read_event,
    step_records,
    task_queue_summary,
)

MAX = 9000
HANDOFF = "docs/plan/handoff.md"
MEMORY_FILES = (
    HANDOFF,
    "CLAUDE.md",
    "docs/plan/README.md",
    "docs/plan/exploration.md",
    "docs/plan/adoption.md",
    "docs/plan/PLAN.md",
    "docs/plan/steps",
    "docs/plan/queue.md",
    "memory/PROJECT.md",
    "memory/attempts.jsonl",
    "memory/feedback.jsonl",
    "memory/runs.jsonl",
)


def main() -> None:
    try:
        event = read_event()
    except BadEvent:
        event = {}
    root = project_dir(event)
    code = CodeFolders(root)
    lines: list[str] = []
    session = Path(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or ".").resolve()
    wiring = hook_wiring(root, session)
    if wiring:
        lines.append(wiring)
    opened = event.get("cwd")
    if isinstance(opened, str) and Path(opened).resolve() in root.parents:
        lines.append(
            f"The session was opened outside of the project {root}. Every path and command below "
            f'is in the project, so start each command with `cd "{root}" &&`. Its instructions '
            "were not loaded: read its CLAUDE.md before you work in it, and the sections of "
            "docs/rules/ that the work needs. "
            "Other files of the folder around it are the user's and stay out of the project."
        )

    claude_md = root / "CLAUDE.md"
    if claude_md.exists():
        text = claude_md.read_text(errors="replace")
        if "## The end goal" in text:
            after = text.split("## The end goal", 1)[1].split("\n## ", 1)[0]
            quoted = [ln.lstrip("> ").strip() for ln in after.splitlines() if ln.startswith(">")]
            goal = " ".join(" ".join(quoted).split())[:400]
            if goal:
                lines.append(f"End goal of this project: {goal}")

    name, missing = phase(root)
    sessions = {
        "setup": "This is a setup session. /onboard records the machine, the scheduler and "
        "the resources that the user allows.",
        "planning": "This is a planning session. /plan-project writes docs/plan/PLAN.md, "
        f"and the user approves it. Edits in {code.label()} are denied until then.",
        "implementation": "This is an implementation session. /work takes the next open "
        "step of docs/plan/PLAN.md.",
    }
    lines.append(
        f"Phase: {name}. {sessions[name]}"
        + (f" Still open: {'; '.join(missing)}." if missing else "")
    )
    if (root / HANDOFF).is_file():
        lines.append(
            f"{HANDOFF} exists: an earlier session stopped before its phase ended, and the "
            "handoff states where. It is read before anything else (memory-and-data.md 6.10)."
        )

    todos: list[str] = []
    frozen = root / "docs" / "plan" / "frozen"
    if frozen.is_dir():
        for f in sorted(frozen.rglob("*.y*ml")):
            n = placeholders_in(f.read_text(errors="replace"))
            if n:
                todos.append(f"{f.relative_to(root)} ({n})")
    if todos:
        lines.append(
            "Frozen values that are still TODO: " + ", ".join(todos) + ". load_frozen() "
            "refuses to run while any remain. The maintainer supplies these values."
        )

    records = step_records(root)
    if records is not None and name == "implementation":
        found = records.all()
        summary = f"Step records in docs/plan/steps/: {len(found)}."
        for record in found:
            if record.state != "closed":
                summary += f"\n- {record.name} is {record.state}."
        if not records.in_work():
            summary += (
                f"\nNo record is approved and open, so edits in {code.label()} are denied. "
                "/register-step writes the record of the next step, and the user approves it."
            )
        lines.append(summary)

    changed = changed_under(root, code.folders)
    if not code.declared:
        lines.append(
            "No code folders are declared under [tool.research-agent] in pyproject.toml, so "
            "the gates watch src/ only. Code in another folder is not reviewed or gated."
        )
    if code.problem():
        lines.append(str(code.problem()))
    if changed is None:
        lines.append(
            f"git could not report the state of {code.label()} (no repository, or git "
            "failed). Whether they hold unreviewed changes is not-verified."
        )
    elif changed:
        lines.append(
            f"{len(changed)} uncommitted or untracked files in {code.label()}: "
            + ", ".join(changed[:10])
            + ". The Stop hook requires a review record for this state."
        )

    log = root / "memory" / "attempts.jsonl"
    if log.is_file():
        entries = []
        for raw in log.read_text(errors="replace").splitlines():
            try:
                entries.append(json.loads(raw))
            except json.JSONDecodeError:
                continue
        superseded = {e.get("supersedes") for e in entries}
        not_worked = [
            e for e in entries if e.get("outcome") != "worked" and e.get("id") not in superseded
        ]
        summary = f"memory/attempts.jsonl holds {len(entries)} recorded attempts"
        if not_worked:
            summary += f"; {len(not_worked)} did not work. The most recent of those:"
            for e in not_worked[-5:]:
                summary += (
                    f"\n- {e.get('id')} [{e.get('outcome')}] {str(e.get('goal'))[:120]} "
                    f"Lesson: {str(e.get('lesson'))[:160]}"
                )
        summary += "\n`python3 tools/memory.py search <terms>` lists prior attempts on a topic."
        lines.append(summary)

    summary_file = root / "memory" / "PROJECT.md"
    if summary_file.is_file():
        notes = root / ".local" / "notes.md"
        lines.append(
            "memory/PROJECT.md holds what the project has established, and it is true on "
            "every machine. "
            + (
                ".local/notes.md holds what was learned about this machine."
                if notes.is_file()
                else ".local/notes.md, for what is learned about this machine, does not exist yet."
            )
        )

    feedback_line = feedback_text(root)
    if feedback_line:
        lines.append(
            feedback_line + "\nThe permanent preferences are read before every question to "
            "the user, and a short-term note is searched with `python3 tools/feedback.py "
            "search <terms>` (memory-and-data.md 6.9)."
        )

    queue_line = task_queue_summary(root)
    if queue_line:
        lines.append(
            queue_line + " Work that the current step does not need goes there "
            "(change-scope.md 3.7); raise only an item that blocks."
        )

    present = [path for path in MEMORY_FILES if (root / path).exists()]
    lines.append(
        "The project's memory is in these files of the repository: "
        + ", ".join(present or ["none yet"])
        + ". Notes from outside the repository are used only when they name it and agree "
        "with its files (memory-and-data.md 6.10)."
    )

    reviews = root / ".claude" / "reviews"
    n_rev = len(list(reviews.glob("*.md"))) if reviews.is_dir() else 0
    lines.append(f"Review records so far: {n_rev}.")

    context("SessionStart", "\n\n".join(lines)[:MAX])


if __name__ == "__main__":
    main()
