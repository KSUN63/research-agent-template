#!/usr/bin/env python3
"""Step records: what a step expects before the work, and what the result means after it.

Every step of the plan has one record in ``docs/plan/steps/``, and every record has the same
five sections in the same order. The record of a setup row is short: its registration is the
done-condition and the budget of its plan row, and the agent closes it with ``done``. For
every other record, the agent writes the registration before the work: the investigation,
the assumptions, the expected outcome, and what each outcome will mean. A
person approves it, and the approval stores a hash of the registration. After the work the
agent appends the result, the analysis and the consequence for the plan. The registration is
never edited again; a correction is a dated entry under ``Amendments``.

An approval is an entry of ``docs/plan/approvals.jsonl`` (``tools/approvals.py``), which is
written when the user approves in the question prompt or in a terminal of their own
(``tools/approve.py``). The lines ``Status``, ``Approved by`` and ``Plan reviewed by`` show
the state to a reader, and they count only when such an entry agrees.

The user approves tasks (``tools/tasks.py``). Inside a task that the user approved, the tool
locks a registration before the work (``register``, or ``new --from-plan``), and no person
approves the row or accepts its record: the user accepts the task at its endpoint. In a plan
without a Tasks table each row is its own task, and the user approves and accepts each one.

Standard library only, because the hooks import this module before any venv exists.

Usage
-----
``python3 tools/step_record.py new 3 scorer-baseline --title "The scorer reproduces table 2"``
    Create the record of step 3 from the fixed format.
``python3 tools/step_record.py status``
    List every record with its state.
``python3 tools/step_record.py register 3``
    The agent locks the registration of record 3, whose row belongs to a task that the user
    approved. The tool logs the lock before the work, and no person approves the row.
``python3 tools/approve.py``
    What waits for the user: the plan with its tasks, a task at its endpoint, and, in a plan
    without tasks, each row, registration and result. The user approves in the question
    prompt, which an agent opens with the question that ``approve.py ask`` prints.
``python3 tools/step_record.py approve plan`` (also ``approve 3``, ``approve row --row 3``,
``approve breakdown --row 3`` and ``accept 3``)
    The user approves one thing in a terminal of their own: the plan with its tasks, the
    registration of record 3, row 3 as it now reads, the marginal work of row 3, or the
    result of record 3. The command asks for a typed ``yes``, and it refuses without a
    terminal. ``--by`` states another name than the one that git knows.
``python3 tools/step_record.py done 1``
    The agent closes the record of a setup row once its Result holds the output of the
    done-condition command (sequencing.md 5.8).
``python3 tools/step_record.py ready``
    List the rows in work, in this checkout and in every other worktree of the repository,
    and the rows that may start now beside them (sequencing.md 5.1).
``python3 tools/step_record.py effect 3``
    State what the acceptance of record 3 would let start and what it would leave held, without
    changing anything. ``/reevaluate`` gives the user this answer in place of a guess.
``python3 tools/step_record.py check [--staged | --base origin/main]``
    Check the format and the locks. With a git option, also check that no committed
    registration and no closed record was changed. Used by pre-commit and by CI.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
from dataclasses import dataclass, replace
from datetime import date
from functools import cached_property
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import approvals

ASK = (
    "Show the user what `python3 tools/approve.py` lists, and ask them with the question that "
    "`python3 tools/approve.py ask` prints (sequencing.md 5.8)"
)

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
FOLDER = "docs/plan/steps"
FILE_NAME = re.compile(r"^(\d{2,})-[a-z0-9][a-z0-9-]*\.md$")
SECTIONS = ("Registration", "Result", "Analysis", "Consequence for the plan", "Amendments")
PARTS = (
    "Investigation",
    "Assumptions",
    "Expected outcome",
    "What each outcome will mean",
    "Discretion",
)
PERSON_FIELDS = ("Status", "Approved by", "Registered", "Plan reviewed by")
# The kind of a row sets its process (change-scope.md 3.2, sequencing.md 5.10). A record
# without a Kind line was written before kinds existed and keeps the full process.
KINDS = ("setup", "exploratory", "reportable")
DEFAULT_KIND = "reportable"
# What a marginal row adds to the text that locks its record. Any other row adds nothing.
MARGINAL_LOCK = "\nImportance: marginal"
# The line with which a plan said, before approvals were entries, who approved the marginal work
# of a row. `tools/approve.py adopt` reads it once; nothing counts it (change-scope.md 3.2).
BREAKDOWN = "Breakdown approved"
BREAKDOWN_LINE = re.compile(
    rf"^{BREAKDOWN}: row (\d+), .*\S, \d{{4}}-\d\d-\d\d, ([0-9a-f]{{16}})[ \t]*$", re.MULTILINE
)
# The line with which a plan said, before approvals were entries, who approved one row and the
# hash of the text that this person read. `tools/approve.py adopt` reads it once; nothing
# counts it. The approval of a row is now an entry of the approvals file (sequencing.md 5.8).
ROW_APPROVED = "Row approved"
ROW_LINE = re.compile(
    rf"^{ROW_APPROVED}: row (\d+), .*\S, \d{{4}}-\d\d-\d\d, ([0-9a-f]{{16}})[ \t]*$", re.MULTILINE
)
SETUP_PARTS = ("Done when", "Budget")
# The line that `done` sets in a setup record, and that an agent does not write by hand.
DONE = "Done"
# The output of the done-condition command, which a setup record holds before it is done.
OUTPUT_BLOCK = re.compile(r"^ {0,3}(`{3,}|~{3,})", re.MULTILINE)
VERDICTS = ("confirmed", "contradicted", "undecided")
# Whether the branch of a finished step still leads to the end goal. "no" makes the step a
# dead end on both maps once a person has accepted the record (sequencing.md 5.8).
# A later finding may change the answer of a closed record through a dated Amendments entry,
# so the last answer in the analysis and the amendments counts.
REACHES_GOAL = re.compile(r"Reaches the end goal:[ \t]*(yes|no)\b[ \t,;:.-]*(.*)", re.IGNORECASE)
UNSET = "—"
# A placeholder of the format: a line that is only `TODO`, or a table cell that is only
# `TODO`. The word inside a sentence is text, because a registration may write about it.
PLACEHOLDER = re.compile(r"^[ \t]*TODO[ \t]*$|\|[ \t]*TODO[ \t]*(?=\|)", re.MULTILINE)
# The first row of the Discretion part states the budget of the step (sequencing.md 5.10).
# This finds the row; that its bound is real is read by the person who approves the record.
BUDGET_ROW = re.compile(r"^\|[ \t]*Budget[ \t]*\|", re.MULTILINE)
PLAN_FILE = "docs/plan/PLAN.md"
# A registration that an approved plan row locks carries this line (sequencing.md 5.8).
PLAN_LOCK = re.compile(r"^Locked to plan row (\d+), ([0-9a-f]{16})\.?[ \t]*$", re.MULTILINE)
PLAN_PART = "#### "
# A record in one of these states is a row in work: it counts against the cap of rows that
# run at once (sequencing.md 5.1). A record that waits for a person to accept its result is
# not in work. A `confirmed` one holds up nothing, and a `contradicted` or `undecided` one
# holds up the rows that list its row under Blocked by (5.8).
IN_WORK = ("open", "awaiting analysis")
# The order in which a record moves on, so that of two copies the later one is known.
STATE_ORDER = ("draft", "open", "awaiting analysis", "awaiting acceptance", "closed")
# The line of docs/plan/README.md that states how many rows may be in work at once.
CAP_FILE = "docs/plan/README.md"
CAP_LINE = re.compile(r"^Rows in work at once:[ \t]*`?(\d+)`?", re.MULTILINE)
# The kinds of item that the approvals file holds for the plan and its records.
PLAN_ITEM, ROW_ITEM, BREAKDOWN_ITEM = "plan", "row", "breakdown"
RECORD_ITEM, ACCEPTANCE_ITEM, REACHES_ITEM = "record", "acceptance", "reaches"
TASK_ACCEPTANCE_ITEM = "task-acceptance"
SETTING_ITEM, ANSWER_ITEM = "setting", "answer"
ROWS_IN_WORK, MAY_MERGE_SETTING = "rows-in-work", "agent-may-merge"
# The cells of a row that its approval covers beside its registration. The status and the
# branch change while the row runs, so they are not among them.
ROW_CELLS = ("step", "done when", "kind", "importance", "tests", "budget", "touches", "blocked by")
IMPORTANCE_ORDER = ("marginal", "important", "important, load-bearing")

FORMAT = """\
# Step {number}: {title}

Status: draft
Approved by: —
Registered: —
Plan reviewed by: —

<!-- The tools set the four lines above, when the user approves or accepts and when a
     registration is locked inside an approved task. Nobody edits them by hand.
     The five sections below keep their names and order. -->

## Registration

<!-- Written before the work. Locked by the approval and not edited afterwards. -->

### Investigation

TODO

### Assumptions

TODO

### Expected outcome

TODO

### What each outcome will mean

| Outcome | What it means | Consequence for the plan |
| --- | --- | --- |
| As expected | TODO | TODO |
| Contrary to the expectation | TODO | TODO |
| Undecided | TODO | TODO |

### Discretion

<!-- What the agent decides alone inside this step, and where it stops instead of asking
     (`docs/rules/sequencing.md` 5.10). The first row states the budget, in the unit that
     the `Resource` column of the plan row uses. Where the step spends nothing that can be
     measured, the bound reads "the done-condition bounds this step"; no figure is invented.
     A row without a bound is not a discretion row. -->

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | TODO | The bound is reached |
| TODO | TODO | TODO |

## Result

<!-- Written after the work. Facts only, each with its evidence. Each number that the record
     reports stands in a table under the heading "### Reported values", with the columns
     Name | What it is | Value | Command | Reads. A record that reports no number holds the
     line "Reported values: none" (working-method.md 4.4). -->

## Analysis

<!-- The result against the registration above. The registration is not reworded. -->

Verdict: —

<!-- Does this step's branch still lead to the end goal? "yes", or "no, because ..." when the
     step failed in a way that no later step can route around. "no" marks a dead end. -->
Reaches the end goal: —

## Consequence for the plan

<!-- What changes in the remaining steps of PLAN.md, or "none" with the reason. -->

## Amendments

<!-- Dated corrections. The only place where text is added after the record is closed. -->
"""


SETUP_FORMAT = """\
# Step {number}: {title}

Kind: setup
Status: draft
Approved by: —
Registered: —
Plan reviewed by: —
Done: —

<!-- A setup row builds what later steps run on (`docs/rules/sequencing.md` 5.8). Its
     done-condition is the whole of its expectation. The agent closes this record with
     `python3 tools/step_record.py done <row>` once the Result holds the output of the
     done-condition command. An agent does not edit the lines above by hand. -->

## Registration

### Done when

{done_when}

### Budget

{budget}

Locked to plan row {number}, {lock}.

## Result

<!-- The output of the done-condition command in a fenced code block, then each fact that a
     later row needs, such as a version or a path, with its evidence. -->

## Analysis

<!-- A setup row states no verdict. -->

## Consequence for the plan

<!-- "none", or what the later rows must know. -->

## Amendments

