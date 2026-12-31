#!/usr/bin/env python3
"""What waits for the user's approval, and the two ways in which the user gives it.

The user approves tasks: the plan with its tasks before the work, and each task at its
endpoint (``tools/tasks.py``). In a plan without a Tasks table every row is its own task, so
its registration and its result wait for the user one by one. An approval is an entry of
``docs/plan/approvals.jsonl`` (``tools/approvals.py``).

The user approves in one of two ways.

- In the question prompt. The agent asks the question that ``ask`` prints, word for word, and
  the hook ``record_approval.py`` records the entry when the user chooses ``Approve``.
- In a terminal of their own, with ``sign``, which asks for a typed ``yes``.

An agent runs the commands that only read: the list, ``ask`` and ``check``. Nothing here can
prove that a person gave an approval. The entries make every approval a dated line of one
file, which the user reads in the diff.

Standard library only.

Usage
-----
``python3 tools/approve.py``
    List what waits for the user, with what each item covers.
``python3 tools/approve.py ask`` or ``python3 tools/approve.py ask 1 3``
    Print the question that asks the user to approve the whole list, or the numbered items.
``python3 tools/approve.py sign all`` or ``python3 tools/approve.py sign 1 3``
    The user approves in a terminal: every item of the list, or the numbered ones.
``python3 tools/approve.py adopt`` and ``python3 tools/approve.py ask adopt``
    Once, after an update of the template: list the approvals that the plan and the records
    state as lines of text, which counted before approvals were entries, and approve them in
    a terminal or print the question for them.
``python3 tools/approve.py check``
    Name every line of the two entries files that does not count.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import approvals
import step_record
import tasks as task_tools

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
Write = Callable[[approvals.Entry], None]
START = "Do you approve what waits for you in "
ADOPT_START = "Do you confirm the earlier approvals that stand as text in "
APPROVE, NOT_YET = "Approve", "Not yet"


@dataclass
class Pending:
    """One thing that waits for the user's approval."""

    label: str
    items: list[approvals.Item]
    details: list[str] = field(default_factory=list)
    # What is written beside the entry once it exists, such as the line of a record.
    write: Write | None = None


