#!/usr/bin/env python3
"""Tasks: what the user approves, and the record of what an agent decided inside one.

A plan may hold a table ``## Tasks``. A task states an endpoint that can be checked, the
folders that its work may change, its budget, and the committed checks and the frozen files
that it may change.
Each row of the Steps table names its task in the column ``Task``. The user approves a task
and accepts it at its endpoint (``tools/approve.py``). Inside an approved task an agent
decides by itself, and each decision leaves an entry in ``docs/plan/task-log.jsonl`` that
the acceptance of the task shows to the user (sequencing.md 5.8).

Standard library only.

Usage
-----
``python3 tools/tasks.py``
    List every task with its state.
``python3 tools/tasks.py report 2``
    Print what the user reads before they accept task 2: every row with its registration
    and its verdict, and every decision that an agent took by itself.
``python3 tools/tasks.py drop 5 --reason "Row 4 answered the question that this row asked"``
    Drop row 5 of an approved task. The tool sets the status of the row and logs the reason.
``python3 tools/tasks.py note tests/test_scorer.py --reason "The tolerance was 1e-3 too tight"``
    Record that a file changes although it is a frozen file, a committed check, or a file
    outside the folders of the task. For a frozen file or a check that the task does not
    name, the entry asks the user, who allows the change. ``--task`` and ``--row`` name the
    task and the row when more than one is in work.
``python3 tools/tasks.py stop 2 --because budget --reason "40 of 40 GPU hours are used"``
    Stop task 2, because its budget is used up or its endpoint cannot be reached
    (``--because endpoint``). No further row of it starts until the user has decided.
``python3 tools/tasks.py end 2``
    State that task 2 has reached its endpoint, so that it waits for the user's acceptance.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import approvals
import plan_steps
import step_record

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
SECTION = "Tasks"
TASK_ITEM = "task"
ACCEPTANCE_ITEM = "task-acceptance"
REGISTER, DROP, CHANGE, STOP, END = "register", "drop", "change", "stop", "end"
BECAUSE = {
    "budget": "its budget is used up",
    "endpoint": "its endpoint cannot be reached",
}
# The folders in which an agent keeps the plan, its records and its notes. A file there
# belongs to every task, so a change of it needs no entry.
SHARED = ("docs", "memory")
FROZEN = "docs/plan/frozen/"
ABSENT = "absent"
CONCLUDED = ("awaiting acceptance", "closed")


def _mapping(value: object) -> dict[str, Any]:
    """Return *value* when it is a mapping, and an empty one otherwise."""
    return value if isinstance(value, dict) else {}


def content_hash(data: bytes | None) -> str:
    """Return the hash by which the log names the content of a file, or ``absent``."""
    return ABSENT if data is None else hashlib.sha256(data).hexdigest()[:16]


def _git(root: Path, *args: str) -> bytes | None:
    """Return what git prints for *args* in *root*, or ``None`` when git refuses."""
    try:
        done = subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


def content_at(root: Path, ref: str | None, path: str) -> bytes | None:
    """Return *path* at *ref*; ``""`` names the index and ``None`` the files on disk."""
    if ref is None:
        target = root / path
        return target.read_bytes() if target.is_file() else None
    return _git(root, "show", f"{ref}:./{path}")


def _inside(path: str, folders: tuple[str, ...]) -> bool:
    """Return whether *path* is one of *folders* or lies in one; ``""`` is every folder."""
    return any(not one or path == one or path.startswith(one + "/") for one in folders)


@dataclass(frozen=True)
class Task:
    """One row of the Tasks table."""

    number: int
    cells: dict[str, str]

    @property
    def name(self) -> str:
        """Return what the task is, in the words of its row."""
        return self.cells.get("task", "")

    @property
    def endpoint(self) -> str:
        """Return the done-condition of the task."""
        return self.cells.get("endpoint", "")

    @property
    def folders(self) -> tuple[str, ...] | None:
        """Return the folders that the task may change, or ``None`` when it states none."""
        return plan_steps.folders(self._cell("folders"))

    @property
    def checks(self) -> set[str]:
        """Return the committed checks that the task may change.

        Each name is given as a file and, with ``/`` at its end, as a folder, because the
        lock check reads a folder only in that form.
        """
        named = plan_steps.folders(self._cell("checks")) or ()
        return {form for one in named if one for form in (one, f"{one}/")}

    @property
    def frozen(self) -> set[str]:
        """Return the frozen files that the task may change with a recorded reason."""
        return set(plan_steps.folders(self._cell("frozen")) or ())

    def names(self, path: str) -> bool:
        """Return whether the task names *path*, or a folder that holds it, as its own.

        The cells for the checks and for the frozen files count. A cell that names the whole
        repository names nothing, because the user then approved no file in particular.
        """
        own = tuple(one.rstrip("/") for one in (*self.checks, *self.frozen))
        return _inside(path, tuple(one for one in own if one not in ("", ".")))

    def _cell(self, start: str) -> str:
        return next((text for name, text in self.cells.items() if name.startswith(start)), "")

    @property
    def hash(self) -> str:
        """Return the hash of the text that an approval of the task covers."""
        return approvals.digest(self.cells)


class Tasks:
    """The tasks of one plan, with what the user approved and what the agents logged."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.held = approvals.of(root)
        self.log = approvals.log(root)
        self.problems: list[str] = []
        self.table: dict[int, Task] = {}
        self._rows: dict[int, object] = {}
        path = root / plan_steps.PLAN
        text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
        if re.search(rf"^## {SECTION}[ \t]*$", text, flags=re.MULTILINE):
            self._read(plan_steps.Visible(text).text)

    def _read(self, visible: str) -> None:
        found = plan_steps.section(visible, SECTION)
        if found is None:
            return
        table = plan_steps.Table.read(SECTION, found[0], found[1], self.problems)
        names = [name.strip("`* ") for name in table.header]
        for wanted in ("#", "task", "endpoint"):
            if table.header and wanted not in names:
                self.problems.append(f"{plan_steps.PLAN} '## {SECTION}' has no column '{wanted}'.")
        if self.problems or not table.header:
            return
        for line, cells in table.rows:
            held = dict(zip(names, (" ".join(cell.split()) for cell in cells)))
            stated = held.pop("#").strip("`* ")
            if not stated.isdigit() or int(stated) in self.table:
                self.problems.append(
                    f"{plan_steps.PLAN} line {line}: a row of '{SECTION}' needs a number of "
                    "its own in the column '#'."
                )
                continue
            kept = {name: cell for name, cell in held.items() if not name.startswith("status")}
            self.table[int(stated)] = Task(int(stated), kept)
        self._rows = dict(plan_steps.StepsTable.load(self.root, required=False).rows)
        for number, row in sorted(self._rows.items()):
            named = getattr(row, "task", None)
            if named is not None and named not in self.table:
                self.problems.append(
                    f"{plan_steps.PLAN}: row {number} names task {named}, which '## {SECTION}' "
                    "does not have."
                )

    # --- What the plan states ---------------------------------------------------------

    def of_row(self, row: int) -> Task | None:
        """Return the task that row *row* of the Steps table names, or ``None``."""
        named = getattr(self._rows.get(row), "task", None)
        return self.table.get(named) if named is not None else None

    def rows(self, number: int) -> list[object]:
        """Return the rows of the Steps table that name task *number*, by row number."""
        return [row for _, row in sorted(self._rows.items()) if getattr(row, "task", 0) == number]

    def row_snapshot(self, number: int) -> dict[str, dict[str, str]]:
        """Return the rows of task *number* as they now read, for the entry of an approval."""
        found = {}
        for row in self.rows(number):
            cells = step_record.row_cells(self.root, row.number)  # type: ignore[attr-defined]
            if row.status == "dropped":  # type: ignore[attr-defined]
                cells["status"] = "dropped"
            found[str(row.number)] = cells  # type: ignore[attr-defined]
        return found

    # --- What the user approved -------------------------------------------------------

    def approval(self, number: int) -> approvals.Item | None:
        """Return the newest approval of task *number*, whatever text it covered."""
        return self.held.latest(TASK_ITEM, task=number)

    def approved(self, number: int) -> bool:
        """Return whether the user approved task *number* as it now reads, in an approved plan."""
        task, held = self.table.get(number), self.approval(number)
        covered = task is not None and held is not None and held.get("hash") == task.hash
        return covered and step_record.plan_approved(self.root)

    def was_approved(self, number: int, text_hash: str) -> bool:
        """Return whether the user ever approved task *number* with the text of *text_hash*."""
        return self.held.latest(TASK_ITEM, task=number, hash=text_hash) is not None

    def accepted(self, number: int) -> bool:
        """Return whether the user accepted task *number* and has not approved it again since."""
        for entry in reversed(self.held.entries):
            for item in reversed(entry.items):
                if item.get("task") == number and item.get("what") in (TASK_ITEM, ACCEPTANCE_ITEM):
                    return bool(item["what"] == ACCEPTANCE_ITEM)
        return False

    # --- What the agents logged -------------------------------------------------------

    def logged(self, what: str, number: int) -> list[tuple[approvals.Entry, approvals.Item]]:
        """Return the entries of kind *what* that the log holds for task *number*, oldest first."""
        return list(self.log.find(what, task=number))[::-1]

    def stopped(self, number: int) -> approvals.Item | None:
        """Return the stop of task *number* that the user has not answered, or ``None``."""
        held = self.approval(number) or {}
        stops = held.get("stops")
        seen = stops if isinstance(stops, list) else []
        open_stops = [item for entry, item in self.logged(STOP, number) if entry.id not in seen]
        return open_stops[-1] if open_stops else None

    def ended(self, number: int) -> approvals.Entry | None:
        """Return the entry that brought task *number*, as it now reads, to its endpoint."""
        task = self.table.get(number)
        ends = self.logged(END, number)
        found = [e for e, item in ends if task and item.get("hash") == task.hash]
        return found[-1] if found else None

    def state(self, number: int) -> str:
        """Return the state of task *number*.

        It is one of ``not approved``, ``in work``, ``stopped``, ``at its endpoint`` and
        ``accepted``.
        """
        if self.accepted(number):
            return "accepted"
        if not self.approved(number):
            return "not approved"
        if self.stopped(number) is not None:
            return "stopped"
        return "at its endpoint" if self.ended(number) is not None else "in work"

    def closed_reason(self, number: int) -> str:
        """Return why no row of task *number* may start now, or ``""`` when one may."""
        state = self.state(number)
        if state == "in work":
            return ""
        ask = (
            "Show the user what `python3 tools/approve.py` lists and ask them with the question "
            "that `python3 tools/approve.py ask` prints (sequencing.md 5.8)"
        )
        if state == "not approved":
            return (
                f"task {number} is not approved as it now reads. The user approves a task, and "
                f"a change of its text needs them again. {ask}"
            )
        if state == "stopped":
            stop = self.stopped(number) or {}
            return (
                f"task {number} was stopped, because {stop.get('reason', 'no reason is logged')}. "
                f"The user decides how it goes on. {ask}"
            )
        if state == "accepted":
            return (
                f"task {number} is accepted, and an accepted task is not reopened by an agent. "
                "A planning session adds a task or changes this one, and the user approves that"
            )
        return f"task {number} is at its endpoint and waits for the user's acceptance. {ask}"

    def registered(self, record: step_record.StepRecord) -> bool:
        """Return whether the tool locked the registration of *record* inside an approved task.

        The log holds an entry with the hash that the record states, for a task that the user
        approved with the text that the entry names.
        """
        stated = record.field("Registered")
        for _, item in self.log.find(REGISTER, row=record.number, registered=stated):
            task = item.get("task")
            if isinstance(task, int) and self.was_approved(task, str(item.get("hash", ""))):
                return True
        return False

    def dropped(self, row: int) -> approvals.Item | None:
        """Return the entry with which an agent dropped *row*, or ``None``."""
        return self.log.latest(DROP, row=row)

    def task_of_record(self, row: int) -> int:
        """Return the task in which the record of *row* is judged, or 0 for none.

        A row counts as part of a task once the user has approved that task at least once.
        """
        task = self.of_row(row)
        return task.number if task is not None and self.approval(task.number) is not None else 0

    def in_work(self) -> list[int]:
        """Return the tasks of the records that are in work in this checkout."""
        records = step_record.StepRecords(self.root).all()
        found = {self.task_of_record(r.number) for r in records if r.running}
        return sorted(found - {0})

    # --- What an agent decides ----------------------------------------------------------

    def _open(self, number: int) -> Task:
        """Return task *number* when rows of it may start.

        Raises
        ------
        approvals.ApprovalError
            The plan has no such task, or the task is not in work.
        """
        task = self.table.get(number)
        if task is None:
            raise approvals.ApprovalError(f"the plan has no task {number}")
        if reason := self.closed_reason(number):
            raise approvals.ApprovalError(reason)
        return task

    def register(self, record: step_record.StepRecord) -> approvals.Entry:
        """Log that the tool locked the registration of *record* before its work.

        Raises
        ------
        approvals.ApprovalError
            The row is in no task, or its task is not in work.
        """
        task = self.of_row(record.number)
        if task is None:
            raise approvals.ApprovalError(f"row {record.number} names no task")
        self._open(task.number)
        item = {
            "what": REGISTER,
            "task": task.number,
            "hash": task.hash,
            "row": record.number,
            "name": record.name,
            "registered": record.registration_hash(),
        }
        return self.log.append([item], approvals.TOOL)

    def drop(self, row: int, reason: str) -> approvals.Entry:
        """Set row *row* of a task in work to ``dropped``, and log the reason.

        Raises
        ------
        approvals.ApprovalError
            The row is in no task in work, is dropped already, or no reason is given.
        """
        task = self.of_row(row)
        if task is None:
            raise approvals.ApprovalError(
                f"row {row} names no task, so the user decides whether it is dropped"
            )
        self._open(task.number)
        if not reason.strip():
            raise approvals.ApprovalError("--reason states why the row is dropped")
        held = self._rows[row]
        if held.status == "dropped":  # type: ignore[attr-defined]
            raise approvals.ApprovalError(f"row {row} is dropped already")
        self._set_status(held.line, "dropped")  # type: ignore[attr-defined]
        item = {"what": DROP, "task": task.number, "row": row, "reason": " ".join(reason.split())}
        return self.log.append([item], approvals.TOOL)

    def _set_status(self, line_number: int, status: str) -> None:
        """Write *status* into the Status cell of the Steps row on line *line_number*."""
        path = self.root / plan_steps.PLAN
        lines = path.read_text(encoding="utf-8").split("\n")
        steps = plan_steps.StepsTable.load(self.root, required=False)
        at = next((i for i, name in enumerate(steps.header) if name.startswith("status")), -1)
        line = lines[line_number - 1].strip()
        inner = line[1:] if line.startswith("|") else line
        inner = inner[:-1] if inner.endswith("|") and not inner.endswith("\\|") else inner
        pieces = plan_steps.CELL_BREAK.split(inner)
        if at < 0 or at >= len(pieces):
            raise approvals.ApprovalError("the Status cell of the row could not be found")
        pieces[at] = f" {status} "
        lines[line_number - 1] = "|" + "|".join(pieces) + "|"
        path.write_text("\n".join(lines), encoding="utf-8")

    def note(
        self, paths: list[str], reason: str, task: int | None = None, row: int | None = None
    ) -> tuple[approvals.Entry, int]:
        """Log that *paths* change as they now read on disk; return the entry and its task.

        Inside a task in work the entry is the record that the checks ask for, for a file
        that no check guards and for a frozen file or a committed check that the task names.
        For any other frozen file or committed check, and without a task in work, the entry
        is a request, and the change counts once the user has approved it.

        Raises
        ------
        approvals.ApprovalError
            No path or no reason is given, or the task that is named is not in work.
        """
        if not paths or not reason.strip():
            raise approvals.ApprovalError(
                "name the file(s), and state with --reason why they change"
            )
        running = self.in_work()
        if task is None and len(running) > 1:
            raise approvals.ApprovalError(
                f"tasks {', '.join(str(n) for n in running)} are in work here, so --task says "
                "to which one the change belongs"
            )
        number = task if task is not None else running[0] if running else 0
        held = self._open(number) if number else None
        items = []
        for path in paths:
            own = held is not None and (
                held.names(path) or not guarded(self.root, path, "HEAD", None)
            )
            item: approvals.Item = {
                "what": CHANGE,
                "task": number if own else 0,
                "hash": held.hash if held is not None and own else "",
                "row": row or 0,
                "path": path,
                "before": content_hash(content_at(self.root, "HEAD", path)),
                "after": content_hash(content_at(self.root, None, path)),
                "reason": " ".join(reason.split()),
            }
            if number and not own:
                item["asked_in"] = number
            items.append(item)
        return self.log.append(items, approvals.TOOL), number

    def stop(self, number: int, because: str, reason: str) -> approvals.Entry:
        """Log that task *number* stops, because its budget is used up or its endpoint is lost.

        Raises
        ------
        approvals.ApprovalError
            The task is not in work, or no reason is given.
        """
        self._open(number)
        if because not in BECAUSE or not reason.strip():
            raise approvals.ApprovalError(
                "--because is `budget` or `endpoint`, and --reason states what was found"
            )
        said = f"{BECAUSE[because]}: {' '.join(reason.split())}"
        item = {"what": STOP, "task": number, "because": because, "reason": said}
        return self.log.append([item], approvals.TOOL)

    def unfinished(self, number: int, recompute: bool = True) -> list[str]:
        """Return why task *number* is not at its endpoint yet, as far as its rows say.

        A row whose record waits for the acceptance also has its reported numbers computed
        again, so that the acceptance of a task covers no number that nothing shows
        (working-method.md 4.4). A caller that has no time to run the commands of the records
        turns *recompute* off.
        """
        records = {r.number: r for r in step_record.StepRecords(self.root).all()}
        found = []
        kept = [row for row in self.rows(number) if row.status != "dropped"]  # type: ignore[attr-defined]
        if not kept:
            found.append(f"task {number} has no row that is not dropped")
        for row in kept:
            record = records.get(row.number)  # type: ignore[attr-defined]
            if record is None:
                found.append(f"row {row.number} has no step record")  # type: ignore[attr-defined]
            elif record.state not in CONCLUDED:
                found.append(f"{record.name} is {record.state}")
            elif recompute and step_record.awaiting(record).state == "awaiting acceptance":
                found += step_record.unshown_numbers(self.root, record.number)
        return found

    def end(self, number: int) -> approvals.Entry:
        """Log that task *number* has reached its endpoint.

        Raises
        ------
        approvals.ApprovalError
            The task is not in work, or a row of it is neither concluded nor dropped.
        """
        task = self._open(number)
        if gaps := self.unfinished(number):
            raise approvals.ApprovalError(
                "a task is at its endpoint when every row of it is concluded or dropped: "
                + "; ".join(gaps)
            )
        return self.log.append([{"what": END, "task": number, "hash": task.hash}], approvals.TOOL)

    # --- What the user reads ------------------------------------------------------------

    def differences(self, number: int) -> list[str]:
        """Return how task *number* differs from the last approval of it."""
        task, held = self.table[number], self.approval(number)
        if held is None:
            return [f"task {number}: new, never approved before"]
        then = _mapping(held.get("cells"))
        changed = [n for n in sorted({*then, *task.cells}) if then.get(n) != task.cells.get(n)]
        if not changed:
            return [f"task {number}: reads as it was approved before"]
        return [f"task {number}: changed since its last approval ({', '.join(changed)})"]

    def row_changes(self, number: int) -> dict[str, list[str]]:
        """Return the rows of task *number* added, reworded or removed since its approval."""
        held = self.approval(number) or {}
        then = _mapping(held.get("rows"))
        now = self.row_snapshot(number)
        reworded = []
        for row in sorted(set(then) & set(now), key=int):
            cells = step_record.ROW_CELLS
            names = [n for n in cells if then[row].get(n, "") != now[row].get(n, "")]
            if names:
                reworded.append(f"row {row} ({', '.join(names)})")
        return {
            "added": [f"row {row}" for row in sorted(set(now) - set(then), key=int)],
            "reworded": reworded,
            "removed": [f"row {row}" for row in sorted(set(then) - set(now), key=int)],
        }

    def changes(self, number: int) -> list[approvals.Item]:
        """Return the changes of files that agents logged for task *number*, oldest first."""
        return [item for _, item in self.logged(CHANGE, number)]

    def asked(self, number: int) -> list[tuple[approvals.Item, bool]]:
        """Return the changes that task *number* does not name, each with the user's answer.

        An agent asked for them while the task was in work. The answer is ``True`` once the
        user has allowed the change.
        """
        found = []
        for entry in self.log.entries:
            allowed = self.held.latest(approvals.EXCEPTION, request=entry.id) is not None
            for item in entry.items:
                if item.get("what") == CHANGE and item.get("asked_in") == number:
                    found.append((item, allowed))
        return found

    def summary(self, number: int) -> str:
        """Return one sentence that tells the user what the acceptance of task *number* covers."""
        rows = self.rows(number)
        dropped = len([row for row in rows if row.status == "dropped"])  # type: ignore[attr-defined]
        records = {r.number: r for r in step_record.StepRecords(self.root).all()}
        verdicts: dict[str, int] = {}
        for row in rows:
            record = records.get(row.number)  # type: ignore[attr-defined]
            if record is not None and row.status != "dropped":  # type: ignore[attr-defined]
                word = record.verdict or ("done" if record.kind == "setup" else "no verdict")
                verdicts[word] = verdicts.get(word, 0) + 1
        told = ", ".join(f"{count} {word}" for word, count in sorted(verdicts.items())) or "none"
        moved = self.row_changes(number)
        return (
            f"{len(rows)} row(s), of which {dropped} dropped; results: {told}; since your "
            f"approval {len(moved['added'])} row(s) were added, {len(moved['reworded'])} reworded "
            f"and {len(moved['removed'])} removed; {len(self.changes(number))} recorded change(s) "
            "of a frozen value, a committed check or a file outside its folders"
        )

    def report(self, number: int) -> list[str]:
        """Return what the user reads before they accept task *number*, line by line."""
        task = self.table[number]
        records = {r.number: r for r in step_record.StepRecords(self.root).all()}
        lines = [
            f"Task {number}: {task.name}",
            f"  Endpoint: {task.endpoint}",
            f"  State: {self.state(number)}",
            "  Rows:",
        ]
        for row in self.rows(number):
            lines += self._row_report(row, records.get(row.number))  # type: ignore[attr-defined]
        moved = self.row_changes(number)
        for name, rows in moved.items():
            lines.append(f"  Rows {name} since your approval: {', '.join(rows) or 'none'}")
        changes = self.changes(number)
        lines.append(
            "  Changes of a frozen value, a committed check or a file outside the folders: "
            + ("" if changes else "none")
        )
        for item in changes:
            where = f"row {item['row']}" if item.get("row") else "no row named"
            lines.append(
                f"    {item.get('path')} ({item.get('before')} -> {item.get('after')}, {where}): "
                f"{item.get('reason')}"
            )
        asked = self.asked(number)
        lines.append(
            "  Changes of a frozen value or a committed check that the task does not name: "
            + ("" if asked else "none")
        )
        for item, allowed in asked:
            answer = "you allowed it" if allowed else "it waits for you"
            lines.append(f"    {item.get('path')} ({answer}): {item.get('reason')}")
        for _, item in self.logged(STOP, number):
            lines.append(f"  It was stopped once: {item.get('reason')}")
        marginal = step_record._marginal_rows(self.root)
        skipped = [
            f"row {row.number} ({', '.join(marginal[row.number])})"  # type: ignore[attr-defined]
            for row in self.rows(number)
            if row.number in marginal  # type: ignore[attr-defined]
        ]
        lines.append(f"  Marginal work, which skipped its review: {', '.join(skipped) or 'none'}")
        return lines

    def _row_report(self, row: object, record: step_record.StepRecord | None) -> list[str]:
        number, step = row.number, row.step  # type: ignore[attr-defined]
        if row.status == "dropped":  # type: ignore[attr-defined]
            drop = self.dropped(number)
            why = drop.get("reason") if drop else "dropped before your approval"
            return [f"    row {number}, dropped: {step}", f"      reason: {why}"]
        if record is None:
            return [f"    row {number}, no step record: {step}"]
        locks = [(e, i) for e, i in self.log.find(REGISTER, row=number)][::-1]
        expected = " ".join(record.part("Expected outcome").split())[:300]
        result = record.verdict or ("done" if record.field(step_record.DONE) else record.state)
        lines = [f"    row {number}, {result}: {step} ({record.name})"]
        for entry, item in locks:
            lines.append(f"      registration locked at {entry.at} as {item.get('registered')}")
        if len(locks) > 1:
            lines.append(f"      NOTE the registration was locked {len(locks)} times")
        if locks and locks[-1][1].get("registered") != record.registration_hash():
            lines.append("      NOTE the registration differs from the one that was locked")
        if expected:
            lines.append(f"      expected: {expected}")
        if record.reaches_goal == "no":
            lines.append(f"      a dead end: {record.reaches_goal_reason or 'no reason stated'}")
        return lines

    def acceptance_items(self, number: int) -> list[approvals.Item]:
        """Return the items of an acceptance of task *number* as it now stands."""
        records = {r.number: r for r in step_record.StepRecords(self.root).all()}
        rows = {}
        for row in self.rows(number):
            record = records.get(row.number)  # type: ignore[attr-defined]
            if record is not None and step_record.awaiting(record).state == "awaiting acceptance":
                rows[str(record.number)] = {
                    "name": record.name,
                    "closed": step_record.awaiting(record).closed_hash(),
                    "verdict": record.verdict,
                    "reaches": record.reaches_goal,
                }
        own = [e.id for e in self.log.entries if any(i.get("task") == number for i in e.items)]
        item = {
            "what": ACCEPTANCE_ITEM,
            "task": number,
            "hash": self.table[number].hash,
            "rows": rows,
            "log": own,
        }
        answers = [a for row in rows for a in step_record.unconfirmed_answers(self.root, int(row))]
        unique = {approvals.canonical(a): a for a in answers}
        return [item, *unique.values()]

    def task_item(self, number: int) -> approvals.Item:
        """Return the item that approves task *number* as it now reads."""
        task = self.table[number]
        return {
            "what": TASK_ITEM,
            "task": number,
            "hash": task.hash,
            "cells": dict(task.cells),
            "rows": self.row_snapshot(number),
            "stops": [entry.id for entry, _ in self.logged(STOP, number)],
        }

    def to_approve(self) -> list[int]:
        """Return the tasks that an approval of the plan covers: all but the accepted ones."""
        return [n for n in sorted(self.table) if not (self.accepted(n) and self._unchanged(n))]

    def _unchanged(self, number: int) -> bool:
        held = self.approval(number)
        return held is not None and held.get("hash") == self.table[number].hash

    # --- What the checks refuse ---------------------------------------------------------

    def check(self, before: str | None, after: str | None) -> list[str]:
        """Return what breaks the record of the tasks.

        *before* and *after* name the two states of a change, as git refs; ``""`` is the
        index. Without them, only the files on disk are read.
        """
        found = [*self.problems, *self.log.problems()]
        for number, row in sorted(self._rows.items()):
            task = self.of_row(number)
            if task is None or row.status != "dropped":  # type: ignore[attr-defined]
                continue
            held = self.approval(task.number) or {}
            then = _mapping(held.get("rows"))
            known = _mapping(then.get(str(number))).get("status") == "dropped"
            if held and not known and self.dropped(number) is None:
                found.append(
                    f"{plan_steps.PLAN}: row {number} of task {task.number} is dropped, and "
                    f"{approvals.LOG} holds no reason. Drop a row with `python3 tools/tasks.py "
                    'drop <row> --reason "<why>"`, so that the user reads the reason when they '
                    "accept the task"
                )
        if before is None or after is None:
            return found
        found += self.log.lost(self.log.committed(before), self.log.committed(after) or [])
        return found + self._outside(before, after)

    def _judged(self, before: str) -> list[int]:
        """Return the tasks to whose folders a change is held.

        These are the tasks that the user approved and had not accepted before the change.
        """
        earlier = set(self.held.committed(before) or [])
        found = []
        for number in sorted(self.table):
            done = next(self.held.find(ACCEPTANCE_ITEM, task=number), None)
            closed_before = self.accepted(number) and done is not None and done[0].line in earlier
            if self.approval(number) is not None and not closed_before:
                found.append(number)
        return found

    def _outside(self, before: str, after: str) -> list[str]:
        """Return the files of a change that lie outside the folders of the tasks in work."""
        ends = ["--cached"] if after == "" else [f"{before}..{after}"]
        listed = _git(self.root, "diff", "--name-only", "--no-renames", *ends)
        names = (listed or b"").decode("utf-8", "replace").splitlines()
        records = step_record.StepRecords(self.root).all()
        if any(r.running and not self.task_of_record(r.number) for r in records):
            return []  # a row outside the tasks is in work, and its own row states its folders
        tasks = (self.in_work() if after == "" else []) or self._judged(before)
        folders: list[str] = []
        for number in tasks:
            stated = self.table[number].folders
            if stated is None:
                return []
            folders += stated
        if not tasks:
            return []
        allowed = allowed_since(self.root, before, after)
        outside = [
            name
            for name in names
            if not _inside(name, (*folders, *SHARED)) and not approvals.excepted(name, allowed)
        ]
        if not outside:
            return []
        return [
            f"{', '.join(outside)} changed, and the folders of task(s) "
            f"{', '.join(str(n) for n in tasks)} do not hold them. An agent may change such a "
            'file when it records why: `python3 tools/tasks.py note <path> --reason "<why>"`, '
            f"and commit {approvals.LOG} with the change"
        ]