<!-- Dated corrections. The only place where text is added after the record is done. -->
"""


def plan_table_row(root: Path, number: int) -> object | None:
    """Return row *number* of the Steps table of the plan, or ``None`` when it has none.

    The module is imported here, because ``plan_steps`` imports this module. A project
    without it has no row to lock a setup record to, so the lock does not hold.
    """
    try:
        import plan_steps
    except ImportError:
        return None
    table = plan_steps.StepsTable.load(root)
    return table.rows.get(number) or table.counted.get(number)


def setup_lock_text(row: object) -> str:
    """Return the cells of a setup row that its record is locked to.

    The status, the branch and the blockers of the row change while it runs, so they are not
    part of the lock. The step, the done-condition, the kind and the budget are.
    """
    cells = (row.step, row.done_when, row.kind, row.budget)  # type: ignore[attr-defined]
    return "\n".join(cell.strip() for cell in cells)


def lock_hash(root: Path, number: int, text: str) -> str:
    """Return the hash that locks a new record to *text*, the approved text of row *number*."""
    row = plan_table_row(root, number)
    marginal = row is not None and row.importance == "marginal"  # type: ignore[attr-defined]
    return plan_hash(text + MARGINAL_LOCK if marginal else text)


def lock_holds(root: Path, number: int, text: str, locked: str) -> bool:
    """Return whether *text*, the present text of row *number*, is what *locked* stands for.

    A row that was made marginal after its approval breaks the lock, because it would lose its
    review. A marginal row that was made important keeps it, because more process is always
    allowed. A row that is not marginal has the hash that it had before importance existed.
    """
    return locked in (lock_hash(root, number, text), plan_hash(text + MARGINAL_LOCK))


def plan_row(root: Path, number: int) -> str | None:
    """Return the ``### Row <number>`` section of the plan, or ``None`` when there is none.

    This does not ask whether the plan is approved. A lock is verified against the text of
    the row it cites, so an unrelated edit elsewhere in the plan, or a planning session that
    sets the status back to draft, does not break the locks of records that already ran.
    """
    path = root / PLAN_FILE
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8", errors="replace")
    found = re.search(
        rf"^### Row {number}\b.*?(?=^### |^## |\Z)", text, flags=re.MULTILINE | re.DOTALL
    )
    return found.group(0).strip() if found else None


# The status of a plan whose path the user has not confirmed yet (`/plan-project` step 2).
OUTLINE = "outline"


def plan_states_approval(root: Path) -> bool:
    """Return whether the plan states ``Status: approved`` above its first section."""
    path = root / PLAN_FILE
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf-8", errors="replace")
    return bool(re.search(r"^Status:[ \t]*approved\b", _halves(text)[0], flags=re.MULTILINE))


def plan_approved(root: Path) -> bool:
    """Return whether the user approved the plan: the plan says so, and an entry agrees.

    The line alone approves nothing, because every way of writing a file can write it. A plan
    that a planning session set back to draft is not approved either, whatever the file holds.
    """
    return plan_states_approval(root) and approvals.of(root).latest(PLAN_ITEM) is not None


def plan_gap(root: Path) -> str:
    """Return what to say about a plan whose line of approval no entry backs, or ``""``.

    This is the state of a project that was approved before approvals were entries, and of a
    plan whose line somebody wrote by hand.
    """
    if not plan_states_approval(root) or plan_approved(root):
        return ""
    return (
        f"{PLAN_FILE} states `Status: approved`, and {approvals.FILE} holds no approval of the "
        "plan, so the line approves nothing. When the user did approve this plan, before "
        "approvals were entries of that file, show them what `python3 tools/approve.py adopt` "
        "lists and ask them with the question that `python3 tools/approve.py ask adopt` prints "
        "(sequencing.md 5.8)"
    )


def _halves(text: str) -> tuple[str, str]:
    """Return what a plan states above its first section, and the rest."""
    found = re.search(r"^## ", text, flags=re.MULTILINE)
    return (text[: found.start()], text[found.start() :]) if found else (text, "")


def _latest_by_row(root: Path, what: str) -> dict[int, approvals.Item]:
    """Return the newest item of kind *what* that the user approved, for each row with one."""
    found: dict[int, approvals.Item] = {}
    for _, item in approvals.of(root).find(what):
        row = item.get("row")
        if isinstance(row, int) and not isinstance(row, bool):
            found.setdefault(row, item)
    return found


def approved_breakdowns(root: Path) -> dict[int, str]:
    """Return the rows whose marginal work the user approved, each with the hash of that time.

    The caller compares the hash with the present plan. The newest entry of a row decides,
    and one without a hash withdraws the approval.
    """
    held = _latest_by_row(root, BREAKDOWN_ITEM).items()
    found = {row: str(item["hash"]) for row, item in held if item.get("hash")}
    tasks = _tasks(root)
    if tasks.table:
        # Inside an approved task the agent decides what is marginal, and the acceptance of
        # the task lists it.
        for row in _marginal_rows(root):
            task = tasks.of_row(row)
            if task is not None and tasks.approved(task.number):
                found[row] = str(breakdown_item(root, row)["hash"])
    return found


def _tasks(root: Path) -> Any:
    """Return the tasks of the plan in *root* (``tools/tasks.py``)."""
    import tasks

    return tasks.of(root)


def in_task(root: Path, number: int) -> bool:
    """Return whether row *number* names a task of the plan, so that no person approves it."""
    return _tasks(root).of_row(number) is not None


def approved_rows(root: Path) -> dict[int, str]:
    """Return the rows that the user approved, each with the hash of the text they read."""
    return {row: str(i.get("lock", "")) for row, i in _latest_by_row(root, ROW_ITEM).items()}


def row_cells(root: Path, number: int) -> dict[str, str]:
    """Return the cells of row *number* that an approval of the row covers, by column.

    A plan whose Steps table cannot be read gives no cells, and the registration section of
    the row is then all that the approval covers.
    """
    row = plan_table_row(root, number)
    if row is None:
        return {}
    touches = row.touches  # type: ignore[attr-defined]
    blocked = ", ".join(str(n) for n in row.blocked_by)  # type: ignore[attr-defined]
    cells = {
        "step": row.step,  # type: ignore[attr-defined]
        "done when": row.done_when,  # type: ignore[attr-defined]
        "kind": row.kind,  # type: ignore[attr-defined]
        "importance": row.importance_label,  # type: ignore[attr-defined]
        "tests": row.tests,  # type: ignore[attr-defined]
        "budget": row.budget,  # type: ignore[attr-defined]
        "touches": "not stated" if touches is None else ", ".join(touches),
        "blocked by": getattr(row, "unread_blockers", "") or blocked,
    }
    return {name: " ".join(str(cell).split()) for name, cell in cells.items()}


def changed_cells(approved: object, now: dict[str, str]) -> list[str]:
    """Return the columns in which a row differs from the cells that the user approved.

    A row that became more important than it was approved has not changed, because more
    process is always allowed.
    """
    then = approved if isinstance(approved, dict) else {}
    found = []
    for name in ROW_CELLS:
        before, after = str(then.get(name, "")), now.get(name, "")
        if before == after:
            continue
        ranks = [
            IMPORTANCE_ORDER.index(c) if c in IMPORTANCE_ORDER else -1 for c in (before, after)
        ]
        if name == "importance" and 0 <= ranks[0] <= ranks[1]:
            continue
        found.append(name)
    return found


def row_lock_text(root: Path, number: int) -> str | None:
    """Return the text of row *number* that a record of it would be locked to, or ``None``.

    A setup row is locked to four of its cells, and any other row to its registration section.
    ``None`` means that the row states neither, so no record can be taken from it.
    """
    row = plan_table_row(root, number)
    kind = getattr(row, "kind", "") if row is not None else ""
    if kind == "setup":
        return setup_lock_text(row)
    return plan_row(root, number)


def row_approval_problem(root: Path, number: int, text: str) -> str:
    """Return why the user's approval does not cover row *number* as it now reads, or ``""``.

    The newest approval of the row decides. It covers *text*, which is the registration of
    the row or the cells of a setup row, and the cells of ``ROW_CELLS``. A row that names a
    task needs no approval of its own, because the user approves the task.
    """
    remedy = f"The user reads the row and approves it. {ASK}"
    held = _latest_by_row(root, ROW_ITEM).get(number)
    if plan_gap(root):
        return plan_gap(root)
    if in_task(root, number):
        return ""
    if held is None:
        return (
            f"{approvals.FILE} holds no approval of row {number}, so the user's approval "
            f"of {PLAN_FILE} does not cover that row. The row was added, or it stated no "
            f"registration, after the plan was approved. {remedy}"
        )
    if not lock_holds(root, number, text, str(held.get("lock", ""))):
        return (
            f"row {number} of {PLAN_FILE} has changed since the user approved it, so the "
            f"approval covers other text than the row now states. {remedy}"
        )
    changed = changed_cells(held.get("cells"), row_cells(root, number))
    if changed:
        return (
            f"row {number} of {PLAN_FILE} has changed since the user approved it: the cell(s) "
            f"{', '.join(changed)} of the Steps table read otherwise. {remedy}"
        )
    return ""


def row_item(root: Path, number: int) -> approvals.Item | None:
    """Return the item that approves row *number* as it now reads, or ``None`` without text."""
    text = row_lock_text(root, number)
    if text is None:
        return None
    lock = lock_hash(root, number, text)
    return {"what": ROW_ITEM, "row": number, "lock": lock, "cells": row_cells(root, number)}


def plan_hash(block: str) -> str:
    """Return the hash that locks a record to the plan row that it was written from."""
    lines = [line.rstrip() for line in block.strip().splitlines()]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()[:16]


def plan_parts(block: str) -> dict[str, str]:
    """Return the ``#### <part>`` sections of a plan row, by part."""
    found = {}
    for match in re.finditer(
        rf"^{re.escape(PLAN_PART)}(.+?)[ \t]*\n(.*?)(?=^{re.escape(PLAN_PART)}|\Z)",
        block,
        flags=re.MULTILINE | re.DOTALL,
    ):
        found[match.group(1).strip()] = match.group(2).strip()
    return found


def content(text: str) -> str:
    """Return *text* without HTML comments and surrounding blank space.

    An empty section of the fixed format still holds the comment that says what belongs
    there, so anything that reads a record for a person strips the comments through this.
    """
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).strip()


_content = content  # the name used inside this module before it was needed outside it