class Desk:
    """Everything of one repository that the user can approve now."""

    def __init__(self, root: Path, recompute: bool = True) -> None:
        self.root = root
        self.records = step_record.StepRecords(root)
        self.tasks = task_tools.of(root)
        # Whether the reported numbers of what waits for an acceptance are computed again.
        self.recompute = recompute
        # Why a task that an agent declared at its endpoint is not offered to the user.
        self.held_back: list[str] = []

    def pending(self) -> list[Pending]:
        """Return what waits, in the order in which the user reads it."""
        return [
            *self._plan(),
            *self._tasks(),
            *self._endpoints(),
            *self._rows(),
            *self._breakdowns(),
            *self._registrations(),
            *self._acceptances(),
            *self._reversals(),
            *self._exceptions(),
            *self._answers(),
            *self._settings(),
        ]

    def _plan(self) -> list[Pending]:
        """Return the plan when it is worked out and not approved."""
        root = self.root
        if step_record.plan_blocker(root):
            return []
        items = step_record.plan_items(root)
        rows = sum(1 for item in items if item["what"] == step_record.ROW_ITEM)
        tasks = sum(1 for item in items if item["what"] == task_tools.TASK_ITEM)
        return [
            Pending(
                f"The plan: {step_record.PLAN_FILE} as it now reads, with {tasks} task(s), "
                f"{rows} row(s) outside the tasks, its settings and the answers that it states",
                items,
                step_record.row_differences(root),
                lambda entry: step_record.write_plan_approval(root, entry),
            )
        ]

    def _tasks(self) -> list[Pending]:
        """Return the tasks of an approved plan that the user has to approve again.

        These are a task that is new, one whose text changed, and one that an agent stopped.
        """
        if not step_record.plan_approved(self.root):
            return []
        found = []
        for number, task in sorted(self.tasks.table.items()):
            state = self.tasks.state(number)
            if state == "stopped":
                stop = self.tasks.stopped(number) or {}
                label = (
                    f"Task {number} was stopped, because {stop.get('reason')}. Your approval "
                    "lets it go on as it now reads"
                )
            elif state == "not approved":
                label = f"Task {number} as it now reads: {task.name}. Endpoint: {task.endpoint}"
            elif state == "accepted" and number in self.tasks.to_approve():
                label = (
                    f"Task {number} was accepted, and its text has changed since. Your approval "
                    f"opens it again as it now reads: {task.name}. Endpoint: {task.endpoint}"
                )
            else:
                continue
            found.append(
                Pending(label, [self.tasks.task_item(number)], self.tasks.differences(number))
            )
        return found

    def _endpoints(self) -> list[Pending]:
        """Return the tasks that reached their endpoint and wait for the user's acceptance."""
        found = []
        self.held_back = []
        for number, task in sorted(self.tasks.table.items()):
            if self.tasks.state(number) != "at its endpoint":
                continue
            if gaps := self.tasks.unfinished(number, self.recompute):
                self.held_back.append(
                    f"task {number} is at its endpoint and is not offered for acceptance: "
                    + "; ".join(gaps)
                )
                continue
            found.append(
                Pending(
                    f"Task {number} at its endpoint: {task.name}. {self.tasks.summary(number)}",
                    self.tasks.acceptance_items(number),
                    self.tasks.report(number),
                    self._write_endpoint(number),
                )
            )
        return found

    def _write_endpoint(self, number: int) -> Write:
        return lambda entry: step_record.write_task_acceptance(self.records, number, entry)

    def _rows(self) -> list[Pending]:
        """Return the rows outside the tasks that the approval of the plan does not cover."""
        root = self.root
        if not step_record.plan_approved(root):
            return []
        started = {record.number: record for record in self.records.all()}
        found = []
        for number in step_record.rows_outside_tasks(root):
            text = step_record.row_lock_text(root, number) or ""
            gap = step_record.row_approval_problem(root, number, text)
            record = started.get(number)
            row = step_record.plan_table_row(root, number)
            dropped = getattr(row, "status", "") == "dropped"
            moved_on = record is not None and (
                record.state == "closed" or not record.plan_lock_holds(root)
            )
            item = step_record.row_item(root, number)
            if not gap or dropped or moved_on or item is None:
                continue
            found.append(
                Pending(
                    f"Row {number} of the plan, as it now reads",
                    [item],
                    [gap.split(". The user")[0]],
                )
            )
        return found

    def _breakdowns(self) -> list[Pending]:
        """Return the marginal work outside the tasks that the user has not approved as such."""
        root = self.root
        if not step_record.plan_approved(root):
            return []
        approved = step_record.approved_breakdowns(root)
        gaps = step_record.Parallel(self.records).ticket_gaps
        found = []
        for number, marked in step_record._marginal_rows(root).items():
            item = step_record.breakdown_item(root, number)
            if step_record.in_task(root, number) or gaps(number):
                continue
            if approved.get(number) != item["hash"]:
                label = f"Marginal work of row {number}: {', '.join(marked)} would skip its review"
                found.append(Pending(label, [item]))
        return found

    def _registrations(self) -> list[Pending]:
        """Return the complete draft records of rows that name no task."""
        found = []
        for record in self.records.all():
            if record.state != "draft" or step_record.in_task(self.root, record.number):
                continue
            if step_record.approval_blockers(self.records, record):
                continue
            note = ["its line `Status: approved` has no entry behind it"] if record.lacks else []
            found.append(
                Pending(
                    f"The registration of {record.name}, before its work starts",
                    [step_record.record_item(record)],
                    note,
                    self._write_approval(record),
                )
            )
        return found

    def _write_approval(self, record: step_record.StepRecord) -> Write:
        def write(entry: approvals.Entry) -> None:
            step_record.write_record_approval(self.records, record, entry)

        return write

    def _acceptances(self) -> list[Pending]:
        """Return the records outside the tasks whose analysis waits for the user."""
        found = []
        for record in self.records.all():
            if step_record.acceptance_blocker(record, self.root if self.recompute else None):
                continue
            waiting = step_record.awaiting(record)
            answers = step_record.unconfirmed_answers(self.root, record.number)
            details = [
                f"verdict: {waiting.verdict}; reaches the end goal: "
                f"{waiting.reaches_goal or 'not stated'}",
                *(
                    f'an answer in your name: "{a["decision"]}" was answered with "{a["answer"]}"'
                    for a in answers
                ),
            ]
            found.append(
                Pending(
                    f"The result and the analysis of {record.name}",
                    [step_record.acceptance_item(waiting), *answers],
                    details,
                    self._write_acceptance(record),
                )
            )
        return found

    def _write_acceptance(self, record: step_record.StepRecord) -> Write:
        return lambda entry: step_record.write_acceptance(self.records, record, entry)

    def _reversals(self) -> list[Pending]:
        """Return the accepted dead ends whose newest amendment says that they lead on again."""
        found = []
        for record in self.records.all():
            stated = replace(record, reversal=record.goal_answers())
            if record.state != "closed" or record.reaches_goal != "no":
                continue
            if stated.reaches_goal != "yes":
                continue
            item = {
                "what": step_record.REACHES_ITEM,
                "row": record.number,
                "answer": "yes",
                "answers": record.goal_answers(),
                "reason": stated.reaches_goal_reason,
            }
            label = (
                f"{record.name} was accepted as a dead end, and an amendment says that it leads "
                f"to the end goal again: {stated.reaches_goal_reason or 'no reason is stated'}"
            )
            found.append(Pending(label, [item]))
        return found

    def _exceptions(self) -> list[Pending]:
        """Return the changes of guarded files that an agent asked for outside every task."""
        found = []
        for request in task_tools.requests(self.root):
            item = {"what": approvals.EXCEPTION, **request}
            paths = ", ".join(request["paths"])
            label = (
                f"A change of {paths}, which a check guards and no task in work names: "
                f"{request['reason']}"
            )
            found.append(Pending(label, [item]))
        return found

    def _answers(self) -> list[Pending]:
        """Return the answers that were written in the user's name and are not confirmed."""
        return [
            Pending(
                f'An answer in your name: "{item["decision"]}" was answered with '
                f'"{item["answer"]}"',
                [item],
            )
            for item in step_record.unconfirmed_answers(self.root)
        ]

    def _settings(self) -> list[Pending]:
        """Return the settings that allow more than the user approved."""
        return [
            Pending(
                f"A setting of {step_record.CAP_FILE}: {item['name']} is {item['value']}", [item]
            )
            for item in step_record.unapproved_settings(self.root)
        ]

    def adoptable(self) -> list[Pending]:
        """Return the approvals that the files state as text and that no entry holds.

        Before approvals were entries, a line of text was the approval. This reads those lines
        once, so that a project keeps what its user approved. The user reads the list, because
        the tool cannot tell who wrote a line.
        """
        root = self.root
        found = []
        if step_record.plan_states_approval(root) and not step_record.plan_approved(root):
            label = f"{step_record.PLAN_FILE} states `Status: approved`"
            found.append(Pending(label, self._stated()))
        for record in self.records.all():
            stale = record.field("Registered") != record.registration_hash()
            if "approval" in record.lacks and not stale:
                label = f"{record.name} states `Status: approved`"
                found.append(Pending(label, [step_record.record_item(record)]))
            if "acceptance" in record.lacks and not stale:
                label = (
                    f"{record.name} states `Plan reviewed by: {record.field('Plan reviewed by')}`"
                )
                found.append(Pending(label, [step_record.acceptance_item(record)]))
        return found

    def _stated(self) -> list[approvals.Item]:
        """Return what the text of an approved plan states as approved.

        A plan that holds lines ``Row approved`` states its rows one by one, and a row whose
        hash differs from its line is left out. A plan without such lines was approved as a
        whole, with its tasks. A line ``Breakdown approved`` is not read: marginal work skips
        its review, so the list of ``python3 tools/approve.py`` shows it to the user again.
        """
        root = self.root
        path = root / step_record.PLAN_FILE
        head = step_record._halves(path.read_text(encoding="utf-8", errors="replace"))[0]
        rows = {int(n): held for n, held in step_record.ROW_LINE.findall(head)}
        items: list[approvals.Item] = [{"what": step_record.PLAN_ITEM}]
        items += [self.tasks.task_item(n) for n in self.tasks.to_approve()]
        for number in step_record.rows_outside_tasks(root):
            item = step_record.row_item(root, number)
            text = step_record.row_lock_text(root, number) or ""
            reads_as_approved = not rows or (
                number in rows and step_record.lock_holds(root, number, text, rows[number])
            )
            if item is not None and reads_as_approved:
                items.append(item)
        return [*items, *step_record.setting_items(root), *step_record.answered_decisions(root)]


