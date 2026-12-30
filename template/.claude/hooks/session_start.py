#!/usr/bin/env python3
"""SessionStart: state where the project stands. Non-blocking.

Reports how many of the project's hooks the session's settings wire, the end goal, unpinned
frozen values, the step records, uncommitted source, the review records, and the most recent
attempts that did not work, so that a session starts from what earlier sessions learned.

Claude Code also runs this hook with the source ``compact`` after it compacts a
conversation. While a step record is in work, the hook then adds the record's registration,
the recent attempts that did not work and the open decisions of the plan, because the
summary of a compacted conversation can lose them. At the second compaction of one session in
the same record, it states that the session ends with a handoff (memory-and-data.md 6.10).
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from _common import (
    BadEvent,
    CodeFolders,
    changed_under,
    context,
    feedback_text,
    hook_wiring,
    note_start,
    phase,
    placeholders_in,
    project_dir,
    read_event,
    run_summary,
    step_records,
    task_queue_summary,
    waiting_summary,
)

# Claude Code keeps at most 10,000 characters of the context that a hook adds.
LIMIT = 9500
HANDOFF_AT = 2
COUNTS = ".local/compactions.json"
PLAN = "docs/plan/PLAN.md"
ATTEMPTS = "memory/attempts.jsonl"
NO_ANSWER = ("", "—", "-", "todo", "open")
HANDOFF = "docs/plan/handoff.md"
MEMORY_FILES = (
    HANDOFF,
    "CLAUDE.md",
    "docs/plan/README.md",
    "docs/plan/handoffs",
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


def clip(text: str, limit: int, where: str) -> str:
    """Return *text* cut to *limit* characters, with a line that says how much was cut and where
    the whole text is. A text that fits is returned unchanged."""
    if len(text) <= limit:
        return text
    keep = max(limit - 160, 0)
    cut = len(text) - keep
    return f"{text[:keep].rstrip()}\n[{cut} more characters are not shown here; see {where}.]"


def failed_attempts(root: Path) -> tuple[int, int, list[dict[str, Any]]]:
    """Return how many attempts are recorded, how many lines cannot be read, and the attempts
    that did not work and were not corrected by a later entry, oldest first."""
    log = root / ATTEMPTS
    entries = []
    unreadable = 0
    for raw in log.read_text(errors="replace").splitlines() if log.is_file() else []:
        try:
            entry = json.loads(raw)
        except json.JSONDecodeError:
            unreadable += 1
            continue
        if isinstance(entry, dict):
            entries.append(entry)
    superseded = {e.get("supersedes") for e in entries}
    failed = [e for e in entries if e.get("outcome") != "worked" and e.get("id") not in superseded]
    return len(entries), unreadable, failed


def attempt_line(entry: dict[str, Any]) -> str:
    """Return one attempt as a short list item."""
    return (
        f"- {entry.get('id')} [{entry.get('outcome')}] {str(entry.get('goal'))[:120]} "
        f"Lesson: {str(entry.get('lesson'))[:160]}"
    )


def open_decisions(root: Path) -> list[str]:
    """Return the rows under **Open decisions** in the plan that hold no answer yet."""
    plan = root / PLAN
    text = plan.read_text(errors="replace") if plan.is_file() else ""
    found = re.search(r"^## Open decisions[ \t]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    body = re.sub(r"<!--.*?-->", "", found.group(1), flags=re.S) if found else ""
    rows = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("|")]
    decisions = []
    for line in rows[2:]:  # the header and the separator come first
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip("|"))]
        cells += [""] * (4 - len(cells))
        if cells[0] and cells[3].lower() in NO_ANSWER:
            decisions.append(
                f"- {cells[0]} (blocks step {cells[1] or '—'}; needed by {cells[2] or '—'})"
            )
    return decisions


class Compactions:
    """Counts the compactions of each session in each step record.

    The count lives in an untracked file under ``.local/``, keyed by the session and the
    record, so that a fresh session that continues a step starts again from one.
    """

    KEEP = 50

    def __init__(self, root: Path) -> None:
        self.path = root / COUNTS
        self.saved = True

    def _read(self) -> dict[str, int]:
        try:
            loaded = json.loads(self.path.read_text())
        except (OSError, ValueError):
            return {}
        if not isinstance(loaded, dict):
            return {}
        return {str(k): v for k, v in loaded.items() if isinstance(v, int)}

    def add(self, session: str, records: list[str]) -> int:
        """Count one compaction in each of *records* and return the highest count."""
        counts = self._read()
        for name in records:
            key = f"{session} {name}"
            counts[key] = counts.pop(key, 0) + 1  # moved to the end, so the newest are kept
        kept = dict(list(counts.items())[-self.KEEP :])
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(kept, indent=1) + "\n")
        except OSError:
            self.saved = False
        return max(kept.get(f"{session} {name}", 1) for name in records)


class Reanchor:
    """What the hook adds after a compaction while one or more step records are in work."""

    REGISTRATION = 4500
    ATTEMPTS = 1500
    DECISIONS = 1200

    def __init__(self, root: Path, records: list[Any], session: str) -> None:
        self.root = root
        self.records = records
        self.count = Compactions(root)
        self.n = self.count.add(session, [r.name for r in records])

    def registration(self, record: Any, limit: int) -> str:
        """Return the registration of *record*, or its title and done-condition without one."""
        import step_record

        title = record.text.split("\n", 1)[0].lstrip("# ").strip()
        where = f"docs/plan/steps/{record.name}"
        parts = [(p, record.part(p)) for p in step_record.PARTS]
        if any(text for _, text in parts):
            body = "\n\n".join(f"### {p}\n\n{text or '(empty)'}" for p, text in parts)
            return clip(f"Registration of {where} ({title}):\n\n{body}", limit, where)
        return clip(
            f"{where} ({title}) has no registration. Done when: {self.done_when(record.number)}",
            limit,
            where,
        )

    def done_when(self, number: int) -> str:
        """Return the done-condition of plan row *number*, or why it cannot be read."""
        try:
            import plan_steps

            row = plan_steps.StepsTable.load(self.root).counted.get(number)
        except Exception as exc:  # the plan may be in any state; this hook never fails
            return f"not-verified, because {PLAN} could not be read ({exc})."
        return row.done_when if row else f"not-verified, because {PLAN} has no row {number}."

    def attempts(self) -> str:
        """Return the five most recent attempts that did not work."""
        _total, _unreadable, failed = failed_attempts(self.root)
        if not failed:
            return f"{ATTEMPTS} holds no attempt that did not work."
        lines = "\n".join(attempt_line(e) for e in failed[-5:])
        text = f"The most recent attempts that did not work, from {ATTEMPTS}:\n{lines}"
        return clip(text, self.ATTEMPTS, ATTEMPTS)

    def decisions(self) -> str:
        """Return the open decisions of the plan."""
        found = open_decisions(self.root)
        if not found:
            return f"{PLAN} lists no open decision without an answer."
        text = f"Open decisions under **Open decisions** in {PLAN}:\n" + "\n".join(found)
        return clip(text, self.DECISIONS, PLAN)

    def handoff(self) -> str | None:
        """Return the statement that the session ends with a handoff, from the second time on."""
        if self.n < HANDOFF_AT:
            return None
        steps = ", ".join(str(r.number) for r in self.records)
        return (
            f"This is compaction {self.n} of this session in the same step record. Under "
            "memory-and-data.md 6.10, a session that is compacted a second time in one step "
            f"finishes the edit in progress, writes {HANDOFF} as 6.10 describes, and ends the "
            'turn. Its last message tells the user in one line: "This session was compacted '
            f"{self.n} times in step {steps}, so a fresh session should continue the step from "
            f'{HANDOFF}."'
        )

    def text(self) -> tuple[str, str]:
        """Return the re-anchoring text and the handoff statement, which may be empty."""
        names = ", ".join(f"docs/plan/steps/{r.name}" for r in self.records)
        head = (
            f"The conversation was compacted (compaction {self.n} of this session while "
            f"{names} is in work). The registration, the recent attempts that did not work "
            "and the open decisions follow from the files, because a summary of the "
            "conversation can drop them. An approach that is rejected during the step is "
            "recorded with /record-attempt when it is rejected (memory-and-data.md 6.1)."
        )
        if not self.count.saved:
            head += f" The count could not be written to {COUNTS}, so it is not-verified."
        share = self.REGISTRATION // len(self.records)
        parts = [head, *(self.registration(r, share) for r in self.records)]
        parts += [self.attempts(), self.decisions()]
        return "\n\n".join(parts), self.handoff() or ""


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

    run_line = run_summary(root)
    if run_line:
        lines.append(run_line)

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

    if waits := waiting_summary(root):
        lines.append(waits)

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

    if (root / ATTEMPTS).is_file():
        total, unreadable, not_worked = failed_attempts(root)
        summary = f"{ATTEMPTS} holds {total} recorded attempts"
        if unreadable:
            summary += f" and {unreadable} lines that cannot be read"
        if not_worked:
            summary += f"; {len(not_worked)} did not work. The most recent of those:\n"
            summary += "\n".join(attempt_line(e) for e in not_worked[-5:])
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

    summary = "\n\n".join(lines)
    in_work = records.in_work() if records is not None else []
    if event.get("source") not in ("compact", "resume"):
        note_start(root)
    if event.get("source") != "compact" or not in_work:
        context("SessionStart", clip(summary, LIMIT, "the files that it names"))
        return
    anchor, handoff = Reanchor(root, in_work, str(event.get("session_id") or "")).text()
    room = LIMIT - len(anchor) - len(handoff) - 4
    pieces = [clip(summary, room, "the files that it names"), anchor, handoff]
    context("SessionStart", "\n\n".join(p for p in pieces if p))


if __name__ == "__main__":
    main()