@dataclass(frozen=True)
class StepRecord:
    """One step record, parsed from its Markdown text. Parsing never raises.

    ``StepRecords.all`` also states what the approvals file does not hold for the record. A
    record that is built from text alone lacks nothing, so its lines are taken as written;
    the guard and the comparison with a commit read a record in that way.
    """

    name: str
    text: str
    # ``approval`` when no entry backs the line `Status: approved`, and ``acceptance`` when
    # none backs the line `Plan reviewed by`.
    lacks: frozenset[str] = frozenset()
    # How many answers on the end goal the record held when the user last agreed that its
    # branch leads to the goal again, or 0 when the user never did.
    reversal: int = 0
    # The task of the row, once the user has approved that task, or 0. Inside it no person
    # accepts the record, so a result that waits holds up nothing (5.8).
    task: int = 0
    # Whether an agent dropped the row of this record inside its task.
    dropped: bool = False

    @classmethod
    def read(cls, path: Path) -> StepRecord:
        """Return the record in *path*."""
        return cls(path.name, path.read_text(errors="replace"))

    @property
    def number(self) -> int:
        """Return the step number that the file name states, or -1 when it states none."""
        match = FILE_NAME.match(self.name)
        return int(match.group(1)) if match else -1

    @property
    def head(self) -> str:
        """Return the text before the first section."""
        return re.split(r"^## ", self.text, maxsplit=1, flags=re.MULTILINE)[0]

    def headings(self) -> list[str]:
        """Return the section headings in the order in which they appear."""
        return re.findall(r"^## (.+?)\s*$", self.text, flags=re.MULTILINE)

    def field(self, label: str) -> str:
        """Return the value of a header line, or ``""`` when it is absent or unset."""
        match = re.search(rf"^{re.escape(label)}:[ \t]*(.*)$", self.head, flags=re.MULTILINE)
        value = match.group(1).strip() if match else ""
        return "" if value == UNSET else value

    def section(self, heading: str) -> str:
        """Return the text of one section, without its heading."""
        pattern = rf"^## {re.escape(heading)}[ \t]*\n(.*?)(?=^## |\Z)"
        match = re.search(pattern, self.text, flags=re.MULTILINE | re.DOTALL)
        return match.group(1) if match else ""

    def part(self, heading: str) -> str:
        """Return the content of one part of the registration."""
        pattern = rf"^### {re.escape(heading)}[ \t]*\n(.*?)(?=^### |\Z)"
        match = re.search(pattern, self.section("Registration"), flags=re.MULTILINE | re.DOTALL)
        return _content(match.group(1)) if match else ""

    @property
    def kind(self) -> str:
        """Return the kind of the row that this record belongs to, ``reportable`` by default."""
        return self.field("Kind").lower() or DEFAULT_KIND

    @property
    def plan_lock(self) -> tuple[int, str] | None:
        """Return the plan row and its hash when an approved plan row locked this record."""
        found = PLAN_LOCK.search(self.section("Registration"))
        return (int(found.group(1)), found.group(2)) if found else None

    def plan_lock_holds(self, root: Path) -> bool:
        """Return whether this record's plan lock still matches the row that it cites."""
        lock = self.plan_lock
        if lock is None:
            return False
        if self.kind == "setup":
            row = plan_table_row(root, lock[0])
            return row is not None and lock_holds(root, lock[0], setup_lock_text(row), lock[1])
        block = plan_row(root, lock[0])
        return block is not None and lock_holds(root, lock[0], block, lock[1])

    @property
    def running(self) -> bool:
        """Return whether the row of this record is in work: approved, without a full analysis."""
        return self.state in IN_WORK

    @property
    def holds_up_work(self) -> bool:
        """Return whether this record holds up other work (5.8).

        A record in work does, and so does one whose ``contradicted`` or ``undecided`` result
        waits for a person. A record waiting only for a person to accept a ``confirmed``
        result does not. In a plan without a Touches column every such record holds up the
        next step; in a plan with one, a waiting result holds up only the rows that list its
        row under Blocked by (``Parallel``).
        """
        if self.state in IN_WORK:
            return True
        waits = self.state == "awaiting acceptance" and self.verdict != "confirmed"
        return waits and not self.task

    @property
    def states_approval(self) -> bool:
        """Return whether the record states ``Status: approved``, whoever wrote the line."""
        return self.field("Status").lower().startswith("approved")

    @property
    def approved(self) -> bool:
        """Return whether the user approved the registration, as the approvals file holds it."""
        return self.states_approval and "approval" not in self.lacks

    @property
    def accepted(self) -> bool:
        """Return whether the user accepted the analysis, as the approvals file holds it."""
        return bool(self.field("Plan reviewed by")) and "acceptance" not in self.lacks

    @property
    def verdict(self) -> str:
        """Return the verdict of the analysis, or ``""`` when it is not one of the three."""
        match = re.search(r"^Verdict:[ \t]*(\S+)", self.section("Analysis"), flags=re.MULTILINE)
        word = match.group(1).lower() if match else ""
        return word if word in VERDICTS else ""

    @property
    def reaches_goal(self) -> str:
        """Return ``"yes"`` or ``"no"``, or ``""`` when neither the analysis nor an amendment says.

        The analysis gives the first answer. A dated entry under Amendments may change it when
        a later result shows that the branch no longer leads to the end goal, and the last
        answer counts. Once the user has accepted the record, an entry that turns a "no" back
        into "yes" counts only when the user agreed to it (``tools/approve.py``), because a
        dead end holds up the rows that wait for it, and one line would release them.
        """
        return self._reaches_goal()[0]

    @property
    def reaches_goal_reason(self) -> str:
        """Return the reason written after the answer on the same line, or ``""``."""
        return self._reaches_goal()[1]

    def _reaches_goal(self) -> tuple[str, str]:
        text = f"{self.section('Analysis')}\n{self.section('Amendments')}"
        found = REACHES_GOAL.findall(re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL))
        answers = [(answer.lower(), reason.strip()) for answer, reason in found]
        if not answers:
            return "", ""
        refused = [at for at, (answer, _) in enumerate(answers) if answer == "no"]
        turned_back = bool(refused) and answers[-1][0] == "yes"
        if turned_back and self.field("Plan reviewed by") and self.reversal < refused[-1] + 2:
            return answers[refused[-1]]
        return answers[-1]

    def goal_answers(self) -> int:
        """Return how many answers on the end goal the analysis and the amendments hold."""
        text = f"{self.section('Analysis')}\n{self.section('Amendments')}"
        return len(REACHES_GOAL.findall(re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)))

    def person_fields(self) -> tuple[str, ...]:
        """Return the values of the four lines that only a person sets, as the record has them."""
        status = "approved" if self.states_approval else "draft"
        return (status, *(self.field(label) for label in PERSON_FIELDS[1:]))

    def registration_hash(self) -> str:
        """Return the hash that locks the title and the registration."""
        title = self.text.split("\n", 1)[0].strip()
        kind = [f"Kind: {self.field('Kind')}"] if self.field("Kind") else []
        lines = [line.rstrip() for line in self.section("Registration").strip().splitlines()]
        return hashlib.sha256("\n".join([title, *kind, *lines]).encode()).hexdigest()[:16]

    def before_amendments(self) -> str:
        """Return the text that a closed record does not change."""
        return re.split(r"^## Amendments", self.text, maxsplit=1, flags=re.MULTILINE)[0]

    def closed_hash(self) -> str:
        """Return the hash of what an acceptance covers: the record above Amendments.

        The name of the person who accepts is left out, because it is written after the hash
        is recorded.
        """
        shown = self.with_field("Plan reviewed by", UNSET).before_amendments()
        lines = [line.rstrip() for line in shown.strip().splitlines()]
        return hashlib.sha256("\n".join(lines).encode()).hexdigest()[:16]

    def registration_parts(self) -> dict[str, str]:
        """Return every part of the registration by its heading, as the record states it."""
        found = re.findall(r"^### (.+?)[ \t]*$", self.section("Registration"), flags=re.MULTILINE)
        return {heading: _plain(self.part(heading)) for heading in found}

    def unfinished_parts(self) -> list[str]:
        """Return the parts of the registration that are empty or hold a ``TODO`` placeholder."""
        parts = SETUP_PARTS if self.kind == "setup" else PARTS
        return [p for p in parts if not self.part(p) or PLACEHOLDER.search(self.part(p))]

    @property
    def state(self) -> str:
        """Return the state: draft, open, awaiting analysis, awaiting acceptance or closed."""
        if not self.approved:
            return "draft"
        if self.dropped:
            return "closed"
        if self.kind == "setup":
            return "closed" if self.field(DONE) else "open"
        if self.accepted:
            return "closed"
        if not _content(self.section("Result")):
            return "open"
        if self.verdict and _content(self.section("Consequence for the plan")):
            return "awaiting acceptance"
        return "awaiting analysis"

    def problems(self) -> list[str]:
        """Return every way in which this record breaks the format or its own lock."""
        found = []
        if self.number < 0:
            found.append("the file name is not `<two digits>-<lowercase-name>.md`")
        if not re.match(r"^# Step \d+: \S", self.text):
            found.append("the first line is not `# Step <number>: <one sentence>`")
        if self.headings() != list(SECTIONS):
            found.append("the sections are not exactly, in order: " + ", ".join(SECTIONS))
        if self.kind not in KINDS:
            found.append(f"its kind '{self.kind}' is not one of {', '.join(KINDS)}")
        if self.kind == "setup":
            found += self._setup_problems()
        elif self.field(DONE):
            found.append("only a setup record has a Done line; this one is closed by acceptance")
        if "approval" in self.lacks:
            if self.field("Registered") not in ("", self.registration_hash()):
                found.append(
                    "the registration differs from the one that its line `Registered` names "
                    f"(recorded {self.field('Registered')}, present {self.registration_hash()})"
                )
            found.append(
                f"it states an approval that {approvals.FILE} does not hold, so it counts as a "
                "draft. Inside a task that the user approved, the tool locks it with "
                f"`python3 tools/step_record.py register {self.number}`. Otherwise the user "
                "approves it: `python3 tools/approve.py` lists what waits for them"
            )
        elif self.approved:
            if self.unfinished_parts():
                found.append("approved with an unfinished registration")
            if self.kind != "setup" and not BUDGET_ROW.search(self.part("Discretion")):
                found.append(
                    "the Discretion part holds no budget row, so the step has no bound "
                    "(sequencing.md 5.10)"
                )
            if self.field("Registered") != self.registration_hash():
                found.append(
                    "the registration differs from the one that was approved "
                    f"(recorded {self.field('Registered') or 'nothing'}, "
                    f"present {self.registration_hash()})"
                )
        else:
            later = ("Result", "Consequence for the plan")
            if any(_content(self.section(s)) for s in later) or self.verdict:
                found.append("holds a result or an analysis, and the registration is not approved")
            if any(self.field(label) for label in PERSON_FIELDS[1:]):
                found.append("a draft holds an approval, a hash or a plan review")
        analysed = self.verdict and _content(self.section("Consequence for the plan"))
        if self.field("Plan reviewed by") and self.approved and not analysed:
            found.append("closed without a verdict and a consequence for the plan")
        if "acceptance" in self.lacks and self.approved:
            found.append(
                f"it states an acceptance that {approvals.FILE} does not hold for the record "
                "as it now reads, so it still awaits acceptance. `python3 tools/approve.py` "
                "lists it for the user"
            )
        return found

    def _setup_problems(self) -> list[str]:
        """Return the ways in which a setup record breaks its short format."""
        found = []
        if self.verdict:
            found.append("a setup record states no verdict; its done-condition is its result")
        if self.field("Plan reviewed by"):
            found.append("a setup record is closed with `done`, not accepted")
        if self.field(DONE) and not self.holds_output():
            found.append(
                "it is done, and its Result holds no fenced code block with the output of the "
                "done-condition command"
            )
        return found

    def holds_output(self) -> bool:
        """Return whether the Result holds a fenced code block, as the output of a command."""
        return bool(OUTPUT_BLOCK.search(_content(self.section("Result"))))

    def with_field(self, label: str, value: str) -> StepRecord:
        """Return a copy in which one header line holds *value*."""
        pattern = rf"^{re.escape(label)}:.*$"
        head = re.sub(pattern, f"{label}: {value}", self.head, count=1, flags=re.MULTILINE)
        return replace(self, text=head + self.text[len(self.head) :])


def _plain(text: str) -> str:
    """Return *text* without comments and without blank space at the end of its lines."""
    return "\n".join(line.rstrip() for line in _content(text).splitlines())