class Request:
    """One question for the question prompt, and what the answer ``Approve`` records."""

    def __init__(self, root: Path, chosen: list[Pending], adopt: bool = False) -> None:
        self.root = root
        self.chosen = chosen
        self.adopt = adopt

    @property
    def id(self) -> str:
        """Return a short hash of everything that the approval would record."""
        return approvals.digest([item for one in self.chosen for item in one.items], 8)

    @property
    def text(self) -> str:
        """Return the question, which the hook accepts only word for word."""
        head = f"{ADOPT_START if self.adopt else START}{self.root.name}? (request {self.id})"
        return "\n".join([head, *(f"{n}. {one.label}" for n, one in enumerate(self.chosen, 1))])

    @classmethod
    def matching(cls, root: Path, asked: str) -> Request | None:
        """Return the request that *asked* is, word for word, or ``None`` when it is none.

        The hook of the question prompt calls this, and it has seconds. So nothing is computed
        again here: ``ask`` and the list ran the commands of the records when they printed the
        question, and the id of the request holds the hash of each record, so a record that
        changed since then matches no question.
        """
        adopt = asked.startswith(ADOPT_START)
        desk = Desk(root, recompute=False)
        found = desk.adoptable() if adopt else desk.pending()
        lines = asked.split("\n")[1:]
        chosen = [one for one in found if any(line.endswith(f". {one.label}") for line in lines)]
        request = cls(root, chosen, adopt)
        return request if chosen and request.text == asked else None