def guarded(root: Path, path: str, before: str, within: str | None) -> bool:
    """Return whether a change of *path* is one of a frozen value or of a committed check.

    ``pyproject.toml`` counts when its tables that set how strict the checks are differ
    between *before* and *within*, as the lock check reads it.
    """
    import check_locks  # it imports this module

    if path.startswith(FROZEN) or check_locks.is_check(path):
        return True
    if path != check_locks.PYPROJECT:
        return False
    was, now = (
        (content_at(root, ref, path) or b"").decode("utf-8", "replace") for ref in (before, within)
    )
    return check_locks.strictness(was) != check_locks.strictness(now)


def changes_since(root: Path, before: str, within: str | None) -> set[str]:
    """Return the paths whose change an agent recorded inside an approved task.

    An entry counts for the change that brings it: the log at *before* does not hold it, and
    the state *within* does. The task that it names was approved by the user with the text
    that the entry names, and the file reads in that state as the entry says. A frozen file
    or a committed check counts only when that approved text names it.
    """
    tasks = of(root)
    kept = None if within is None else set(tasks.log.committed(within) or [])
    found: set[str] = set()
    for entry in tasks.log.added_since(before):
        if kept is not None and entry.line not in kept:
            continue
        for item in entry.items:
            task, path = item.get("task"), item.get("path")
            if item.get("what") != CHANGE or not isinstance(task, int) or not isinstance(path, str):
                continue
            approved = tasks.held.latest(TASK_ITEM, task=task, hash=str(item.get("hash", "")))
            if approved is None or item.get("after") != content_hash(
                content_at(root, within, path)
            ):
                continue
            own = Task(task, {str(k): str(v) for k, v in _mapping(approved.get("cells")).items()})
            if own.names(path) or not guarded(root, path, before, within):
                found.add(path)
    return found