def registration_of_row(root: Path, number: int, kind: str, lock: str) -> dict[str, str] | None:
    """Return the registration that a record of plan row *number* states, by part, or ``None``.

    A record that is taken from the plan states what its row states and nothing else. *lock*
    is the hash that the record cites, which stands at the end of its first or its last part.
    """
    stamp = f"Locked to plan row {number}, {lock}."
    if kind == "setup":
        row = plan_table_row(root, number)
        if row is None:
            return None
        budget = row.budget.strip() or "none"  # type: ignore[attr-defined]
        done_when = row.done_when.strip()  # type: ignore[attr-defined]
        return {"Done when": _plain(done_when), "Budget": _plain(f"{budget}\n\n{stamp}")}
    block = plan_row(root, number)
    parts = plan_parts(block) if block else {}
    if any(not parts.get(part) for part in PARTS):
        return None
    found = {part: parts[part] for part in PARTS}
    found[PARTS[0]] += f"\n\n{stamp}"
    return {part: _plain(body) for part, body in found.items()}


class Backing:
    """What the approvals file holds for the step records of one repository."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.held = approvals.of(root)
        self.tasks = _tasks(root)

    def from_plan(self, record: StepRecord) -> bool:
        """Return whether *record* is the registration of a plan row that the user approved.

        Three things hold then: the hash that the record cites is that of the text of the row
        as it now reads, the registration states what the row states and nothing else, and an
        entry of the user approves the row with that text. The importance of the row is left out
        here, because it decides the review of the work and not what the work is measured
        against: a row that was lowered since keeps its record, and loses the approval of the
        row, which ``row_approval_problem`` and the form of the review read.
        """
        lock = record.plan_lock
        text = row_lock_text(self.root, lock[0]) if lock is not None else None
        if lock is None or text is None:
            return False
        hashes = {plan_hash(text), plan_hash(text + MARGINAL_LOCK)}
        stated = registration_of_row(self.root, lock[0], record.kind, lock[1])
        if lock[1] not in hashes or record.registration_parts() != stated:
            return False
        return any(item.get("lock") in hashes for _, item in self.held.find(ROW_ITEM, row=lock[0]))

    def approved(self, record: StepRecord) -> bool:
        """Return whether the registration of *record* is locked.

        Either an entry of the user approves it, or the tool locked it inside a task that the
        user approved (``tools/tasks.py``).
        """
        registered = record.field("Registered")
        mine = self.held.latest(RECORD_ITEM, row=record.number, registered=registered)
        return mine is not None or self.from_plan(record) or self.tasks.registered(record)

    def accepted(self, record: StepRecord) -> bool:
        """Return whether an entry of the user accepts *record* as it reads above Amendments.

        The entry accepts the record itself, or the task of its row with this record in it.
        """
        closed = record.closed_hash()
        if self.held.latest(ACCEPTANCE_ITEM, row=record.number, closed=closed) is not None:
            return True
        for _, item in self.held.find(TASK_ACCEPTANCE_ITEM):
            rows = item.get("rows")
            mine = rows.get(str(record.number)) if isinstance(rows, dict) else None
            if isinstance(mine, dict) and mine.get("closed") == closed:
                return True
        return False

    def reversal(self, record: StepRecord) -> int:
        """Return how many goal answers the record held when the user last agreed to a "yes"."""
        agreed = self.held.find(REACHES_ITEM, row=record.number, answer="yes")
        counts = [item.get("answers") for _, item in agreed]
        return max((n for n in counts if isinstance(n, int)), default=0)

    def of(self, record: StepRecord) -> StepRecord:
        """Return *record* with what the approvals file does not hold for it."""
        lacks = set()
        if record.states_approval and not self.approved(record):
            lacks.add("approval")
        if record.field("Plan reviewed by") and not self.accepted(record):
            lacks.add("acceptance")
        task = self.tasks.task_of_record(record.number) if self.tasks.table else 0
        return replace(
            record,
            lacks=frozenset(lacks),
            reversal=self.reversal(record),
            task=task,
            dropped=bool(task) and self.tasks.dropped(record.number) is not None,
        )


def locked_change(before: StepRecord, after: StepRecord | None) -> str | None:
    """Return the reason why *after* breaks a lock that *before* holds, or ``None``."""
    if not before.approved:
        return None
    if after is None:
        return "an approved record was deleted"
    if before.registration_hash() != after.registration_hash() or not after.approved:
        return (
            "the registration of an approved record changed. The expectation stays as it "
            "was written; a correction is a dated entry under Amendments"
        )
    if before.state == "closed" and before.before_amendments() != after.before_amendments():
        return "a closed record changed above Amendments"
    held = before.section("Amendments").rstrip()
    if before.state == "closed" and not after.section("Amendments").startswith(held):
        return (
            "an entry under Amendments of a closed record was changed or removed. A later "
            "finding is a new dated entry below the ones that stand there"
        )
    return None


def agent_change(
    before: StepRecord | None, after: StepRecord, root: Path | None = None
) -> str | None:
    """Return the reason why an agent may not turn *before* into *after*, or ``None``.

    .. note::
       A new record that an approved plan row locks is the one approval that an agent may
       write, because the user approved that row before the work
       (sequencing.md 5.8). It is allowed only when *root* is given, the row's hash still
       matches the plan, the registration states what the row states, and the approvals
       file holds the user's approval of that text (``Backing.from_plan``).
    """
    if after.field(DONE) != (before.field(DONE) if before else ""):
        return (
            "the line Done of a setup record is set by `python3 tools/step_record.py done "
            "<row>`, which checks that the Result holds the output of the done-condition"
        )
    held = before.person_fields() if before else ("draft", "", "", "")
    if after.person_fields() != held:
        if before is None and root is not None and Backing(root).from_plan(after):
            return None
        return (
            "the lines " + ", ".join(PERSON_FIELDS) + " are set by the tools: when the user "
            "approves (`python3 tools/approve.py`), when a registration is locked inside an "
            "approved task (`step_record.py register <row>`), or by an approved plan row "
            "through `step_record.py new <row> <name> --from-plan`"
        )
    return locked_change(before, after) if before else None


class StepRecords:
    """The step records of one repository."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.folder = root / FOLDER

    def all(self) -> list[StepRecord]:
        """Return every record, ordered by file name. ``README.md`` is not a record."""
        if not self.folder.is_dir():
            return []
        paths = sorted(p for p in self.folder.glob("*.md") if p.name != "README.md")
        backing = Backing(self.root)
        return [backing.of(StepRecord.read(p)) for p in paths]

    def in_work(self) -> list[StepRecord]:
        """Return the records that hold up other work (5.8): in work, or a result to read."""
        return [r for r in self.all() if r.holds_up_work]

    @cached_property
    def worktrees(self) -> list[Path]:
        """The other worktrees of this repository, or none when git cannot list them.

        One object is one reading of the repository, so it asks git once, and not again for
        each row of the plan. The records inside the worktrees are read each time.
        """
        try:
            done = subprocess.run(
                ["git", "worktree", "list", "--porcelain"],
                cwd=self.root,
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return []
        if done.returncode != 0:
            return []
        here = self.root.resolve()
        found = []
        for line in done.stdout.splitlines():
            if line.startswith("worktree "):
                path = Path(line[len("worktree ") :]).resolve()
                if path != here and (path / FOLDER).is_dir():
                    found.append(path)
        return found

    def running(self, everywhere: bool = False) -> list[tuple[StepRecord, str]]:
        """Return each record in work with where it is: ``here`` or the path of a worktree.

        With *everywhere*, the records of every other worktree of the repository count too,
        because a parallel row works in a worktree of its own (5.1) and its record is not in
        this checkout until its branch is merged. Of two copies of one record, the one whose
        state is furthest on counts, because a record only moves on.
        """
        places: list[tuple[str, list[StepRecord]]] = [("here", self.all())]
        if everywhere:
            places += [(str(path), StepRecords(path).all()) for path in self.worktrees]
        latest: dict[str, tuple[StepRecord, str]] = {}
        for where, found in places:
            for record in found:
                held = latest.get(record.name)
                if held is None or _order(record) > _order(held[0]):
                    latest[record.name] = (record, where)
        return sorted(
            (pair for pair in latest.values() if pair[0].running), key=lambda p: p[0].name
        )

    def find(self, number: int) -> StepRecord:
        """Return the record of step *number*.

        Raises
        ------
        LookupError
            No record, or more than one record, has that number.
        """
        hits = [r for r in self.all() if r.number == number]
        if len(hits) != 1:
            raise LookupError(f"{len(hits)} records in {FOLDER}/ have the number {number:02d}")
        return hits[0]

    def write(self, record: StepRecord) -> None:
        """Write *record* to its file."""
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / record.name).write_text(record.text)

    def problems(self) -> list[str]:
        """Return the problems of every record, and of the set as a whole."""
        records = self.all()
        found = [f"{FOLDER}/{r.name}: {p}" for r in records for p in r.problems()]
        numbers = [r.number for r in records if r.number >= 0]
        for number in sorted({n for n in numbers if numbers.count(n) > 1}):
            found.append(f"{FOLDER}/: more than one record has the number {number:02d}")
        for record in records:
            if record.plan_lock and not record.plan_lock_holds(self.root):
                row = record.plan_lock[0]
                found.append(
                    f"{FOLDER}/{record.name}: it was locked by row {row} of {PLAN_FILE}, and "
                    "that row has changed. The expectation stays as it was approved; a "
                    "correction is a dated entry under Amendments"
                )
            elif record.plan_lock and record.approved and record.state != "closed":
                row = record.plan_lock[0]
                gap = row_approval_problem(self.root, row, row_lock_text(self.root, row) or "")
                if gap:
                    found.append(f"{FOLDER}/{record.name}: its row is in work, and {gap}")
        found += Parallel(self).problems()
        return found


def _order(record: StepRecord) -> int:
    """Return how far on the state of *record* is, so that the later of two copies wins."""
    state = record.state
    return STATE_ORDER.index(state) if state in STATE_ORDER else -1


def stated_cap(root: Path) -> int | None:
    """Return the cap that the line of ``docs/plan/README.md`` states, or ``None``."""
    path = root / CAP_FILE
    if not path.is_file():
        return None
    found = CAP_LINE.search(path.read_text(encoding="utf-8", errors="replace"))
    return int(found.group(1)) if found and int(found.group(1)) > 0 else None


def approved_cap(root: Path) -> int:
    """Return the cap that the user last approved, or one row when they approved none."""
    held = approvals.of(root).latest(SETTING_ITEM, name=ROWS_IN_WORK)
    value = held.get("value") if held else None
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 1


def rows_cap(root: Path) -> int | None:
    """Return how many rows may be in work at once, or ``None`` when the plan states no cap.

    The line of ``docs/plan/README.md`` states the cap, and it counts up to the number that
    the user approved. The approval of the plan covers the line as it reads then.
    """
    stated = stated_cap(root)
    return None if stated is None else min(stated, approved_cap(root))


def cap_gap(root: Path) -> str:
    """Return what to say when the line states a higher cap than the user approved, or ``""``."""
    stated = stated_cap(root)
    if stated is None or stated <= approved_cap(root):
        return ""
    return (
        f"; its line states {stated}, and the user's approval covers "
        f"{approved_cap(root)}. `python3 tools/approve.py` lists the line for the user"
    )