def show(found: list[Pending]) -> None:
    """Print the numbered list."""
    for number, one in enumerate(found, start=1):
        print(f"  {number}. {one.label}")
        for detail in one.details:
            print(f"       {detail}")


def record(root: Path, chosen: list[Pending], by: str = "") -> approvals.Entry | None:
    """Record the user's approval of *chosen* as one entry, and write the lines that show it.

    The hook of the question prompt and the terminal command call this once the user has
    answered. Nothing else does.
    """
    items = [item for one in chosen for item in one.items]
    entry = step_record.record_decision(root, items, by)
    if entry is None:
        return None
    for one in chosen:
        if one.write is not None:
            one.write(entry)
    return entry


def choose(found: list[Pending], which: list[str]) -> list[Pending] | None:
    """Return the items of *found* that *which* names: ``all``, or numbers of the list."""
    if which in ([], ["all"]):
        return found
    numbers = [int(word) for word in which if word.isdigit()]
    if len(numbers) != len(which) or any(not 0 < n <= len(found) for n in numbers):
        print(f"FAIL name `all`, or numbers from 1 to {len(found)} of the list.")
        return None
    return [found[n - 1] for n in dict.fromkeys(numbers)]


def cmd_list(root: Path) -> int:
    """Print what waits for the user's approval."""
    for held in (approvals.of(root), approvals.log(root)):
        for problem in held.problems():
            print(f"NOTE {problem}")
    desk = Desk(root)
    found = desk.pending()
    if not found:
        print("Nothing waits for the user's approval.")
    else:
        print(f"{len(found)} item(s) wait for the user's approval.\n")
        show(found)
        print(
            "\nThe user reads each item first. An agent then asks with the question that "
            "`python3 tools/approve.py ask` prints, and the answer `Approve` records the "
            "approval. In a terminal of their own the user runs `python3 tools/approve.py "
            "sign all`, or `sign 1 3` for the numbered items."
        )
    for reason in desk.held_back:
        print(f"NOTE {reason}")
    if desk.adoptable():
        print(
            f"\n{len(desk.adoptable())} approval(s) stand in the files as text without an "
            "entry. `python3 tools/approve.py adopt` lists them."
        )
    return 0


