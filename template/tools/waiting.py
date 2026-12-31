#!/usr/bin/env python3
"""Everything that waits on the user, in one list, oldest first.

Work stops in five different places, and each of them is held in a different file: a record
that awaits acceptance, a decision with no answer, a queue item that was raised, marginal
work whose breakdown nobody approved, and a row that the approval of the plan no longer
covers. A person who is away for a week comes back to no single page that says what is
waiting, so an item can sit for weeks while the rows behind it stand still.

This tool reads those files, prints one line for each item with its age, and runs nothing
else. The age is the date of the commit that wrote the line, read with ``git blame``; an
item that is not committed yet has no age and says so.

Standard library only, because the SessionStart hook imports this module before any venv
exists.

Usage
-----
``python3 tools/waiting.py``
    Print every item that waits on the user, oldest first.
``python3 tools/waiting.py --summary``
    Print the one line that the SessionStart hook shows.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import step_record

PLAN_FILE = Path("docs") / "plan" / "PLAN.md"
QUEUE_FILE = Path("docs") / "plan" / "queue.md"
DECISIONS = "Open decisions"
# A cell of the Answer column that states no answer. The table is the user's, so a cell that
# holds anything else is read as answered, whatever it says.
NO_ANSWER = re.compile(r"^(?:[`*\s]*(?:not-verified|none|open|tbd|todo|—|-)?[`*\s]*)$", re.I)
DEFAULT_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Item:
    """One thing that waits for the user to read, decide or run."""

    kind: str
    what: str
    blocks: str = ""
    command: str = ""
    days: int | None = None

    @property
    def age(self) -> str:
        """Return the age in words, for a reader."""
        if self.days is None:
            return "not committed yet"
        return "today" if self.days == 0 else f"{self.days} day{'s' if self.days > 1 else ''}"

    def line(self) -> str:
        """Return the item as one line of the list."""
        parts = [f"[{self.age}] {self.kind}: {self.what}"]
        if self.blocks:
            parts.append(f"  Blocks: {self.blocks}")
        if self.command:
            parts.append(f"  {self.command}")
        return "\n".join(parts)


# How the user approves: the agent asks with the question that the tool prints.
APPROVE = "python3 tools/approve.py lists it; approve in the question prompt"


class Ages:
    """The date on which each line of a file was last written, read once per file."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._known: dict[Path, dict[str, date]] = {}

    def of(self, path: Path, text: str) -> int | None:
        """Return how many days ago the line *text* of *path* was written, or ``None``."""
        if path not in self._known:
            self._known[path] = self._blame(path)
        written = self._known[path].get(" ".join(text.split()))
        return (date.today() - written).days if written else None

    def _blame(self, path: Path) -> dict[str, date]:
        """Return the date of each line of *path*, by the text of the line."""
        done = subprocess.run(
            ["git", "blame", "--line-porcelain", "--", str(path)],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode != 0:
            return {}
        found: dict[str, date] = {}
        when: date | None = None
        for line in done.stdout.split("\n"):
            if line.startswith("author-time "):
                when = datetime.fromtimestamp(int(line.split()[1])).date()
            elif line.startswith("\t") and when is not None:
                found.setdefault(" ".join(line[1:].split()), when)
        return found


@dataclass
class Waiting:
    """Everything of one repository that waits on the user."""

    root: Path
    items: list[Item] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.ages = Ages(self.root)
        self.plan_text = self._read(PLAN_FILE)
        self.plan_lines = self.plan_text.split("\n")
        self.table = self._table()
        self.items = self._gather()

    def _read(self, path: Path) -> str:
        whole = self.root / path
        return whole.read_text(encoding="utf-8", errors="replace") if whole.is_file() else ""

    def _table(self) -> object | None:
        try:
            import plan_steps

            return plan_steps.StepsTable.load(self.root, required=False)
        except (ImportError, OSError):
            return None

    def _gather(self) -> list[Item]:
        """Return every item, oldest first; an item with no age comes last."""
        found = [
            *self._records(),
            *self._decisions(),
            *self._queue(),
            *self._breakdowns(),
            *self._rows(),
            *self._tasks(),
            *self._unsigned(),
        ]
        return sorted(found, key=lambda item: (item.days is None, -(item.days or 0)))

    def _records(self) -> list[Item]:
        """Return the step records that await the user's acceptance.

        A record inside a task does not: the user accepts the task at its endpoint.
        """
        records = step_record.StepRecords(self.root)
        found = []
        for record in records.all():
            if record.state != "awaiting acceptance" or record.task:
                continue
            held = self._waiting_rows(record.number)
            found.append(
                Item(
                    kind="A record to accept",
                    what=f"{record.name} is {record.verdict or 'without a verdict'}",
                    blocks=held,
                    command=APPROVE,
                    days=self._record_age(record.name),
                )
            )
        return found

    def _waiting_rows(self, number: int) -> str:
        """Return the rows that wait for row *number*, in words."""
        if self.table is None:
            return ""
        waiting = self.table.waiting_on(number)  # type: ignore[attr-defined]
        return ", ".join(f"row {n}" for n in waiting) if waiting else "no row waits for it"

    def _record_age(self, name: str) -> int | None:
        """Return the age of the newest line of a record, which is its analysis."""
        path = Path(step_record.FOLDER) / name
        done = subprocess.run(
            ["git", "log", "-1", "--format=%at", "--", str(path)],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
        )
        stamp = done.stdout.strip()
        if done.returncode != 0 or not stamp.isdigit():
            return None
        return (date.today() - datetime.fromtimestamp(int(stamp)).date()).days

    def _decisions(self) -> list[Item]:
        """Return the decisions of the plan whose Answer cell states no answer."""
        try:
            import plan_steps
        except ImportError:
            return []
        part = plan_steps.section(self.plan_text, DECISIONS)
        if part is None:
            return []
        found = []
        for line in part[0].split("\n"):
            cells = plan_steps.cells(line)
            if len(cells) < 4 or not cells[0] or set(cells[0]) <= set("- "):
                continue
            if cells[0].lower().startswith("decision") or not NO_ANSWER.match(cells[3]):
                continue
            found.append(
                Item(
                    kind="A decision to take",
                    what=cells[0],
                    blocks=self._blocked(cells[1]),
                    command="Write the answer in the Answer cell of the row.",
                    days=self.ages.of(PLAN_FILE, line),
                )
            )
        return found

    def _blocked(self, cell: str) -> str:
        """Return what a Blocks cell names, and whether any of those rows is still open."""
        try:
            import plan_steps
        except ImportError:
            return cell
        numbers = plan_steps.row_numbers(cell) or []
        if self.table is None or not numbers:
            return cell.strip() or "nothing stated"
        rows = self.table.rows  # type: ignore[attr-defined]
        open_rows = [n for n in numbers if n in rows and not rows[n].settled]
        where = ", ".join(f"row {n}" for n in numbers)
        if not open_rows:
            return f"{where}, none of which is open"
        if len(open_rows) == len(numbers):
            return f"{where}, still open"
        return f"{where}; {', '.join(f'row {n}' for n in open_rows)} still open"

    def _queue(self) -> list[Item]:
        """Return the queue items that an agent raised, which block current work."""
        try:
            import task_queue
        except ImportError:
            return []
        try:
            queue = task_queue.TaskQueue(self.root)
        except (task_queue.QueueError, OSError):
            return []
        return [
            Item(
                kind="A raised queue item",
                what=f"{item.id}. {item.task}",
                blocks=item.blocks,
                command="Promote it to a plan row, or drop it, in a planning session.",
                days=self.ages.of(QUEUE_FILE, item.row()),
            )
            for item in queue.items
            if item.status == "raised"
        ]

    def _breakdowns(self) -> list[Item]:
        """Return the rows whose marginal work the user has not approved (change-scope.md 3.2)."""
        if self.table is None or not step_record.plan_approved(self.root):
            return []
        approved = step_record.approved_breakdowns(self.root)
        found = []
        for number in sorted(self.table.rows):  # type: ignore[attr-defined]
            row = self.table.rows[number]  # type: ignore[attr-defined]
            marked = self.table.marked_marginal(number)  # type: ignore[attr-defined]
            held = approved.get(number)
            fits = held == self.table.breakdown_hash(number)  # type: ignore[attr-defined]
            if row.status == "dropped" or row.settled or not marked or fits:
                continue
            found.append(
                Item(
                    kind="Marginal work to approve",
                    what=f"{', '.join(marked)} counts as important until it is approved",
                    blocks="nothing; the work gets a review meanwhile",
                    command=APPROVE,
                    days=self.ages.of(PLAN_FILE, self._line(row.line)),
                )
            )
        return found

    def _tasks(self) -> list[Item]:
        """Return the tasks that wait for the user: to approve, to decide on, or to accept."""
        import tasks

        held = tasks.of(self.root)
        if not step_record.plan_approved(self.root):
            return []
        kinds = {
            "not approved": ("A task to approve", "its rows; none of them starts"),
            "stopped": ("A stopped task", "its rows; none of them starts"),
            "at its endpoint": ("A task to accept", "nothing; the other tasks go on"),
        }
        found = []
        for number, task in sorted(held.table.items()):
            state = held.state(number)
            if state in kinds:
                kind, blocks = kinds[state]
                stop = held.stopped(number) or {}
                why = f", because {stop.get('reason')}" if state == "stopped" else ""
                found.append(
                    Item(
                        kind=kind,
                        what=f"task {number} ({task.name}) is {state}{why}",
                        blocks=blocks,
                        command=APPROVE,
                        days=None,
                    )
                )
        return found

    def _unsigned(self) -> list[Item]:
        """Return what the files state in the user's name without an entry of the user."""
        found = []
        for record in step_record.StepRecords(self.root).all():
            for lack in sorted(record.lacks):
                found.append(
                    Item(
                        kind="A line that no approval backs",
                        what=f"{record.name} states an {lack} that the approvals file lacks",
                        blocks=f"row {record.number}, whose record counts without that line",
                        command=APPROVE,
                        days=None,
                    )
                )
        if step_record.plan_states_approval(self.root) and not step_record.plan_approved(self.root):
            found.append(
                Item(
                    kind="A line that no approval backs",
                    what=f"{PLAN_FILE} states an approval that the approvals file lacks",
                    blocks="every row; the plan counts as not approved",
                    command=APPROVE,
                    days=None,
                )
            )
        for item in step_record.unconfirmed_answers(self.root):
            found.append(
                Item(
                    kind="An answer to confirm",
                    what=f'"{item["decision"]}" was answered in your name: "{item["answer"]}"',
                    blocks="the acceptance of the rows that it names; the work goes on",
                    command=APPROVE,
                    days=None,
                )
            )
        for item in step_record.unapproved_settings(self.root):
            found.append(
                Item(
                    kind="A setting to approve",
                    what=f"docs/plan/README.md states {item['name']}: {item['value']}",
                    blocks="nothing; the value that you last approved counts meanwhile",
                    command=APPROVE,
                    days=None,
                )
            )
        return found

    def _rows(self) -> list[Item]:
        """Return the rows that the approval of the plan no longer covers (sequencing.md 5.8)."""
        if self.table is None or not step_record.plan_approved(self.root):
            return []
        started = {record.number for record in step_record.StepRecords(self.root).all()}
        found = []
        for number in sorted(self.table.rows):  # type: ignore[attr-defined]
            row = self.table.rows[number]  # type: ignore[attr-defined]
            text = step_record.row_lock_text(self.root, number)
            if number in started or row.status == "dropped" or text is None:
                continue
            if not step_record.row_approval_problem(self.root, number, text):
                continue
            found.append(
                Item(
                    kind="A row to approve",
                    what=f"row {number} reads otherwise than the plan the user approved",
                    blocks=f"row {number}, which cannot lock its record",
                    command=APPROVE,
                    days=self.ages.of(PLAN_FILE, self._line(row.line)),
                )
            )
        return found

    def _line(self, number: int) -> str:
        """Return line *number* of the plan, counted from one."""
        return self.plan_lines[number - 1] if 0 < number <= len(self.plan_lines) else ""

    def summary(self) -> str:
        """Return one line with the count and the oldest item."""
        if not self.items:
            return "Nothing waits on the user."
        oldest = self.items[0]
        held = f", the oldest for {oldest.age}" if oldest.days else ""
        return (
            f"{len(self.items)} item(s) wait on the user{held}. "
            "`python3 tools/waiting.py` lists them."
        )

    def report(self) -> str:
        """Return the whole list, oldest first."""
        if not self.items:
            return "Nothing waits on the user."
        lines = [f"{len(self.items)} item(s) wait on the user, oldest first.", ""]
        lines += [item.line() for item in self.items]
        return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="repository root")
    parser.add_argument("--summary", action="store_true", help="print one line, for a hook")
    args = parser.parse_args()
    waiting = Waiting(args.root.resolve())
    print(waiting.summary() if args.summary else waiting.report())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