class Parallel:
    """Whether a row may start beside the rows already in work (sequencing.md 5.1, 5.8).

    A plan whose Steps table has no Touches column keeps one step at a time: no record may
    start while another holds up work. In a plan with the column, a row may start when it
    is ready (every row in its Blocked by is settled), when fewer rows than the cap of
    ``docs/plan/README.md`` are in work, and when its Touches cell shares no folder with
    that of any row in work. A missing cap line allows one row. A ``contradicted`` or
    ``undecided`` result then holds up only the rows that wait for it, through readiness.
    """

    def __init__(self, records: StepRecords) -> None:
        self.records = records
        self.table = None
        try:
            import plan_steps
        except ImportError:
            return
        table = plan_steps.StepsTable.load(records.root)
        table.attach(records.all())
        self.table = table
        self.shared = plan_steps.shared_folders

    @property
    def enabled(self) -> bool:
        """Return whether the plan allows rows in parallel, through its Touches column."""
        return self.table is not None and self.table.touches_column

    @property
    def cap(self) -> int:
        """Return the number of rows that may be in work at once; one without the column."""
        return (rows_cap(self.records.root) or 1) if self.enabled else 1

    def _row(self, number: int) -> object | None:
        table = self.table
        return None if table is None else table.rows.get(number) or table.counted.get(number)

    def ticket_gaps(self, number: int) -> list[str]:
        """Return why the tickets of row *number* in the plan cannot be read, or none (5.12)."""
        return [] if self.table is None else self.table.breakdown.gaps(number)

    def reasons(self, number: int) -> list[str]:
        """Return each reason why row *number* may not start now, or none when it may."""
        if gap := importance_problem(self._row(number)):
            return [gap]
        if gaps := self.ticket_gaps(number):
            return gaps
        if not self.enabled:
            return [f"{r.name} is {r.state}" for r in self.records.in_work() if r.number != number]
        row = self._row(number)
        if row is None:
            return [
                f"row {number} is not a row of the Steps table, so neither the rows it waits "
                "for nor the folders it changes are known"
            ]
        found = []
        rows = self.table.rows  # type: ignore[union-attr]
        unread = getattr(row, "unread_blockers", "")
        if unread:
            found.append(
                f"row {number} states '{unread}' under Blocked by, which is not a list of row "
                "numbers, so the rows that it waits for are not known. A planning session "
                "corrects the cell"
            )
        for blocker in row.waits_for(rows):  # type: ignore[attr-defined]
            label = rows[blocker].label if blocker in rows else f"row {blocker} is not in the plan"
            found.append(f"row {number} waits for row {blocker} ({label})")
        others = [(r, w) for r, w in self.records.running(everywhere=True) if r.number != number]
        if len(others) >= self.cap:
            listed = ", ".join(f"{r.name} ({_place(w)})" for r, w in others)
            unstated = "; it states no line 'Rows in work at once: <n>', so one row runs at a time"
            found.append(
                f"{len(others)} row(s) are in work ({listed}), and {CAP_FILE} allows "
                f"{self.cap} at once"
                + ("" if rows_cap(self.records.root) else unstated)
                + cap_gap(self.records.root)
            )
        for record, where in others:
            other = self._row(record.number)
            touches = other.touches if other is not None else None  # type: ignore[attr-defined]
            shared = self.shared(row.touches, touches)  # type: ignore[attr-defined]
            if shared:
                found.append(
                    f"row {number} and row {record.number} ({record.name}, {_place(where)}) "
                    f"both change {', '.join(shared)}"
                )
        return found

    def problems(self) -> list[str]:
        """Return why the records in work in this checkout break the cap or overlap."""
        if not self.enabled:
            held = [r.name for r in self.records.in_work()]
            if len(held) <= 1:
                return []
            return [
                f"{FOLDER}/: {len(held)} records hold up the next step ({', '.join(held)}). "
                "One step is in work at a time, because the plan has no Touches column"
            ]
        running = [r for r, _ in self.records.running()]
        found = []
        if len(running) > self.cap:
            found.append(
                f"{FOLDER}/: {len(running)} records are in work "
                f"({', '.join(r.name for r in running)}), and {CAP_FILE} allows {self.cap}"
            )
        for index, first in enumerate(running):
            for second in running[index + 1 :]:
                one, two = self._row(first.number), self._row(second.number)
                shared = self.shared(
                    one.touches if one is not None else None,  # type: ignore[attr-defined]
                    two.touches if two is not None else None,  # type: ignore[attr-defined]
                )
                if shared:
                    found.append(
                        f"{FOLDER}/: {first.name} and {second.name} are in work at once and "
                        f"their rows both change {', '.join(shared)}"
                    )
        return found


def importance_problem(row: object | None) -> str:
    """Return why the importance that a plan row states cannot hold, or ``""``."""
    return "" if row is None else row.importance_problem  # type: ignore[attr-defined]


def _place(where: str) -> str:
    """Return where a record in work is, in words."""
    return "in this checkout" if where == "here" else f"in the worktree {where}"


