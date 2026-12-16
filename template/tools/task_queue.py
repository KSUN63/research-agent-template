#!/usr/bin/env python3
"""The task queue: work that was found or suggested and is not part of the current step.

An agent that thinks of more work than the current step needs writes it here instead of
doing it or proposing it in the conversation. The user sees an item only when it blocks the
current step or breaks something that worked before; every other item waits in
``docs/plan/queue.md`` until a planning session, where the user decides what to promote to a
plan row. This keeps each step as small as the plan says it is (``change-scope.md`` 3.7).

Standard library only, because the SessionStart hook imports this module before any venv
exists.

Usage
-----
``python3 tools/task_queue.py add "Cache the parsed inputs" --found-in "step 3 review"``
    Queue an item that blocks nothing.
``python3 tools/task_queue.py add "The parser drops row 1" --found-in "step 3" --blocks "step 3"``
    Queue an item that blocks current work. It is marked ``raised``, and the agent tells
    the user about it in the same turn.
``python3 tools/task_queue.py list [--open] [--blocking]``
    Print the items.
``python3 tools/task_queue.py summary``
    One line with the counts, for the end of a turn and for the SessionStart hook.
``python3 tools/task_queue.py check``
    Check the format. Used by pre-commit and by CI.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

QUEUE_PATH = Path("docs") / "plan" / "queue.md"
HEADER = "| Id | Task | Found in | Blocks | Status |"
DIVIDER = "| --- | --- | --- | --- | --- |"
NONE = "none"
OPEN_STATES = ("queued", "raised")
CLOSED_PREFIXES = ("promoted: ", "dropped: ")
ID_PATTERN = re.compile(r"^Q([1-9][0-9]*)$")


class QueueError(Exception):
    """The queue file is absent or cannot be parsed."""


@dataclass
class QueueItem:
    """One row of the queue table."""

    id: str
    task: str
    found_in: str
    blocks: str
    status: str

    @property
    def number(self) -> int:
        """The number of the id, so that ``Q12`` sorts after ``Q9``."""
        match = ID_PATTERN.match(self.id)
        return int(match.group(1)) if match else 0

    @property
    def is_open(self) -> bool:
        """True while nobody has promoted or dropped the item."""
        return self.status in OPEN_STATES

    @property
    def is_blocking(self) -> bool:
        """True when the item is open and names the work that it blocks."""
        return self.is_open and self.blocks.lower() != NONE

    def row(self) -> str:
        """Return the item as one Markdown table row."""
        cells = [self.id, self.task, self.found_in, self.blocks, self.status]
        return "| " + " | ".join(cell.replace("|", "/") for cell in cells) + " |"

    def problems(self) -> list[str]:
        """Return what is wrong with this item, as complete sentences."""
        found: list[str] = []
        if not ID_PATTERN.match(self.id):
            found.append(f"The id {self.id!r} is not of the form Q1, Q2, and so on.")
        for name, value in (("Task", self.task), ("Found in", self.found_in)):
            if not value.strip():
                found.append(f"{self.id}: the cell {name} is empty.")
        if not self.blocks.strip():
            found.append(f"{self.id}: the cell Blocks is empty; write 'none' or the blocked work.")
        if not (self.status in OPEN_STATES or self.status.startswith(CLOSED_PREFIXES)):
            found.append(
                f"{self.id}: the status {self.status!r} is not queued, raised, "
                "'promoted: <plan row>' or 'dropped: <reason>'."
            )
        if self.status == "queued" and self.blocks.lower() != NONE:
            found.append(
                f"{self.id} blocks {self.blocks!r} but is only queued. A blocking item is "
                "raised with the user in the turn that finds it."
            )
        if self.status == "raised" and self.blocks.lower() == NONE:
            found.append(f"{self.id} is raised but blocks nothing; it stays queued.")
        return found


class TaskQueue:
    """The table of ``docs/plan/queue.md``, read and written in place."""

    def __init__(self, root: Path) -> None:
        self.path = root / QUEUE_PATH
        if not self.path.is_file():
            raise QueueError(f"{QUEUE_PATH} does not exist.")
        self.lines = self.path.read_text().splitlines()
        try:
            self.start = self.lines.index(HEADER)
        except ValueError as exc:
            raise QueueError(f"{QUEUE_PATH} has no table with the header {HEADER!r}.") from exc
        if self.start + 1 >= len(self.lines) or self.lines[self.start + 1] != DIVIDER:
            raise QueueError(f"The table in {QUEUE_PATH} has no divider row under its header.")
        self.end = self.start + 2
        while self.end < len(self.lines) and self.lines[self.end].startswith("|"):
            self.end += 1
        self.items = [self._parse(line) for line in self.lines[self.start + 2 : self.end]]

    @staticmethod
    def _parse(line: str) -> QueueItem:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 5:
            raise QueueError(f"The row {line!r} has {len(cells)} cells instead of 5.")
        return QueueItem(*cells)

    def add(self, task: str, found_in: str, blocks: str) -> QueueItem:
        """Append an item with the next free id, and save the file."""
        if not task.strip() or not found_in.strip():
            raise QueueError("An item needs a task and the place where it was found.")
        blocks = blocks.strip() or NONE
        number = max((item.number for item in self.items), default=0) + 1
        status = "queued" if blocks.lower() == NONE else "raised"
        item = QueueItem(f"Q{number}", task.strip(), found_in.strip(), blocks, status)
        self.items.append(item)
        self._save()
        return item

    def _save(self) -> None:
        rows = [item.row() for item in self.items]
        lines = self.lines[: self.start + 2] + rows + self.lines[self.end :]
        self.path.write_text("\n".join(lines) + "\n")
        self.end = self.start + 2 + len(rows)
        self.lines = lines

    def problems(self) -> list[str]:
        """Return every problem of the table."""
        found = [problem for item in self.items for problem in item.problems()]
        seen: set[str] = set()
        for item in self.items:
            if item.id in seen:
                found.append(f"The id {item.id} is used twice.")
            seen.add(item.id)
        return found

    def summary(self) -> str:
        """Return one line with the open and blocking counts."""
        open_items = [item for item in self.items if item.is_open]
        blocking = [item.id for item in open_items if item.is_blocking]
        line = f"Task queue: {len(open_items)} open items in {QUEUE_PATH}"
        if blocking:
            return line + f"; {len(blocking)} block current work ({', '.join(blocking)})."
        return line + "; none blocks current work."


def main() -> int:
    """Run the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="queue an item")
    add.add_argument("task")
    add.add_argument("--found-in", required=True, help="the step, review or session")
    add.add_argument("--blocks", default=NONE, help="the step or capability that it blocks")
    listing = sub.add_parser("list", help="print the items")
    listing.add_argument("--open", action="store_true", help="only queued and raised items")
    listing.add_argument("--blocking", action="store_true", help="only items that block")
    sub.add_parser("summary", help="print the counts in one line")
    sub.add_parser("check", help="check the format")
    args = parser.parse_args()

    try:
        queue = TaskQueue(args.root)
        if args.command == "add":
            item = queue.add(args.task, args.found_in, args.blocks)
            print(item.row())
            if item.is_blocking:
                print(f"{item.id} blocks {item.blocks!r}. Tell the user in this turn.")
        elif args.command == "list":
            for item in queue.items:
                if (args.open and not item.is_open) or (args.blocking and not item.is_blocking):
                    continue
                print(item.row())
        elif args.command == "summary":
            print(queue.summary())
        else:
            problems = queue.problems()
            for problem in problems:
                print(problem, file=sys.stderr)
            if problems:
                return 1
            print(f"{QUEUE_PATH}: {len(queue.items)} items, format correct.")
    except QueueError as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