_READ: dict[Path, tuple[tuple[tuple[int, int], ...], Tasks]] = {}


def of(root: Path) -> Tasks:
    """Return the tasks of *root*, read again only when the plan or an entries file changed."""
    stamps = []
    for name in (str(plan_steps.PLAN), approvals.FILE, approvals.LOG):
        try:
            found = (root / name).stat()
            stamps.append((found.st_mtime_ns, found.st_size))
        except OSError:
            stamps.append((0, 0))
    held = _READ.get(root)
    if held is None or held[0] != tuple(stamps):
        held = (tuple(stamps), Tasks(root))
        _READ[root] = held
    return held[1]


def requests(root: Path) -> list[approvals.Item]:
    """Return the changes that were logged outside every task and that the user has not allowed.

    Each holds the paths and the reason of one entry of the log, and the id of that entry.
    """
    held = approvals.of(root)
    found = []
    for entry in approvals.log(root).entries:
        asked = [i for i in entry.items if i.get("what") == CHANGE and i.get("task") == 0]
        if asked and held.latest(approvals.EXCEPTION, request=entry.id) is None:
            paths = [str(item.get("path")) for item in asked]
            found.append({"paths": paths, "reason": asked[0].get("reason"), "request": entry.id})
    return found


def allowed_since(root: Path, before: str, within: str | None) -> set[str]:
    """Return the paths that may change although a check guards them.

    These are the paths of the user's exceptions and the paths whose change an agent recorded
    inside an approved task.
    """
    return approvals.exceptions_since(root, before, within) | changes_since(root, before, within)