class History:
    """Reads earlier versions of the step records from git."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def _git(self, *args: str) -> str | None:
        done = subprocess.run(
            ["git", *args], cwd=self.root, capture_output=True, text=True, check=False
        )
        return done.stdout if done.returncode == 0 else None

    def merge_base(self, ref: str) -> str | None:
        """Return the commit that *ref* and ``HEAD`` share, or ``None``."""
        out = self._git("merge-base", ref, "HEAD")
        return out.strip() if out else None

    def has_commit(self) -> bool:
        """Return whether the repository has a first commit."""
        return self._git("rev-parse", "--verify", "-q", "HEAD") is not None

    def records_at(self, ref: str) -> list[StepRecord] | None:
        """Return the records at *ref*, or ``None`` when git cannot list them."""
        listing = self._git("ls-tree", "-r", "--name-only", ref, "--", FOLDER)
        if listing is None:
            return None
        records = []
        for path in listing.splitlines():
            name = Path(path).name
            text = self._git("show", f"{ref}:{path}")
            if name != "README.md" and name.endswith(".md") and text is not None:
                records.append(StepRecord(name, text))
        return records

    def record_at(self, ref: str, name: str) -> StepRecord | None:
        """Return one record at *ref*. The empty ref is the index."""
        text = self._git("show", f"{ref}:{FOLDER}/{name}")
        return None if text is None else StepRecord(name, text)


def _from_plan(
    records: StepRecords, number: int, file_name: str, title: str, kind: str = ""
) -> str | None:
    """Return the text of a record that row *number* of the approved plan locks, or ``None``.

    The reason is printed when the row cannot lock a record.
    """
    block = plan_row(records.root, number)
    if block is not None and plan_gap(records.root):
        print(f"FAIL {plan_gap(records.root)}")
        return None
    if block is None or not plan_approved(records.root):
        print(
            f"FAIL {PLAN_FILE} holds no approved '### Row {number}'. A plan row locks a "
            "registration only while the plan states 'Status: approved', the user gave that "
            f"approval ({approvals.FILE}), and the plan holds that row"
        )
        return None
    parts = plan_parts(block)
    missing = [p for p in PARTS if not parts.get(p)]
    if missing:
        print(
            f"FAIL row {number} of {PLAN_FILE} states no {', '.join(missing)}. A row locks a "
            f"registration only when it holds all five parts as '{PLAN_PART}<part>' sections"
        )
        return None
    if gap := row_approval_problem(records.root, number, block):
        print(f"FAIL {gap}.")
        return None

    text = FORMAT.format(number=number, title=title)
    if kind:
        text = text.replace("\nStatus: ", f"\nKind: {kind}\nStatus: ", 1)
    for part in PARTS:
        head = f"### {part}\n\n"
        start = text.index(head) + len(head)
        end = text.index("\n### ", start) if part != PARTS[-1] else text.index("\n## Result")
        body = parts[part]
        if part == PARTS[0]:
            body += f"\n\nLocked to plan row {number}, {lock_hash(records.root, number, block)}."
        text = text[:start] + body + "\n" + text[end:]
    locked = StepRecord(file_name, text)
    return (
        locked.with_field("Status", "approved")
        .with_field("Approved by", f"the approved plan, {date.today().isoformat()}")
        .with_field("Registered", locked.registration_hash())
        .text
    )


def _setup_from_plan(root: Path, number: int, file_name: str, row: object) -> str | None:
    """Return the text of the short record that a setup row of the approved plan locks.

    The reason is printed when the row cannot lock a record.
    """
    done_when = row.done_when.strip()  # type: ignore[attr-defined]
    if not plan_approved(root):
        gap = plan_gap(root)
        print(f"FAIL {gap or f'{PLAN_FILE} is not approved'}, so its setup rows cannot start")
        return None
    if not done_when or done_when.lower() in ("not-verified", "`not-verified`", "—"):
        print(
            f"FAIL row {number} of {PLAN_FILE} states no done-condition. A setup row is closed "
            "by its done-condition, so a planning session writes it first"
        )
        return None
    if gap := row_approval_problem(root, number, setup_lock_text(row)):
        print(f"FAIL {gap}.")
        return None
    text = SETUP_FORMAT.format(
        number=number,
        title=row.step.strip(),  # type: ignore[attr-defined]
        done_when=done_when,
        budget=row.budget.strip() or "none",  # type: ignore[attr-defined]
        lock=lock_hash(root, number, setup_lock_text(row)),
    )
    locked = StepRecord(file_name, text)
    return (
        locked.with_field("Status", "approved")
        .with_field("Approved by", f"the approved plan, {date.today().isoformat()}")
        .with_field("Registered", locked.registration_hash())
        .text
    )


def _in_task(record: StepRecord, task: object) -> StepRecord:
    """Return *record* with the line that names the task whose approval covers it."""
    if task is None:
        return record
    by = f"task {task.number} of the approved plan, {date.today().isoformat()}"  # type: ignore[attr-defined]
    return record.with_field("Approved by", by)


def cmd_new(
    records: StepRecords, number: int, name: str, title: str | None, from_plan: bool
) -> int:
    """Create one record, either empty or locked by the plan row that it belongs to."""
    file_name = f"{number:02d}-{name}.md"
    if not FILE_NAME.match(file_name):
        print("FAIL the name is lowercase letters, digits and hyphens")
        return 1
    if any(r.number == number for r in records.all()):
        print(f"FAIL a record with the number {number:02d} exists in {FOLDER}/")
        return 1
    if not from_plan:
        if not title or not title.strip():
            print("FAIL --title states the step in one sentence, or --from-plan takes it")
            return 1
        records.write(StepRecord(file_name, FORMAT.format(number=number, title=title.strip())))
        print(f"{FOLDER}/{file_name} was created. Its registration is written before the work.")
        return 0

    row = plan_table_row(records.root, number)
    if gap := importance_problem(row):
        print(f"FAIL {gap} (change-scope.md 3.2). A planning session corrects the row")
        return 1
    parallel = Parallel(records)
    held = parallel.reasons(number)
    if held and not parallel.enabled and not parallel.ticket_gaps(number):
        print("FAIL a record is in work, and one step runs at a time:\n  " + "\n  ".join(held))
        return 1
    if held:
        print(f"FAIL row {number} cannot start now:\n  " + "\n  ".join(held))
        return 1
    tasks = _tasks(records.root)
    task = tasks.of_row(number)
    if task is not None and (closed := tasks.closed_reason(task.number)):
        print(f"FAIL row {number} cannot start now: {closed}.")
        return 1
    kind = row.kind if row is not None else ""  # type: ignore[attr-defined]
    if kind == "setup":
        text = _setup_from_plan(records.root, number, file_name, row)
        if text is None:
            return 1
        made = _in_task(StepRecord(file_name, text), task)
        records.write(made)
        if task is not None:
            tasks.register(made)
        print(
            f"{FOLDER}/{file_name} was created from setup row {number} of {PLAN_FILE}. The work "
            "may start. When the done-condition passes, put its output in the Result and run "
            f"`python3 tools/step_record.py done {number}`."
        )
        return 0
    block = plan_row(records.root, number)
    if title is None and block:
        first = block.splitlines()[0]
        title = re.sub(r"^### Row \d+\s*[-\u2014:]*\s*", "", first).strip()
    text = _from_plan(records, number, file_name, (title or f"row {number}").strip(), kind)
    if text is None:
        return 1
    made = _in_task(StepRecord(file_name, text), task)
    records.write(made)
    if task is not None:
        tasks.register(made)
    locked_by = (
        f"the tool inside task {task.number}, which the user approved"
        if task is not None
        else "the user's approval of that row"
    )
    print(
        f"{FOLDER}/{file_name} was created from row {number} of {PLAN_FILE} and is locked by "
        f"{locked_by}. The work may start; no further approval is needed."
    )
    return 0


def cmd_status(records: StepRecords) -> int:
    """Print every record with its state."""
    found = records.all()
    print(f"{len(found)} step records in {FOLDER}/")
    for record in found:
        verdict = f"  verdict: {record.verdict}" if record.verdict else ""
        kind = "  (setup)" if record.kind == "setup" else ""
        print(f"  {record.number:02d}  {record.state:<20}{record.name}{verdict}{kind}")
    in_work = records.running()
    held = [r for r in records.in_work() if not r.running]
    if in_work:
        print("In work: " + ", ".join(r.name for r, _ in in_work))
    else:
        print("No record is approved and open, so the step gate denies edits in the code folders.")
    if held:
        print("A result to read first: " + ", ".join(f"{r.name} ({r.verdict})" for r in held))
    return 0


def cmd_ready(records: StepRecords) -> int:
    """Print the rows in work everywhere, and the ready rows that may start beside them."""
    parallel = Parallel(records)
    table = parallel.table
    running = records.running(everywhere=True)
    if not parallel.enabled:
        print("The plan has no Touches column, so one row is in work at a time.")
    print(f"Rows in work: {len(running)} of at most {parallel.cap}.")
    for record, where in running:
        print(f"  {record.name} is {record.state}, {_place(where)}")
    rows = table.ready_rows() if table is not None else []
    if not rows:
        print("No row is ready: each open row waits for a row that is not settled.")
        return 0
    print("Ready rows, in plan order:")
    for row in rows:
        reasons = parallel.reasons(row.number)
        touches = row.touches
        where = "folders not stated" if touches is None else ", ".join(touches) or "no folder"
        verdict = "may start now" if not reasons else "waits: " + "; ".join(reasons)
        print(f"  row {row.number} ({where}): {verdict}")
    print(
        "Start one row at a time, each in its own worktree, and run this again after each "
        "`new --from-plan`, because a started row changes what the others may do."
    )
    return 0


class _Accepted(StepRecords):
    """The records of a repository as they would be once a person accepted one of them."""

    def __init__(self, root: Path, number: int) -> None:
        super().__init__(root)
        self.number = number

    def all(self) -> list[StepRecord]:
        """Return every record, with the one of :attr:`number` accepted."""
        return [
            record.with_field("Plan reviewed by", "a person")
            if record.number == self.number
            else record
            for record in super().all()
        ]


def cmd_effect(records: StepRecords, number: int) -> int:
    """Print which rows the acceptance of one record lets start, and what holds the others."""
    try:
        record = records.find(number)
    except LookupError as exc:
        print(f"FAIL {exc}")
        return 1
    if record.state != "awaiting acceptance":
        print(
            f"FAIL {record.name} is {record.state}, and only a record that awaits acceptance can "
            "be accepted. `python3 tools/step_record.py ready` states what may start now."
        )
        return 1
    now, then = Parallel(records), Parallel(_Accepted(records.root, number))
    if now.table is None or then.table is None:
        print("FAIL the plan cannot be read, so what the acceptance lets start is not-verified.")
        return 1
    free: list[str] = []
    already: list[str] = []
    held: list[str] = []
    for row in then.table.rows.values():
        if row.record is not None or row.status in ("closed", "dropped"):
            continue
        reasons = then.reasons(row.number)
        if reasons:
            held.append(f"row {row.number}: {'; '.join(reasons)}")
        elif now.reasons(row.number):
            free.append(f"row {row.number}: {row.step}")
        else:
            already.append(f"row {row.number}: {row.step}")
    ends = "a dead end" if record.reaches_goal == "no" else f"`{record.verdict}`"
    print(f"{record.name} is {ends}. When a person accepts it:")
    for title, lines in (
        ("It lets start", free),
        ("It leaves held", held),
        ("These may start before and after it", already),
    ):
        print(f"{title}: {'nothing' if not lines else ''}".rstrip())
        for line in lines:
            print(f"  {line}")
    if record.reaches_goal == "no" and (held or already):
        print(
            "A dead end is never settled, so the rows that wait for it stay held until a planning "
            "session changes them. A row that does not wait for it is held by nothing: a remark in "
            "the analysis that it lost its reason stops no tool, and only the user drops a row."
        )
    return 0


MAY_MERGE_LINE = re.compile(r"^\|[ \t]*May the agent merge\b[^|]*\|[ \t]*`?yes\b", re.M | re.I)
# An Answer cell of the plan's Open decisions that states no answer yet.
NO_ANSWER = re.compile(r"^(?:[`*\s]*(?:not-verified|none|open|tbd|todo|—|-)?[`*\s]*)$", re.I)
DECISIONS = "Open decisions"


def states_may_merge(root: Path) -> bool:
    """Return whether ``docs/plan/README.md`` answers "May the agent merge" with yes."""
    path = root / CAP_FILE
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    return bool(MAY_MERGE_LINE.search(text))


def may_merge(root: Path) -> bool:
    """Return whether the user allowed the lead to merge: the answer is yes, and an entry agrees."""
    held = approvals.of(root).latest(SETTING_ITEM, name=MAY_MERGE_SETTING)
    return states_may_merge(root) and held is not None and held.get("value") is True


def setting_items(root: Path) -> list[approvals.Item]:
    """Return the settings of ``docs/plan/README.md`` as the items that approve them."""
    found: list[approvals.Item] = []
    stated = stated_cap(root)
    if stated is not None:
        found.append({"what": SETTING_ITEM, "name": ROWS_IN_WORK, "value": stated})
    merge = states_may_merge(root)
    found.append({"what": SETTING_ITEM, "name": MAY_MERGE_SETTING, "value": merge})
    return found


def unapproved_settings(root: Path) -> list[approvals.Item]:
    """Return the settings that allow more than the user approved, as items to approve."""
    held = approvals.of(root)
    found = []
    for item in setting_items(root):
        agreed = held.latest(SETTING_ITEM, name=item["name"])
        value = agreed.get("value") if agreed else None
        if item["name"] == ROWS_IN_WORK and item["value"] > approved_cap(root):
            found.append(item)
        if item["name"] == MAY_MERGE_SETTING and item["value"] and value is not True:
            found.append(item)
    return found


def answered_decisions(root: Path) -> list[approvals.Item]:
    """Return each decision of the plan that states an answer, as the item that confirms it.

    A decision is the user's, and an agent writes the answer into the plan in the user's
    name, for example when it resumes a ticket. The user confirms the answer with an approval.
    """
    try:
        import plan_steps
    except ImportError:
        return []
    path = root / PLAN_FILE
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    part = plan_steps.section(text, DECISIONS)
    found: list[approvals.Item] = []
    for line in part[0].split("\n") if part else []:
        cells = plan_steps.cells(line)
        if len(cells) < 4 or not cells[0] or set(cells[0]) <= set("- "):
            continue
        if cells[0].lower().startswith("decision") or NO_ANSWER.match(cells[3]):
            continue
        said = {"decision": cells[0], "blocks": cells[1], "answer": cells[3]}
        found.append({"what": ANSWER_ITEM, **{k: " ".join(v.split()) for k, v in said.items()}})
    return found


def unconfirmed_answers(root: Path, row: int | None = None) -> list[approvals.Item]:
    """Return the answers that the user has not confirmed, of all rows or those blocking *row*."""
    held = approvals.of(root)
    found = []
    for item in answered_decisions(root):
        if row is not None and not re.search(rf"(?<![\d.]){row}(?!\d)", item["blocks"]):
            continue
        if held.latest(ANSWER_ITEM, decision=item["decision"], answer=item["answer"]) is None:
            found.append(item)
    return found


def typed_yes(what: str) -> bool:
    """Return whether the user, at a terminal of their own, typed yes to *what*.

    A command that approves in the user's name runs only on a terminal, where a person reads
    the question. An agent asks with the question prompt instead (``tools/approve.py ask``).
    """
    if not sys.stdin.isatty():
        print(
            "FAIL this command approves in the user's name, so it runs in a terminal of the "
            "user. An agent asks with the question that `python3 tools/approve.py ask` prints."
        )
        return False
    if input(f"Type yes to {what}: ").strip().lower() == "yes":
        return True
    print("Nothing was approved.")
    return False


def at_terminal(
    root: Path, items: list[approvals.Item], by: str, what: str
) -> approvals.Entry | None:
    """Record *items* as one entry of the user, once the user typed yes on a terminal."""
    return record_decision(root, items, by) if typed_yes(what) else None


def record_decision(
    root: Path, items: list[approvals.Item], by: str = ""
) -> approvals.Entry | None:
    """Write *items* as one entry of the user; print the reason when none was written.

    Only the two places that hear the user call this: the hook of the question prompt and
    the terminal command of ``tools/approve.py``.
    """
    held = approvals.of(root)
    try:
        return held.append(items, by or held.git_name())
    except approvals.ApprovalError as error:
        print(f"FAIL nothing was approved: {error}.")
        return None


def record_item(record: StepRecord) -> approvals.Item:
    """Return the item that approves the registration of *record* as it now reads."""
    return {
        "what": RECORD_ITEM,
        "row": record.number,
        "name": record.name,
        "registered": record.registration_hash(),
    }


def acceptance_item(record: StepRecord) -> approvals.Item:
    """Return the item that accepts *record* as it now reads above Amendments."""
    return {
        "what": ACCEPTANCE_ITEM,
        "row": record.number,
        "name": record.name,
        "closed": record.closed_hash(),
        "verdict": record.verdict,
        "reaches": record.reaches_goal,
    }


def approval_blockers(records: StepRecords, record: StepRecord) -> list[str]:
    """Return why the registration of *record* cannot be approved now, or nothing."""
    blockers = Parallel(records).reasons(record.number) if record.state == "draft" else []
    if record.state != "draft":
        blockers.append(f"{record.name} is {record.state}; only a draft is approved")
    if record.unfinished_parts():
        blockers.append("unfinished in the registration: " + ", ".join(record.unfinished_parts()))
    if not BUDGET_ROW.search(record.part("Discretion")):
        blockers.append(
            "the Discretion part holds no budget row, so the step has no bound (sequencing.md 5.10)"
        )
    return blockers + [p for p in record.problems() if "sections" in p or "first line" in p]


def write_record_approval(records: StepRecords, record: StepRecord, entry: approvals.Entry) -> str:
    """Write the lines of an approval that *entry* holds; return the hash that locks it."""
    approved = (
        record.with_field("Status", "approved")
        .with_field("Approved by", f"{entry.by}, {date.today().isoformat()}")
        .with_field("Registered", record.registration_hash())
    )
    records.write(approved)
    return approved.field("Registered")


def undeclared_tests(root: Path) -> str:
    """Return which rows name a committed test that would stay locked for them, or ``""``."""
    try:
        import check_locks
    except ImportError:
        return ""
    rows = check_locks.undeclared_tests(root).items()
    if not rows:
        return ""
    named = "; ".join(f"row {n} names {', '.join(paths)}" for n, paths in rows)
    return (
        f"{named} under Tests, and a committed test stays locked while its row is in work. When "
        "the row edits it, name it under `Checks that change` (working-method.md 4.10). When a "
        "new test is meant, name a new file. When the row only runs it, name it in the "
        "done-condition and not under Tests"
    )


def plan_items(root: Path) -> list[approvals.Item]:
    """Return what an approval of the plan covers, as the items of one entry.

    These are the plan itself, every task that is not accepted, every row outside the tasks
    that states text to approve, the marginal work of each such row, the cap of rows in work,
    the answer on merging, and the answers that the Open decisions state.
    """
    tasks = _tasks(root)
    rows = [item for n in rows_outside_tasks(root) if (item := row_item(root, n))]
    marginal = {n: m for n, m in _marginal_rows(root).items() if not in_task(root, n)}
    held = _latest_by_row(root, BREAKDOWN_ITEM).items()
    lost = sorted({row for row, item in held if item.get("hash")} - set(marginal))
    return [
        {"what": PLAN_ITEM},
        *(tasks.task_item(n) for n in tasks.to_approve()),
        *rows,
        *(breakdown_item(root, n) for n in marginal),
        *({"what": BREAKDOWN_ITEM, "row": n, "hash": ""} for n in lost),
        *setting_items(root),
        *answered_decisions(root),
    ]


def breakdown_item(root: Path, row: int) -> approvals.Item:
    """Return the item that approves the marginal work of *row* as the plan now states it."""
    import plan_steps

    held = plan_steps.StepsTable.load(root).breakdown_hash(row)
    return {"what": BREAKDOWN_ITEM, "row": row, "hash": held}


def row_differences(root: Path) -> list[str]:
    """Return how each task, and each row outside the tasks, differs from its last approval.

    A new approval of the plan covers every one as it now reads, so the user sees here what
    they have not approved before.
    """
    agreed = _latest_by_row(root, ROW_ITEM)
    now = rows_outside_tasks(root)
    tasks = _tasks(root)
    found = [line for n in tasks.to_approve() for line in tasks.differences(n)]
    if tasks.table and not now:
        return found
    for number in now:
        held = agreed.get(number)
        text = row_lock_text(root, number) or ""
        if held is None:
            found.append(f"row {number}: new, never approved before")
            continue
        changed = changed_cells(held.get("cells"), row_cells(root, number))
        if not lock_holds(root, number, text, str(held.get("lock", ""))):
            changed.insert(0, "the registration")
        if changed:
            found.append(f"row {number}: changed since its last approval ({', '.join(changed)})")
    moved = [n for n in sorted(set(agreed) - set(now)) if not in_task(root, n)]
    for number in moved:
        found.append(f"row {number}: approved before, and the plan no longer states it")
    differ = sum(1 for line in found if line.startswith("row ") and "no longer" not in line)
    return [*found, f"{len(now) - differ} row(s) read as they were approved before."]


def plan_blocker(root: Path) -> str:
    """Return why the plan cannot be approved now, or ``""``."""
    path = root / PLAN_FILE
    if not path.is_file():
        return "it does not exist"
    head = _halves(path.read_text(encoding="utf-8"))[0]
    names = ("Status", "Approved by")
    if plan_approved(root):
        return "it is approved already. Set `Status: draft` before it is revised"
    if any(len(re.findall(rf"^{name}:", head, flags=re.MULTILINE)) != 1 for name in names):
        return "its top does not hold one line `Status:` and one line `Approved by:`"
    if re.search(rf"^Status:[ \t]*{OUTLINE}\b", head, flags=re.MULTILINE):
        return "it is an outline, and its steps are not worked out yet (/plan-project)"
    return undeclared_tests(root)


def write_plan_approval(root: Path, entry: approvals.Entry) -> None:
    """Write the two lines at the top of the plan for an approval that *entry* holds."""
    path = root / PLAN_FILE
    head, body = _halves(path.read_text(encoding="utf-8"))
    lines = {"Status": "approved", "Approved by": f"{entry.by}, {date.today().isoformat()}"}
    changed = []
    for line in head.split("\n"):
        if line.startswith((f"{BREAKDOWN}:", f"{ROW_APPROVED}:")):
            continue  # a line of the time before approvals were entries
        name = line.split(":", 1)[0]
        changed.append(f"{name}: {lines[name]}" if name in lines else line)
    path.write_text("\n".join(changed) + body, encoding="utf-8")


def _marginal_rows(root: Path) -> dict[int, list[str]]:
    """Return the rows of the plan that hold marginal work, each with the names of that work."""
    try:
        import plan_steps
    except ImportError:
        return {}
    table = plan_steps.StepsTable.load(root)
    return {n: marked for n in sorted(table.rows) if (marked := table.marked_marginal(n))}


def _rows_to_approve(root: Path) -> list[int]:
    """Return the rows of the plan whose text a person's approval can cover.

    A row counts when it states a registration section or is a setup row of the Steps table.
    The sections are read as well as the table, because a plan whose table cannot be read
    still holds registrations that a record could be taken from.
    """
    path = root / PLAN_FILE
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    numbers = {int(n) for n in re.findall(r"^### Row (\d+)\b", text, flags=re.MULTILINE)}
    try:
        import plan_steps
    except ImportError:  # a checkout without tools/plan_steps.py reads the sections alone
        return [n for n in sorted(numbers) if row_lock_text(root, n)]
    numbers |= set(plan_steps.StepsTable.load(root).rows)
    return [n for n in sorted(numbers) if row_lock_text(root, n)]


def rows_outside_tasks(root: Path) -> list[int]:
    """Return the rows that a person approves one by one: those that name no task."""
    return [n for n in _rows_to_approve(root) if not in_task(root, n)]


def _say_unreviewed(marked: dict[int, list[str]]) -> None:
    """Print what an approval lets through without a review."""
    if marked:
        names = ", ".join(name for found in marked.values() for name in found)
        print(f"Approved as marginal: {names}. While the plan states it so, nobody reviews it.")


def awaiting(record: StepRecord) -> StepRecord:
    """Return *record* as it waits for acceptance: without a line that no entry backs."""
    if record.accepted or not record.field("Plan reviewed by"):
        return record
    unset = record.with_field("Plan reviewed by", UNSET)
    return replace(unset, lacks=record.lacks - {"acceptance"})


def acceptance_blocker(record: StepRecord, root: Path | None = None) -> str:
    """Return why *record* cannot be accepted now, or ``""``.

    With *root*, a record that is ready in every other way also has its reported numbers
    computed again (``unshown_numbers``), so that no acceptance covers a number that nothing
    shows.
    """
    if record.kind == "setup":
        return (
            "it belongs to a setup row. The agent closes it with "
            f"`python3 tools/step_record.py done {record.number}` once its done-condition passes"
        )
    if record.task:
        return (
            f"it belongs to task {record.task}, which the user accepts as a whole at its "
            "endpoint (`python3 tools/tasks.py end <task>`)"
        )
    waiting = awaiting(record)
    problems = waiting.problems()
    if waiting.state != "awaiting acceptance" or problems:
        return "; ".join(problems) or (
            f"it is {waiting.state}. A record is accepted when it holds a result, a verdict "
            "and a consequence for the plan"
        )
    return "; ".join(unshown_numbers(root, record.number)) if root is not None else ""


def unshown_numbers(root: Path, number: int) -> list[str]:
    """Return why the numbers that the record of a row reports are not shown to hold, or none.

    ``tools/recompute.py`` runs the command of each reported value again, and for a reportable
    row it asks for the number of a second agent (``docs/rules/working-method.md`` 4.4).
    """
    import proof
    import recompute  # imported here, because that module reads the records through this one

    try:
        return recompute.Reported(root, number).problems()
    except (recompute.RecomputeError, proof.ProofError) as exc:
        return [str(exc)]


def write_acceptance(records: StepRecords, record: StepRecord, entry: approvals.Entry) -> None:
    """Write the line of an acceptance that *entry* holds."""
    reviewed = f"{entry.by}, {date.today().isoformat()}"
    records.write(awaiting(record).with_field("Plan reviewed by", reviewed))


def write_task_acceptance(records: StepRecords, number: int, entry: approvals.Entry) -> None:
    """Write the line of an acceptance into every record that the acceptance of a task covers."""
    covered = next(
        (i.get("rows") for i in entry.items if i.get("what") == TASK_ACCEPTANCE_ITEM), None
    )
    reviewed = f"{entry.by}, {date.today().isoformat()}, with task {number}"
    for record in records.all():
        if isinstance(covered, dict) and str(record.number) in covered:
            records.write(awaiting(record).with_field("Plan reviewed by", reviewed))


def cmd_register(records: StepRecords, number: int) -> int:
    """Lock the registration of a record whose row belongs to a task that the user approved."""
    try:
        record = records.find(number)
    except LookupError as exc:
        print(f"FAIL {exc}")
        return 1
    tasks = _tasks(records.root)
    task = tasks.of_row(number)
    if task is None:
        print(
            f"FAIL row {number} names no task of {PLAN_FILE}, so the user approves its "
            f"registration. {ASK}."
        )
        return 1
    blockers = [tasks.closed_reason(task.number)] if tasks.closed_reason(task.number) else []
    blockers = blockers or approval_blockers(records, record)
    if blockers:
        print("FAIL the registration was not locked:\n  " + "\n  ".join(blockers))
        return 1
    locked = (
        record.with_field("Status", "approved")
        .with_field("Approved by", _in_task(record, task).field("Approved by"))
        .with_field("Registered", record.registration_hash())
    )
    records.write(locked)
    tasks.register(locked)
    print(
        f"{record.name} is locked as {locked.field('Registered')} inside task {task.number}, "
        f"and {approvals.LOG} holds the lock. The work may start; commit both files with it."
    )
    return 0


def cmd_approve(records: StepRecords, number: int, by: str) -> int:
    """Approve the registration of one record, as the user at a terminal. This locks it."""
    try:
        record = records.find(number)
    except LookupError as exc:
        print(f"FAIL {exc}")
        return 1
    blockers = approval_blockers(records, record)
    if in_task(records.root, number):
        blockers = [
            f"row {number} names a task, and the user approves the task. Inside an approved "
            "task the tool locks the registration: "
            f"`python3 tools/step_record.py register {number}`"
        ]
    if blockers:
        print("FAIL the registration was not approved:\n  " + "\n  ".join(blockers))
        return 1
    entry = at_terminal(records.root, [record_item(record)], by, "approve this registration")
    if entry is None:
        return 1
    locked = write_record_approval(records, record, entry)
    print(f"{record.name} is approved and locked as {locked}. Commit it with {approvals.FILE}.")
    return 0


def cmd_approve_plan(root: Path, by: str) -> int:
    """Approve the plan as it now reads, as the user at a terminal."""
    reason = plan_blocker(root)
    if reason:
        print(f"FAIL {PLAN_FILE} was not approved: {reason}.")
        return 1
    items = plan_items(root)
    rows = [item for item in items if item["what"] == ROW_ITEM]
    print("What this approval covers, against the last approval of each task and row:")
    for line in row_differences(root):
        print(f"  {line}")
    entry = at_terminal(root, items, by, "approve the plan as listed")
    if entry is None:
        return 1
    write_plan_approval(root, entry)
    _say_unreviewed(_marginal_rows(root))
    print(
        f"{PLAN_FILE} is approved, and {approvals.FILE} holds the approval of its {len(rows)} "
        "row(s) outside the tasks and of each task. Its ready steps may start; "
        "`python3 tools/step_record.py ready` lists them. Commit both files."
    )
    return 0


def cmd_approve_breakdown(root: Path, row: int | None, by: str, withdraw: bool = False) -> int:
    """Approve what the plan marks marginal in one row, as the user at a terminal.

    With *withdraw* the user takes that approval back: the newest entry of a row decides, and
    this one fits no breakdown, so the marginal work of the row gets its review again.
    """
    if withdraw and row is not None:
        withdrawn = [{"what": BREAKDOWN_ITEM, "row": row, "hash": ""}]
        if at_terminal(root, withdrawn, by, "withdraw this approval") is None:
            return 1
        print(
            f"The approval of the marginal work of row {row} is withdrawn. Commit {approvals.FILE}."
        )
        return 0
    marked = _marginal_rows(root)
    reason = ""
    if row is None:
        reason = "--row states the row whose marginal work is approved"
    elif not plan_approved(root):
        reason = f"{PLAN_FILE} is not approved. `approve plan` covers its marginal work too"
    elif row not in marked:
        reason = f"{PLAN_FILE} marks nothing in row {row} as marginal"
    elif gaps := Parallel(StepRecords(root)).ticket_gaps(row):
        reason = "; ".join(gaps)
    if reason or row is None:
        print(f"FAIL the breakdown was not approved: {reason}.")
        return 1
    if at_terminal(root, [breakdown_item(root, row)], by, "approve this") is None:
        return 1
    _say_unreviewed({row: marked[row]})
    print(f"The approval is in {approvals.FILE}. Commit that file.")
    return 0


def cmd_approve_row(root: Path, row: int | None, by: str) -> int:
    """Record that a person approved one row of the plan as it now reads.

    This is the amendment path for a row that was added or corrected after the plan was
    approved. It covers the text of that row and nothing else, so the plan stays approved and
    every other row keeps its own approval. A row whose work has started is approved again
    only when its registration reads as its record states it, so that a changed cell of the
    Steps table can be agreed to and the expectation cannot be reworded.
    """
    reason = ""
    started = [record for record in StepRecords(root).all() if record.number == row]
    if row is None:
        reason = "--row states the row that is approved"
    elif not plan_approved(root):
        reason = f"{PLAN_FILE} is not approved. `approve plan` covers every row of it"
    elif any(not record.plan_lock_holds(root) for record in started):
        reason = (
            f"row {row} has a step record already, and that record is locked to the text of "
            "the row as it was. A row whose work has started is corrected in a planning "
            "session, which adds a row that opens with `Restarts row <n>:` (sequencing.md 5.8)"
        )
    elif in_task(root, row):
        reason = f"row {row} names a task, and the user approves the task and not its rows"
    elif row_lock_text(root, row) is None:
        reason = (
            f"row {row} of {PLAN_FILE} states neither a `### Row {row}` registration nor the "
            "cells of a setup row, so there is no text to approve. A row that states no "
            "registration is registered with /register-step, and the user approves that record"
        )
    item = row_item(root, row) if row is not None and not reason else None
    if reason or row is None or item is None:
        print(f"FAIL the row was not approved: {reason}.")
        return 1
    held = _latest_by_row(root, ROW_ITEM).get(row)
    if held is not None:
        text = row_lock_text(root, row) or ""
        changed = changed_cells(held.get("cells"), row_cells(root, row))
        if not lock_holds(root, row, text, str(held.get("lock", ""))):
            changed.insert(0, "the registration")
        print(f"Row {row} differs from its last approval in: {', '.join(changed) or 'nothing'}.")
    if at_terminal(root, [item], by, "approve this row") is None:
        return 1
    print(
        f"Row {row} of {PLAN_FILE} is approved as it now reads, and "
        f"`python3 tools/step_record.py new {row} <short-name> --from-plan` may lock its "
        f"record. Commit {approvals.FILE}."
    )
    return 0


def cmd_accept(records: StepRecords, number: int, by: str) -> int:
    """Close one record, as the user at a terminal who read its analysis."""
    try:
        record = records.find(number)
    except LookupError as exc:
        print(f"FAIL {exc}")
        return 1
    reason = acceptance_blocker(record, records.root)
    if reason:
        print(f"FAIL {record.name} was not accepted: {reason}")
        return 1
    answers = unconfirmed_answers(records.root, number)
    for item in answers:
        print(
            f"An answer was written in your name for row {number}, and this acceptance confirms "
            f'it: "{item["decision"]}" was answered with "{item["answer"]}".'
        )
    items = [acceptance_item(awaiting(record)), *answers]
    entry = at_terminal(records.root, items, by, "accept this record")
    if entry is None:
        return 1
    write_acceptance(records, record, entry)
    print(f"{record.name} is closed. The next step may be registered and approved.")
    if not record.reaches_goal:
        print(
            f"NOTE {record.name} does not say whether its step still leads to the end goal. "
            "/reevaluate writes the line 'Reaches the end goal: yes' or 'no, because ...' in "
            "an Amendments entry; until then the plan map shows the step as not re-evaluated."
        )
    return 0


def cmd_done(records: StepRecords, number: int) -> int:
    """Close the record of a setup row whose Result holds the done-condition's output."""
    try:
        record = records.find(number)
    except LookupError as exc:
        print(f"FAIL {exc}")
        return 1
    reasons = []
    if record.kind != "setup":
        reasons.append(
            f"it belongs to a {record.kind} row, whose result the user accepts "
            "(`python3 tools/approve.py` lists what waits for them)"
        )
    elif record.state != "open":
        reasons.append(f"it is {record.state}; only an open setup record is done")
    elif not record.holds_output():
        reasons.append(
            "its Result holds no fenced code block. Run the done-condition command, paste its "
            "output into the Result in a code block, and run `done` again"
        )
    reasons += record.problems()
    if reasons:
        print(f"FAIL {record.name} is not done:\n  " + "\n  ".join(reasons))
        return 1
    records.write(record.with_field(DONE, date.today().isoformat()))
    print(
        f"{record.name} is done. Tell the user in one line that setup row {number} is "
        "finished and where its output is; nothing waits for their answer."
    )
    return 0