def cmd_ask(root: Path, which: list[str]) -> int:
    """Print the question that asks the user for the approval of the chosen items."""
    adopt = which == ["adopt"]
    desk = Desk(root)
    chosen = desk.adoptable() if adopt else choose(desk.pending(), which)
    if chosen is None:
        return 1
    if not chosen:
        print("Nothing waits for the user's approval, so there is nothing to ask.")
        return 0
    print(
        "Show the user what the items cover (`python3 tools/approve.py` lists them with their "
        "details), and then ask this question with the question prompt. It is the only "
        f"question of the prompt, word for word, with the options `{APPROVE}` and "
        f"`{NOT_YET}` and one choice:\n"
    )
    print(Request(root, chosen, adopt).text)
    return 0


def _typed_yes(root: Path, chosen: list[Pending], by: str) -> int:
    """Ask on the terminal, and record the approval when the user types ``yes``."""
    print("You approve:")
    show(chosen)
    if not step_record.typed_yes("approve what is listed"):
        return 1
    entry = record(root, chosen, by)
    if entry is None:
        return 1
    print(
        f"Approved as {entry.by}: {len(chosen)} item(s), in one entry of {approvals.FILE}. "
        "Commit that file with the files that it covers."
    )
    return 0


def cmd_sign(root: Path, which: list[str], by: str) -> int:
    """Approve the chosen items of the list, in a terminal."""
    chosen = choose(Desk(root).pending(), which)
    if chosen is None:
        return 1
    if not chosen:
        print("Nothing waits for your approval.")
        return 0
    return _typed_yes(root, chosen, by)


def cmd_adopt(root: Path, by: str) -> int:
    """List the approvals that the files state as text, and approve them in a terminal."""
    found = Desk(root).adoptable()
    if not found:
        print("No approval stands in the files as text without an entry.")
        return 0
    print(
        "These approvals stand in the files as lines of text. Confirm them only when each is yours:"
    )
    show(found)
    if not sys.stdin.isatty():
        print(
            "\nAn agent asks the user with the question that `python3 tools/approve.py ask "
            "adopt` prints."
        )
        return 0
    return _typed_yes(root, found, by)


def cmd_check(root: Path) -> int:
    """Print how many entries count, and every line of the two files that does not."""
    problems = []
    for held in (approvals.of(root), approvals.log(root)):
        print(f"{held.file}: {len(held.entries)} entries count")
        problems += held.problems()
    for problem in problems:
        print(f"  FAIL {problem}", file=sys.stderr)
    return 1 if problems else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="repository root")
    ap.add_argument("--by", default="", help="your name, when it is not the one that git knows")
    sub = ap.add_subparsers(dest="command")
    asking = sub.add_parser("ask", help="print the question that asks the user to approve")
    asking.add_argument("which", nargs="*", help="numbers of the list, or `adopt`; default all")
    signing = sub.add_parser("sign", help="approve items of the list, in a terminal")
    signing.add_argument("which", nargs="+", help="`all`, or numbers of the list")
    sub.add_parser("adopt", help="list the approvals that stand in the files as text")
    sub.add_parser("check", help="name every line that does not count")

    args = ap.parse_args()
    root = args.root.resolve()
    if args.command == "ask":
        return cmd_ask(root, args.which)
    if args.command == "sign":
        return cmd_sign(root, args.which, args.by)
    if args.command == "adopt":
        return cmd_adopt(root, args.by)
    if args.command == "check":
        return cmd_check(root)
    return cmd_list(root)


if __name__ == "__main__":
    raise SystemExit(main())