def cmd_list(tasks: Tasks) -> int:
    """Print every task with its state."""
    if not tasks.table:
        print(
            f"{plan_steps.PLAN} holds no table '## {SECTION}', so each row is approved and "
            "accepted by itself."
        )
    for number, task in sorted(tasks.table.items()):
        rows = ", ".join(str(row.number) for row in tasks.rows(number))  # type: ignore[attr-defined]
        print(f"  task {number} ({tasks.state(number)}): {task.name}; rows: {rows or 'none'}")
    for problem in tasks.problems:
        print(f"  FAIL {problem}", file=sys.stderr)
    return 1 if tasks.problems else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="repository root")
    sub = ap.add_subparsers(dest="command")
    report = sub.add_parser("report", help="print what the user reads before an acceptance")
    report.add_argument("task", type=int)
    drop = sub.add_parser("drop", help="drop a row of an approved task, with the reason")
    drop.add_argument("row", type=int)
    drop.add_argument("--reason", default="")
    note = sub.add_parser("note", help="record why a guarded or outside file changes")
    note.add_argument("paths", nargs="+")
    note.add_argument("--reason", default="")
    note.add_argument("--task", type=int)
    note.add_argument("--row", type=int)
    stop = sub.add_parser("stop", help="stop a task whose budget or endpoint is lost")
    stop.add_argument("task", type=int)
    stop.add_argument("--because", default="")
    stop.add_argument("--reason", default="")
    end = sub.add_parser("end", help="state that a task has reached its endpoint")
    end.add_argument("task", type=int)

    args = ap.parse_args()
    tasks = of(args.root.resolve())
    try:
        if args.command == "report":
            if args.task not in tasks.table:
                print(f"FAIL the plan has no task {args.task}.")
                return 1
            print("\n".join(tasks.report(args.task)))
        elif args.command == "drop":
            tasks.drop(args.row, args.reason)
            print(
                f"Row {args.row} is dropped, and {approvals.LOG} holds the reason. The user "
                "reads it when they accept the task. Commit both files."
            )
        elif args.command == "note":
            entry, number = tasks.note(args.paths, args.reason, args.task, args.row)
            waits = [str(item.get("path")) for item in entry.items if item.get("task") == 0]
            print(f"{approvals.LOG} holds the change of {', '.join(args.paths)}.")
            if number and len(waits) < len(args.paths):
                print(
                    f"What belongs to task {number} is accepted by the checks in the commit "
                    "that also brings this entry."
                )
            if waits:
                why = (
                    f"Task {number} does not name {', '.join(waits)} among its frozen files or "
                    "its checks"
                    if number
                    else "No task is in work"
                )
                print(
                    f"{why}, so the change counts only once the user has allowed it: show them "
                    "what `python3 tools/approve.py` lists."
                )
        elif args.command == "stop":
            tasks.stop(args.task, args.because, args.reason)
            print(
                f"Task {args.task} is stopped. No further row of it starts until the user has "
                "decided: show them what `python3 tools/approve.py` lists."
            )
        elif args.command == "end":
            tasks.end(args.task)
            print(
                f"Task {args.task} is at its endpoint and waits for the user's acceptance. "
                f"`python3 tools/tasks.py report {args.task}` prints what they read first."
            )
        else:
            return cmd_list(tasks)
    except approvals.ApprovalError as error:
        print(f"FAIL {error}.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