def cmd_check(records: StepRecords, staged: bool, base: str | None) -> int:
    """Check the format, the locks and, with a git option, the history."""
    problems = records.problems()
    history = History(records.root)
    earlier: list[StepRecord] | None = []
    after_ref = "HEAD"
    if staged:
        after_ref = ""
        earlier = history.records_at("HEAD") if history.has_commit() else []
    elif base is not None:
        shared = history.merge_base(base)
        earlier = history.records_at(shared) if shared else None
    if earlier is None:
        print("FAIL git could not read the earlier step records", file=sys.stderr)
        return 2
    for before in earlier:
        reason = locked_change(before, history.record_at(after_ref, before.name))
        if reason:
            problems.append(f"{FOLDER}/{before.name}: {reason}")
    held = approvals.of(records.root)
    problems += held.problems()
    start = None
    if staged or base is not None:
        start = "HEAD" if staged else history.merge_base(base or "") or None
        kept = held.committed(start) if start else None
        problems += held.lost(kept, held.committed(after_ref) or [])
    problems += _tasks(records.root).check(start, after_ref if start else None)
    print(f"{len(records.all())} step records; {len(earlier)} compared with an earlier version")
    for problem in problems:
        print(f"  FAIL {problem}", file=sys.stderr)
    return 1 if problems else 0


WORDS = ("plan", "breakdown", "row")


def _row_or_plan(value: str) -> int | str:
    """Return the row number that *value* states, or one of the words of ``WORDS``."""
    return value if value in WORDS else int(value)


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="repository root")
    sub = ap.add_subparsers(dest="command", required=True)

    new = sub.add_parser("new", help="create a record from the fixed format")
    new.add_argument("number", type=int, help="the number of the plan row")
    new.add_argument("name", help="a short name, lowercase with hyphens")
    new.add_argument("--title", help="the step in one sentence; the plan row states it")
    new.add_argument(
        "--from-plan",
        action="store_true",
        help="fill the registration from the approved plan row and lock it to that row",
    )

    sub.add_parser("status", help="list every record with its state")
    sub.add_parser("ready", help="list the rows in work and the rows that may start now")
    effect = sub.add_parser("effect", help="state what the acceptance of a record lets start")
    effect.add_argument("number", type=int, help="the number of the plan row")
    done = sub.add_parser("done", help="close the record of a setup row; the agent runs this")
    done.add_argument("number", type=int, help="the number of the plan row")

    register = sub.add_parser(
        "register", help="lock a registration inside an approved task; the agent runs this"
    )
    register.add_argument("number", type=int, help="the number of the plan row")
    for command, text in (("approve", "lock a registration"), ("accept", "close a record")):
        person = sub.add_parser(command, help=f"{text}; the user runs this in a terminal")
        person.add_argument(
            "number",
            type=_row_or_plan if command == "approve" else int,
            help="the plan row; `approve` also takes the words plan, breakdown and row",
        )
        person.add_argument(
            "--by", default="", help="the name of the user, when it is not the one that git knows"
        )
        if command == "approve":
            person.add_argument(
                "--row", type=int, help="the row, for `approve breakdown` and `approve row`"
            )
            person.add_argument(
                "--withdraw",
                action="store_true",
                help="with `approve breakdown`: take the approval of the row's marginal work back",
            )

    check = sub.add_parser("check", help="check the format and the locks")
    mode = check.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true", help="compare the index with HEAD")
    mode.add_argument("--base", help="compare HEAD with the merge base of this ref")

    args = ap.parse_args()
    records = StepRecords(args.root.resolve())
    if args.command == "new":
        return cmd_new(records, args.number, args.name, args.title, args.from_plan)
    if args.command == "status":
        return cmd_status(records)
    if args.command == "ready":
        return cmd_ready(records)
    if args.command == "register":
        return cmd_register(records, args.number)
    if args.command == "approve" and args.number == "plan":
        return cmd_approve_plan(records.root, args.by)
    if args.command == "approve" and args.number == "breakdown":
        return cmd_approve_breakdown(records.root, args.row, args.by, args.withdraw)
    if args.command == "approve" and args.number == "row":
        return cmd_approve_row(records.root, args.row, args.by)
    if args.command == "approve":
        return cmd_approve(records, args.number, args.by)
    if args.command == "accept":
        return cmd_accept(records, args.number, args.by)
    if args.command == "effect":
        return cmd_effect(records, args.number)
    if args.command == "done":
        return cmd_done(records, args.number)
    return cmd_check(records, args.staged, args.base)


if __name__ == "__main__":
    raise SystemExit(main())
