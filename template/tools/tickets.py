#!/usr/bin/env python3
"""Tickets: one agent for each plan row in work, and what the lead of a run does next.

A **ticket** is one row of ``docs/plan/PLAN.md`` in work: its git worktree, its branch and the
one agent that owns it from its start to its last follow-up (``docs/rules/sequencing.md``
5.12). A **run** is a goal over some rows with a budget of turns and hours. The session that
holds the run is the **lead**. It dispatches, wakes and asks, as ``next`` says, and works no
row itself.

A row that the plan breaks down under ``## Tickets`` has several tickets, such as 3.1 and 3.2.
Every command takes such an id where it takes a row. The first ticket opens the row: its
worktree, its branch and its locked record. Each ticket works on a branch cut from the branch of
the row, and ``join`` merges it back when it has ended. Once all have joined, ``start 3`` gives
the row itself to one agent, who runs its done-condition and writes and closes its record.

``check`` prints one verdict, and Claude Code's ``/goal`` starts the next turn until that
verdict ends the run. The evaluator of ``/goal`` reads the conversation and runs nothing, so
the verdict has to stand in the output of a command.

The state is in ``.local/tickets/`` and ``.local/run.json`` of the main checkout. It is
untracked, because an agent id and a worktree hold for one machine only. What the project
keeps is tracked: the step record, the question under **Open decisions**, and the handoff note
in ``docs/plan/handoffs/``.

Standard library only, because the tools run under the system ``python3``.

Usage, by the lead
------------------
``python3 tools/tickets.py goal "<goal>" [--rows 3,4,5] --turns 40 --hours 8``
    Open a run and print its ``/goal`` line. Without a goal, print the line of the open run.
``python3 tools/tickets.py next``
    What to do now: which rows to dispatch, which agents to wake, what to ask the user.
``python3 tools/tickets.py start 3 4``
    Make the worktree, the branch, the locked step record and the brief of each row.
``python3 tools/tickets.py agent 3 <agent id>``
    Record which agent owns the ticket.
``python3 tools/tickets.py chain 3.1`` or ``chain 3``
    How the work helps: from what it produces, through what uses it, to the user's words for the
    end goal. Exits 1 with the reason when the chain does not reach them.
``python3 tools/tickets.py join 3.1``
    Merge a ticket that ended into the branch of its row.
``python3 tools/tickets.py verify``
    Run the full ``tools/verify.py`` here and record its answer for the present commit, once
    ``next`` asks for it. Without a recorded pass, ``check`` does not print ``RUN DONE``.
``python3 tools/tickets.py watch``
    Block until a wait is over. Run in the background, it costs no turn.
``python3 tools/tickets.py wake 3`` and ``answer 3 "<the user's words>"``
    The wait is over, or the user answered. Prints the message for the same agent.
``python3 tools/tickets.py reopen 3 --reason "<the follow-up>"``
    Follow-up work on an ended ticket goes to its own agent, not to a second one.
``python3 tools/tickets.py check``
    ``RUN DONE``, ``RUN CONTINUES``, ``RUN WAITS`` or ``RUN SPENT``. Counts one turn.

Usage, by the agent of a ticket
-------------------------------
``python3 tools/tickets.py pause 3 --job <id>`` or ``--until "<command>"``
    Wait for a Slurm job, or until the command exits 0, and end the turn.
``python3 tools/tickets.py ask 3 "<question>"``
    Write the question under **Open decisions**, and end the turn.
``python3 tools/tickets.py end 3``
    Close the ticket. Refuses while its record, its handoff note or its commit is missing,
    and while ``tools/verify.py`` fails in its worktree: the full form, or ``--fast`` for a
    marginal ticket. Also while no review record is of the committed work of a ticket that is
    not marginal, or of one that the plan marks marginal and the user has not approved as such.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

import plan_steps
import proof
import recompute
import scheduler
import step_record

if TYPE_CHECKING:
    from plan_map import PlanOverview

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
TICKETS = Path(".local") / "tickets"
RUN = Path(".local") / "run.json"
ENVIRONMENT = Path(".local") / "environment.json"
WORKTREES = Path(".claude") / "worktrees"
HANDOFFS = "docs/plan/handoffs"
WORKING, WAITING, ASKING, ENDED = "working", "waiting for a job", "waiting for the user", "ended"
HANDOFF_PARTS = (
    "What was decided, and why",
    "What failed",
    "What is verified, and what is not",
    "First action for whoever continues",
)
HANDOFF = "# Handoff of {label}: {title}\n\n" + "\n".join(
    f"## {part}\n\nTODO\n" for part in HANDOFF_PARTS
)
DECISIONS = re.compile(r"^## Open decisions[ \t]*\n.*?(?=^## |\Z)", re.MULTILINE | re.DOTALL)
# The session-zero answer that lets the lead merge a finished row (docs/plan/README.md).
UNREADABLE_LIMIT = 10
# What the full form of tools/verify.py answered in the main checkout, and what it printed.
PROOF = Path(".local") / "verified.json"
PROOF_OUTPUT = Path(".local") / "verified.txt"
REVIEWS = "docs/reviews"
# What closing a ticket writes after its review: no change there makes the review stale. The
# frozen values below docs/plan are the exception, because they judge results.
RECORDS = ("docs/plan/", "docs/reviews/", "docs/reports/", "docs/notebook/", "memory/")
FROZEN = "docs/plan/frozen/"
VERIFY_TIMEOUT = 7200  # seconds for one run of tools/verify.py, whatever its form

# The wait of an agent whose `end` runs in the background, as row-worker.md writes it.
END_WAIT = "test -f .scratchpad/end.done"
RUNS_BRIEF = (
    "Register a job, or any other run that spends computing time, with `python3 tools/runs.py` in "
    "memory/runs.jsonl before it starts (memory-and-data.md 6.12), and write its output and its "
    "log below runs/ in the worktree, which git ignores."
)


class TicketError(Exception):
    """A command that the state of the ticket, the plan or the run does not allow."""


def git(folder: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run one git command in *folder*."""
    return subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True, check=False)


def main_checkout(root: Path) -> Path:
    """Return the main checkout of the repository, which git lists first, or *root*.

    Only a linked worktree asks git, because its ``.git`` is a file. The main checkout holds
    a folder of that name.
    """
    if (root / ".git").is_dir():
        return root.resolve()
    done = git(root, "worktree", "list", "--porcelain")
    first = done.stdout.split("\n", 1)[0] if done.returncode == 0 else ""
    return Path(first.removeprefix("worktree ")).resolve() if first else root


def clean_commit(folder: Path) -> str:
    """Return the commit that the files of *folder* are, or ``""`` when they differ from it."""
    head = git(folder, "rev-parse", "HEAD")
    status = git(folder, "status", "--porcelain", "--untracked-files=normal")
    clean = head.returncode == 0 and status.returncode == 0 and not status.stdout.strip()
    return head.stdout.strip() if clean else ""


def run_verify(folder: Path, *form: str) -> tuple[str, str]:
    """Run ``tools/verify.py`` in *folder*; return why it shows no pass, or ``""``, and its output.

    Only an exit code of 0 with the line ``RESULT  PASS`` at the end, on a commit that is still
    the state of the files afterwards, is a pass.
    """
    before = clean_commit(folder)
    try:
        done = subprocess.run(
            [sys.executable, str(folder / "tools" / "verify.py"), *form],
            cwd=folder,
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            timeout=VERIFY_TIMEOUT,
        )
    except subprocess.TimeoutExpired as exc:
        out: str | bytes = exc.stdout or ""
        said = out.decode(errors="replace") if isinstance(out, bytes) else out
        return f"it did not end within {VERIFY_TIMEOUT / 60:g} minutes, which is no pass", said
    except (OSError, subprocess.SubprocessError) as exc:
        return f"it could not run ({exc})", ""
    output = (done.stdout + done.stderr).strip()
    last = (done.stdout.strip().splitlines() or ["it printed no result"])[-1]
    if done.returncode != 0:
        return f"it fails with exit code {done.returncode}: {last[:600]}", output
    if not last.startswith("RESULT  PASS"):
        return f"it ended without the line RESULT  PASS: {last[:600]}", output
    if not before or clean_commit(folder) != before:
        return "the files or the commit changed while it ran, so its pass is of no commit", output
    return "", output


def short_name(step: str) -> str:
    """Return a file name of at most five words from the sentence of a step."""
    words = re.findall(r"[a-z0-9]+", step.lower())
    return "-".join(words[:5]) or "row"


def write_json(path: Path, value: dict[str, object]) -> None:
    """Write *value* so that a reader sees the old file or the new one, never a part."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f"{path.name}.{os.getpid()}")
    part.write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8")
    part.replace(path)


@dataclass
class Ticket:
    """One row in work, its worktree and its agent."""

    row: int
    name: str
    branch: str
    worktree: str
    state: str = WORKING
    agent: str = ""
    job: str = ""
    until: str = ""
    question: str = ""
    reopened: int = 0
    # Only for a ticket of a row that is broken down: its number inside the row, the short name
    # of the row, and the commit that ended it. A ticket that is a whole row has none of them.
    part: int = 0
    row_name: str = ""
    commit: str = ""
    # The last job that the ticket waited for, and how the scheduler says it ended.
    last_job: str = ""
    job_end: str = ""

    @property
    def id(self) -> str:
        """Return what the commands call the ticket: ``3`` for a row, ``3.1`` inside one."""
        return f"{self.row}.{self.part}" if self.part else str(self.row)

    @property
    def label(self) -> str:
        """Return what a message calls the ticket, such as ``row 3`` or ``ticket 3.1``."""
        return _name(self.id)

    @property
    def folder(self) -> Path:
        """Return the worktree of the ticket."""
        return Path(self.worktree)

    @property
    def stem(self) -> str:
        """Return the name of the handoff note, which the step record of a row shares."""
        return f"{self.row:02d}{f'.{self.part}' if self.part else ''}-{self.name}.md"

    @property
    def record(self) -> str:
        """Return the file name of the step record, which the tickets of one row share."""
        return f"{self.row:02d}-{self.row_name}.md" if self.part else self.stem

    @property
    def note(self) -> Path:
        """Return the handoff note in the worktree of the ticket."""
        return self.folder / HANDOFFS / self.stem

    def waits_on(self) -> str:
        """Return what a paused ticket waits for."""
        return f"job {self.job}" if self.job else f"`{self.until}`"

    def over(self) -> tuple[bool | None, str]:
        """Return whether the wait is over, and what was seen.

        ``None`` means that the question could not be answered. It is never read as "over",
        because a scheduler that does not answer for a minute has not finished the job.
        """
        if not self.until:
            return self._job_over()
        command = shlex.split(self.until)
        try:
            done = subprocess.run(
                command, cwd=self.folder, capture_output=True, text=True, check=False, timeout=60
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return None, f"`{shlex.join(command)}` could not run ({exc})"
        return done.returncode == 0, f"`{self.until}` exits {done.returncode}"

    def _job_over(self) -> tuple[bool | None, str]:
        """Return whether the job has left the queue or stands in it in a state that is an end."""
        states, problem = scheduler.Slurm().queued(self.job)
        if states is None:
            return None, f"squeue did not answer ({problem})"
        if any(state not in scheduler.ENDED for state in states):
            return False, f"job {self.job} is {' '.join(states)}"
        listed = f"listed as {' '.join(states)}" if states else "no longer in the queue"
        return True, f"job {self.job} is {listed}"

    def ended(self) -> scheduler.JobEnd:
        """Return how the job of the wait ended, as the scheduler's own record states it."""
        states, _ = scheduler.Slurm().queued(self.job)
        return scheduler.Slurm().end(self.job, states)


@dataclass
class Run:
    """A goal over some rows, with the budget that ends it."""

    goal: str
    rows: list[int]
    turns: int
    hours: float
    started: float
    used: int = 0
    verdict: str = ""

    def spent(self) -> str:
        """Return which part of the budget is spent, or ``""``."""
        if self.used >= self.turns:
            return f"{self.used} of {self.turns} turns are used"
        if self.elapsed >= self.hours:
            return f"{self.elapsed:.1f} of {self.hours:g} hours have passed"
        return ""

    @property
    def elapsed(self) -> float:
        """Return the hours since the run was opened."""
        return (time.time() - self.started) / 3600

    def line(self) -> str:
        """Return the ``/goal`` line that a person pastes or passes to ``claude -p``."""
        rows = ", ".join(str(n) for n in self.rows)
        left = max(self.turns - self.used, 1)
        return (
            f"/goal {self.goal} Work as the lead of a run (docs/rules/sequencing.md 5.12, /work "
            f"section 2) on the rows {rows} of docs/plan/PLAN.md. Each turn starts with "
            "`python3 tools/tickets.py next`, does what it prints, and ends with "
            "`python3 tools/tickets.py check`. The goal is met when the latest output of that "
            "check in this conversation opens with RUN DONE, RUN WAITS or RUN SPENT, and not "
            f"while it opens with RUN CONTINUES. Or stop after {left} turns."
        )


@dataclass
class Situation:
    """What the rows of a run need now, sorted by who can give it."""

    dispatch: list[str] = field(default_factory=list)
    agent: list[str] = field(default_factory=list)
    user: list[str] = field(default_factory=list)
    held: list[str] = field(default_factory=list)
    open_rows: list[int] = field(default_factory=list)
    accept: list[str] = field(default_factory=list)  # it holds up nothing (5.8)


class Tickets:
    """The tickets and the run of one repository, seen from its main checkout."""

    def __init__(self, root: Path) -> None:
        self.root = main_checkout(root)

    # -- the files ---------------------------------------------------------------------

    def all(self) -> list[Ticket]:
        """Return every ticket, by row."""
        found = []
        for path in (self.root / TICKETS).glob("*.json"):
            try:
                found.append(Ticket(**json.loads(path.read_text(encoding="utf-8"))))
            except (ValueError, TypeError) as exc:
                raise TicketError(f"{path} cannot be read: {exc}") from exc
        return sorted(found, key=lambda t: (t.row, t.part))

    def find(self, row: int | str, *states: str) -> Ticket:
        """Return the ticket of *row*, and refuse one that is in none of *states*."""
        for ticket in self.all():
            if ticket.id == str(row):
                if states and ticket.state not in states:
                    which = ticket.label if ticket.part else f"the ticket of row {row}"
                    raise TicketError(f"{which} is {ticket.state}, not {' or '.join(states)}")
                return ticket
        raise TicketError(f"{_name(row)} has no ticket; `tickets.py start {row}` makes one")

    def save(self, ticket: Ticket) -> None:
        """Write one ticket. Each has a file of its own, so two agents never write one file."""
        values = asdict(ticket)
        if not ticket.part:  # the file of a whole row is what it was before rows held tickets
            values = {k: v for k, v in values.items() if k not in ("part", "row_name", "commit")}
        write_json(self.root / TICKETS / f"{ticket.id}.json", values)

    def run(self) -> Run | None:
        """Return the open run, or ``None``."""
        path = self.root / RUN
        if not path.is_file():
            return None
        try:
            return Run(**json.loads(path.read_text(encoding="utf-8")))
        except (ValueError, TypeError) as exc:
            raise TicketError(f"{path} cannot be read: {exc}") from exc

    def save_run(self, run: Run) -> None:
        """Write the run."""
        write_json(self.root / RUN, asdict(run))

    # -- the plan ----------------------------------------------------------------------

    def plan(self) -> step_record.Parallel:
        """Return the plan of the main checkout with its records, as the step tools read it."""
        return step_record.Parallel(step_record.StepRecords(self.root))

    @staticmethod
    def rows(plan: step_record.Parallel) -> dict[int, plan_steps.StepRow]:
        """Return the rows of the Steps table."""
        return plan.table.rows if plan.table is not None else {}

    def in_work(self, plan: step_record.Parallel) -> set[int]:
        """Return the rows in work: an open record in any worktree, or a ticket not ended."""
        records = {r.number for r, _ in plan.records.running(everywhere=True)}
        return records | {t.row for t in self.all() if t.state != ENDED}

    @staticmethod
    def parts(plan: step_record.Parallel, row: int) -> list[plan_steps.TicketRow]:
        """Return the tickets into which the plan breaks *row* down, or none."""
        return plan.table.breakdown.of(row) if plan.table is not None else []

    def planned(self, plan: step_record.Parallel, ident: int | str) -> plan_steps.StepRow | None:
        """Return the line of the plan for a row or for a ticket inside one, or ``None``."""
        row, part = _split(ident)
        if not part:
            return self.rows(plan).get(row)
        return next((t for t in self.parts(plan, row) if t.part == part), None)

    def importance(self, ticket: Ticket) -> str:
        """Return ``marginal`` or ``important``: how much an error in *ticket* would matter.

        This is the one place to ask, for a whole row and for a ticket inside one. A row that
        holds an important ticket is important when it closes, because its check covers that
        ticket's work. Whatever the plan does not state, or states wrongly, is important.

        The plan of the lead and that of the worktree may differ, and the stricter one counts:
        a ticket may become important at any time, and its agent does not lower it. A mark
        counts only while the user's approval, recorded in the lead's plan, fits both.
        """
        marked = all(
            self._weight(plan, ticket) == plan_steps.MARGINAL and self.approved(plan, ticket.row)
            for plan in self._plans(ticket)
        )
        return plan_steps.MARGINAL if marked else plan_steps.IMPORTANT

    def _plans(self, ticket: Ticket) -> list[step_record.Parallel]:
        """Return the plan of the lead, and that of the worktree of *ticket* while it exists."""
        there = [ticket.folder] if ticket.folder.is_dir() else []
        return [step_record.Parallel(step_record.StepRecords(r)) for r in (self.root, *there)]

    def approved(self, plan: step_record.Parallel, row: int) -> bool:
        """Return whether the user approved the marginal work of *row* as *plan* states it now."""
        if plan.table is None or row not in plan.table.rows:
            return False
        return step_record.approved_breakdowns(self.root).get(row) == (
            plan.table.breakdown_hash(row)
        )

    def _weight(self, plan: step_record.Parallel, ticket: Ticket) -> str:
        """Return the importance that *plan* gives to *ticket*."""
        line = self.planned(plan, ticket.id)
        inside = [] if ticket.part else self.parts(plan, ticket.row)
        gaps = plan.ticket_gaps(ticket.row)
        if line is None or line.importance_problem or gaps:
            return plan_steps.IMPORTANT
        if any(t.importance != plan_steps.MARGINAL for t in inside):
            return plan_steps.IMPORTANT
        return line.importance

    def _stated(self, ticket: Ticket, line: plan_steps.StepRow) -> str:
        """Return the importance for a brief, with the reason when a mark does not count."""
        weight = self.importance(ticket)
        if weight == line.importance:
            return line.importance_label
        if self._weight(self.plan(), ticket) == plan_steps.MARGINAL:
            return f"{weight}, because the user has not approved the mark marginal of the plan"
        return weight

    def busy(
        self, plan: step_record.Parallel, beside: str = "", coming: list[str] | None = None
    ) -> list[str]:
        """Return what holds a place under the cap, without *beside* and with *coming* too.

        Each ticket that has not ended holds one place. A row in work with no such ticket holds
        one too, until its next ticket takes that place.
        """
        coming = coming or []
        asked = [beside, *coming] if beside else coming
        active = [t for t in self.all() if t.state != ENDED]
        rows = self.in_work(plan) - {t.row for t in active}
        rows -= {_split(i)[0] for i in asked}
        held = {*(t.id for t in active), *map(str, rows), *coming}
        return sorted(held - {beside}, key=_split)

    # -- the tickets inside a row --------------------------------------------------------

    def home(self, row: plan_steps.StepRow) -> Ticket:
        """Return the worktree and the branch of a row, as the ticket that closes it has them."""
        names = [t.row_name for t in self.all() if t.row == row.number and t.part]
        name = names[0] if names else short_name(row.step)
        folder = self.root / WORKTREES / f"{row.number}-{name}"
        return Ticket(row.number, name, f"step/{row.number}-{name}", str(folder))

    def opened(self, row: plan_steps.StepRow) -> bool:
        """Return whether a ticket opened the row: its worktree holds its record."""
        home = self.home(row)
        return (home.folder / step_record.FOLDER / home.record).is_file()

    def joined(self, ticket: Ticket) -> bool:
        """Return whether the branch of the row holds the commit that ended *ticket*."""
        if ticket.state != ENDED or not ticket.commit:
            return False
        branch = f"step/{ticket.row}-{ticket.row_name}"
        return not git(self.root, "merge-base", "--is-ancestor", ticket.commit, branch).returncode

    def unfinished(self, plan: step_record.Parallel, row: int) -> list[str]:
        """Return the tickets of a row that have not ended and joined its branch, or none.

        A ticket that was started counts also when the plan no longer lists it.
        """
        held = {t.id: t for t in self.all() if t.row == row and t.part}
        known = {*held, *(t.id for t in self.parts(plan, row))}
        return sorted((i for i in known if i not in held or not self.joined(held[i])), key=_split)

    def reasons(self, plan: step_record.Parallel, row: int | str) -> list[str]:
        """Return why *row* may not be in work now, or none.

        ``step_record.py`` counts the open records. A reopened ticket has a settled record, so
        its place under the cap and its folders are counted here.
        """
        number, part = _split(row)
        found = plan.reasons(number)
        if found:
            return found
        others = self.busy(plan, str(row))
        if len(others) >= plan.cap:
            listed = ", ".join(others)
            return [f"row(s) {listed} are in work, and {step_record.CAP_FILE} allows {plan.cap}"]
        beside = [str(n) for n in sorted(self.in_work(plan) - {number})]
        if part:  # a ticket keeps its folders until the branch of the row holds its work
            siblings = [t for t in self.all() if t.row == number and t.part not in (0, part)]
            beside += [t.id for t in siblings if not self.joined(t)]
        return [
            f"{_name(row)} and {_name(other)} both change {', '.join(shared)}"
            for other in beside
            if (shared := self.shared(plan, row, other))
        ]

    def shared(self, plan: step_record.Parallel, first: int | str, second: int | str) -> list[str]:
        """Return the folders that two rows, or two tickets of one row, both change.

        A row in work holds all its folders until it closes, whichever of its tickets runs, so
        a ticket is compared with another row by the folders of its own row.
        """
        if _split(first)[0] != _split(second)[0]:
            first, second = _split(first)[0], _split(second)[0]
        one, two = self.planned(plan, first), self.planned(plan, second)
        return plan_steps.shared_folders(one.touches if one else None, two.touches if two else None)

    def merged(self, ticket: Ticket) -> bool:
        """Return whether the main checkout holds the ticket's latest handoff note.

        The note changes each time a ticket ends, so equal text means that the branch arrived,
        by a merge or by a squash. A deleted branch counts as merged when the note is here.
        """
        here = self.root / HANDOFFS / ticket.stem
        if not here.is_file():
            return False
        there = git(self.root, "show", f"{ticket.branch}:{HANDOFFS}/{ticket.stem}")
        return there.returncode != 0 or there.stdout == here.read_text(encoding="utf-8")

    def may_merge(self, row: plan_steps.StepRow | None) -> bool:
        """Return whether the user allowed the lead to merge this row (session zero, 3.2).

        The answer in ``docs/plan/README.md`` counts when the user signed it, which the
        approval of the plan does for the answer as it reads then.
        """
        return step_record.may_merge(self.root) and row is not None and not row.load_bearing

    def chain(self, ident: str) -> str:
        """Return how a row or a ticket helps, up to the user's words for the end goal (5.12).

        A row states its chain in **At a glance** and **Overview**, and a ticket in its own line.
        A ticket that need not state a user, and does not, is followed through its row, and the
        text says so.
        """
        from plan_map import PlanOverview

        plan = self.plan()
        line = self.planned(plan, ident)
        if line is None or plan.table is None:
            raise TicketError(f"the plan has no {_name(ident)}")
        if gaps := plan.ticket_gaps(line.number):
            raise TicketError(
                f"the chain of {_name(ident)} cannot be read:\n  " + "\n  ".join(gaps)
            )
        breakdown = plan.table.breakdown
        unnamed = isinstance(line, plan_steps.TicketRow) and not line.users
        way, stop = breakdown.path(str(line.number) if unnamed else ident)
        if stop:
            raise TicketError(f"the chain of {_name(ident)} does not reach the end goal: {stop}")
        shown = PlanOverview(self.root)
        text = [f"How {_name(ident)} helps the end goal:"]
        for step in [ident, *way[:-1]] if unnamed else way[:-1]:
            text += self._link_text(plan, shown, step)
        settles = next((p.settles for p in shown.parts if p.name == way[-1]), "")
        text += [
            f"- The part '{way[-1]}' of the end goal settles: {settles or 'not stated'}",
            f'- The end goal, in the words of {plan_steps.GOAL_FILE}: "{breakdown.goal}"',
            "The names and the links were checked. Whether each claim is true was not: the plan "
            "critic and the user judge that.",
        ]
        return "\n".join(text)

    def _link_text(self, plan: step_record.Parallel, shown: PlanOverview, ident: str) -> list[str]:
        """Return the lines of one row or ticket in a chain."""
        line = self.planned(plan, ident)
        if isinstance(line, plan_steps.TicketRow):
            why = (
                "a marginal ticket need not"
                if line.importance == plan_steps.MARGINAL
                else "the table is older than its chain columns"
            )
            return [
                f"- Ticket {ident} produces: {line.step}",
                f"    Without it: {line.lost or f'not stated ({why})'}",
                "    Used by: "
                + (line.users or f"not stated ({why}). It is a part of row {line.number}"),
            ]
        row = self.rows(plan)[int(ident)]
        glance = shown.glance.get(row.number)
        return [
            f"- Row {ident} produces: {glance.plain if glance else row.step}",
            f"    Why it is needed: {glance.why if glance else 'not stated'}",
            f"    How it helps: {glance.helps if glance else 'not stated'}",
            f"    Used by: the part '{shown.part_of.get(row.number, '')}' of the end goal",
            f"    State: {row.label}",
        ]

    # -- what comes next ---------------------------------------------------------------

    def situation(self, run: Run | None) -> Situation:
        """Sort what the rows of the run need into the agent's part and the user's part."""
        plan, now = self.plan(), Situation()
        rows = self.rows(plan)
        wanted = [n for n in (run.rows if run else sorted(rows)) if n in rows]
        wanted = [n for n in wanted if rows[n].status != "dropped"]
        now.open_rows = [n for n in wanted if not rows[n].settled]
        tickets = {t.id: t for t in self.all()}
        for ticket in tickets.values():
            self._place(ticket, rows.get(ticket.row), now)
        running = {r.number for r, _ in plan.records.running(everywhere=True)}
        approved = step_record.plan_approved(self.root)
        if now.open_rows and not approved:
            now.user.append("docs/plan/PLAN.md is not approved (/plan-project).")
        for number in now.open_rows:
            row = rows[number]
            if str(number) in tickets and (late := self._late(plan, number)):
                now.user.append(late)
            if str(number) in tickets or not approved:
                continue
            if number in running and not self.opened(row):
                now.agent.append(f"Row {number} is in work without a ticket: finish it.")
            elif row.record is not None:
                now.user.append(self._result(row))
            elif waits := row.waits_for(rows):
                now.held.append(f"Row {number} waits for {_rows(waits)}.")
            elif row.kind != "setup" and not row.registered:
                now.user.append(
                    f"Row {number} states no registration: write its record with "
                    "/register-step, and the user approves it (5.8)."
                )
            elif gaps := plan.ticket_gaps(number):
                now.held.append(f"Row {number}: {' '.join(gaps)}")
            elif left := self.unfinished(plan, number):
                for part in self.parts(plan, number):
                    if part.id in tickets:
                        continue
                    if before := [i for i in part.wait_ids if i in left]:
                        now.held.append(f"Ticket {part.id} waits for {_names(before)}.")
                    else:
                        self._offer(plan, part.id, now)
            else:
                self._offer(plan, str(number), now)
        if run is not None and not (now.open_rows or now.agent or now.user):
            now.agent += self._unproven()
        now.accept = [line for number in wanted if (line := self._to_accept(rows[number], tickets))]
        return now

    def _to_accept(self, row: plan_steps.StepRow, tickets: dict[str, Ticket]) -> str:
        """Return how the user accepts the ``confirmed`` record of *row*, or ``""``.

        The record of a row that ended and is not merged yet is read in its worktree.
        """
        record, when = row.record, ""
        ticket = tickets.get(str(row.number))
        if record is None and ticket is not None and ticket.state == ENDED:
            found = step_record.StepRecords(ticket.folder).all()
            record = next((r for r in found if r.number == row.number), None)
            when = " after the merge"
        if record is None or record.state != "awaiting acceptance" or record.verdict != "confirmed":
            return ""
        return (
            f"Row {row.number}: {record.name} is confirmed, and the user reads and accepts it"
            f'{when} with `python3 tools/step_record.py accept {row.number} --by "<name>"`.'
        )

    def _offer(self, plan: step_record.Parallel, ident: str, now: Situation) -> None:
        """Dispatch a row or a ticket whose waits are over, or say what holds it."""
        label = _name(ident).capitalize()
        if reasons := self.reasons(plan, ident):
            now.held.append(f"{label}: {'; '.join(reasons)}.")
        elif len(self.busy(plan, ident, now.dispatch)) >= plan.cap:
            now.held.append(f"{label} waits for a place: the cap is {plan.cap}.")
        elif clash := [n for n in now.dispatch if self.shared(plan, ident, n)]:
            now.held.append(f"{label} shares a folder with {_name(clash[0])}.")
        else:
            now.dispatch.append(ident)

    def unapproved(self, run: Run | None) -> list[str]:
        """Return the open marginal work whose breakdown the user has not approved (3.2)."""
        plan = self.plan()
        if plan.table is None or not step_record.plan_approved(self.root):
            return []
        return [
            f"{', '.join(names)}: counts as important, with the full check, and a review unless "
            "the row is a setup row. The run goes on. Tell the user once; they may "
            "approve the mark in this checkout with "
            f'`python3 tools/step_record.py approve breakdown --row {number} --by "<name>"`.'
            for number, row in sorted(plan.table.rows.items())
            if (run is None or number in run.rows)
            and row.status != "dropped"
            and not row.settled
            and (names := plan.table.marked_marginal(number))
            and not self.approved(plan, number)
        ]

    def _late(self, plan: step_record.Parallel, row: int) -> str:
        """Return what to say of tickets that came into the plan after their row had started."""
        held = {t.id for t in self.all()}
        left = [t.id for t in self.parts(plan, row) if t.id not in held]
        if not left:
            return ""
        return (
            f"The plan lists {_names(left)}, and row {row} was already given to one agent. Such "
            "work is a new row, or its line is removed."
        )

    def _place(self, ticket: Ticket, row: plan_steps.StepRow | None, now: Situation) -> None:
        """Add what one ticket needs to *now*."""
        label, who = ticket.label.capitalize(), ticket.agent or "no agent recorded"
        if ticket.state == WORKING:
            now.agent.append(
                f"{label} is with its agent ({who}). When that agent is not running, wake it: "
                f"`python3 tools/tickets.py wake {ticket.id}` prints the message."
            )
        elif ticket.state == WAITING:
            over, seen = ticket.over()
            now.agent.append(
                f"{label}: the wait is over ({seen}). `python3 tools/tickets.py wake {ticket.id}`"
                if over
                else f"{label} waits ({seen}). Keep one `python3 tools/tickets.py watch` running "
                "in the background, and do not poll."
            )
        elif ticket.state == ASKING:
            now.user.append(
                f"{label} asks: {ticket.question} Record the user's words with "
                f'`python3 tools/tickets.py answer {ticket.id} "<their words>"`.'
            )
        elif ticket.part:
            closing = any(t.id == str(ticket.row) for t in self.all())
            if not closing and not self.joined(ticket):
                now.agent.append(
                    f"{label} ended on {ticket.branch}. Read its handoff note, then "
                    f"`python3 tools/tickets.py join {ticket.id}` merges it into the branch of "
                    f"row {ticket.row}, which needs no answer of the user."
                )
        elif not self.merged(ticket):
            if self.may_merge(row) and (gaps := self._unreviewed(ticket, ticket.branch)):
                now.agent.append(
                    f"{label} ended on {ticket.branch}, and it is not merged: {'; '.join(gaps)}. "
                    f"For the review, run `python3 tools/tickets.py reopen {ticket.id} --reason "
                    '"It needs a review"`.'
                )
            elif self.may_merge(row):
                now.agent.append(
                    f"{label} ended on {ticket.branch}. The user allowed the merge: read its "
                    "handoff note, merge its pull request, or its branch where there is no "
                    "remote, and bring this checkout up to date."
                )
            else:
                now.user.append(f"{label} ended on {ticket.branch}, which the user merges.")
        elif row is not None and not row.settled and row.record is not None:
            now.user.append(self._result(row))

    def _unproven(self) -> list[str]:
        """Return what is missing before a run whose rows are all settled is done, or none.

        Each row passed in its own worktree, which does not show that they work together. The
        full form is slow, so it is not run here, where every turn passes: its recorded answer
        counts, and only for the commit that the files of this checkout are now.
        """
        how = (
            "Run `python3 tools/tickets.py verify` as a background command with the longest "
            "timeout, and do not poll."
        )
        settled = "Every row is settled, and the full `python3 tools/verify.py`"
        commit = clean_commit(self.root)
        if not commit:
            return [
                f"{settled} judges a commit, but this checkout holds changes that are not "
                f"committed. Commit or restore them. {how}"
            ]
        try:
            proof = json.loads((self.root / PROOF).read_text(encoding="utf-8"))
            judged, passed, said = proof["commit"], proof["passed"], proof["said"]
        except FileNotFoundError:
            return [f"{settled} has not run here. {how}"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return [f"{settled} has no answer that can be read ({exc!r}). {how}"]
        if judged != commit:
            return [f"{settled} has not run on the present commit {commit[:10]}. {how}"]
        if passed is not True:
            return [
                f"{settled} has not passed on commit {commit[:10]}: {said}. Its output is in "
                f"{PROOF_OUTPUT}. Correct the cause, and not the check: reopen the ticket whose "
                "work it is, or tell the user when it is no ticket's. After a cause outside the "
                "files, or a run that was cut off, run `python3 tools/tickets.py verify` again."
            ]
        return []

    @staticmethod
    def _result(row: plan_steps.StepRow) -> str:
        """Return what the user does with a record that holds up other rows."""
        record = row.record
        if record is not None and record.state == "closed":
            return f"Row {row.number} is a dead end: a planning session decides (5.8)."
        state = record.state if record is not None else "not started"
        verdict = record.verdict if record is not None else ""
        return f"Row {row.number} is {state} ({verdict or 'no verdict'}): the user reads it (5.8)."

    def verdict(self, run: Run) -> tuple[str, list[str]]:
        """Return the state of the run and the lines that explain it."""
        now = self.situation(run)
        todo = [f"Dispatch {_names(now.dispatch)}."] if now.dispatch else []
        if not now.open_rows and not now.agent and not now.user:
            return "DONE", [
                f"Every row of the run is settled: {_rows(run.rows)}.",
                "The full `python3 tools/verify.py` passed on the present commit.",
            ]
        if run.spent():
            return "SPENT", [f"{run.spent()}.", *todo, *now.agent, *now.user, *now.held]
        if todo or now.agent:
            return "CONTINUES", [*todo, *now.agent]
        return "WAITS", [*now.user, *now.held, *now.accept]

    def summary(self) -> str | None:
        """Return one paragraph for the SessionStart hook, or ``None`` without an open run."""
        try:
            run = self.run()
            if run is None or run.verdict == "DONE":
                return None
            states = ", ".join(f"{t.label} {t.state}" for t in self.all()) or "no ticket yet"
        except TicketError as exc:
            return f"The state of the unattended run cannot be read: {exc}."
        return (
            f"A run is open on {_rows(run.rows)} ({run.used} of {run.turns} turns used): "
            f"{states}. `python3 tools/tickets.py next` states what the lead does now "
            "(sequencing.md 5.12)."
        )

    def reopened_in(self, folder: Path) -> str:
        """Return the record of the ticket in *folder* that is reopened and in work, or ``""``."""
        for t in self.all():
            if t.reopened and t.state != ENDED and t.folder.resolve() == folder.resolve():
                return t.record
        return ""

    # -- the commands of the lead ------------------------------------------------------

    def open_run(self, goal: str, rows: list[int], turns: int, hours: float) -> Run:
        """Open a run on *rows* and on every row that they wait for."""
        table = self.rows(self.plan())
        todo = list(rows) or [n for n, row in table.items() if row.status != "dropped"]
        unknown = [n for n in todo if n not in table]
        if unknown or not todo:
            raise TicketError(f"the plan has no {_rows(unknown) if unknown else 'row to run'}")
        wanted: set[int] = set()
        while todo:
            number = todo.pop()
            if number not in wanted and number in table:
                wanted.add(number)
                todo += table[number].blocked_by
        if turns < 1 or hours <= 0:
            raise TicketError("the budget of a run is at least one turn and more than no time")
        text = " ".join(goal.split())
        text += "" if text.endswith((".", "!", "?")) else "."
        run = Run(text, sorted(wanted), turns, hours, time.time())
        if len(run.line()) > 4000:
            raise TicketError("the goal is too long: a /goal line holds 4,000 characters")
        self.save_run(run)
        return run

    def _within_budget(self) -> None:
        run = self.run()
        if run is not None and run.spent():
            raise TicketError(f"the budget of the run is spent: {run.spent()}")

    def start(self, number: int | str) -> Ticket:
        """Make the worktree, the branch, the locked record and the handoff note of a row."""
        self._within_budget()
        plan = self.plan()
        row = self.rows(plan).get(_split(number)[0])
        if row is None:
            raise TicketError(f"the plan has no row {_split(number)[0]}")
        if any(t.id == str(number) for t in self.all()):
            raise TicketError(f"{_name(number)} has a ticket; a follow-up is `tickets.py reopen`")
        if reasons := self._inside(plan, row, number) or self.reasons(plan, number):
            raise TicketError(f"{_name(number)} cannot start now: {'; '.join(reasons)}")
        dirty = git(self.root, "status", "--porcelain", "--", "docs/plan", "memory")
        if dirty.returncode != 0 or dirty.stdout.strip():
            raise TicketError(
                "docs/plan or memory holds changes that are not committed, and a worktree is "
                f"cut from the last commit:\n{dirty.stdout or dirty.stderr}"
            )
        line = self.planned(plan, number)
        if isinstance(line, plan_steps.TicketRow):
            ticket = self._cut(row, line)
        else:
            line, ticket = row, self.home(row) if self.opened(row) else self._open(row)
        ticket.note.parent.mkdir(parents=True, exist_ok=True)
        ticket.note.write_text(
            HANDOFF.format(label=ticket.label, title=line.step), encoding="utf-8"
        )
        self.save(ticket)
        return ticket

    def _inside(
        self, plan: step_record.Parallel, row: plan_steps.StepRow, ident: int | str
    ) -> list[str]:
        """Return why the breakdown of *row* does not let *ident* start now, or none."""
        if gaps := plan.ticket_gaps(row.number):
            return gaps
        left = self.unfinished(plan, row.number)
        if not _split(ident)[1]:
            if not left:
                return []
            return [f"it holds tickets, and it closes after they have joined it: {', '.join(left)}"]
        line = self.planned(plan, ident)
        if not isinstance(line, plan_steps.TicketRow):
            return [f"'## Tickets' of {step_record.PLAN_FILE} does not list it"]
        if any(t.id == str(row.number) for t in self.all()):
            return [
                f"row {row.number} is with one agent already. A follow-up is `tickets.py reopen "
                f"{row.number}`, and other work is a new row"
            ]
        running = {r.number for r, _ in plan.records.running(everywhere=True)}
        if row.number in running and not self.opened(row):
            return [f"row {row.number} is in work without a ticket"]
        before = [i for i in line.wait_ids if i in left]
        return [f"it waits for {_names(before)}"] if before else []

    def _cut(self, row: plan_steps.StepRow, line: plan_steps.TicketRow) -> Ticket:
        """Cut the worktree of a ticket from the branch of its row, and open the row first.

        The locked record is committed on the branch of the row, so that every ticket has the
        same copy of it and none writes it.
        """
        home = self.home(row)
        if not self.opened(row):
            self._open(row)
            record = f"{step_record.FOLDER}/{home.record}"
            title = f"chore(plan): lock the record of row {row.number} for its tickets"
            git(home.folder, "add", "--", record)
            kept = git(home.folder, "commit", "-q", "-m", title, "--", record)
            if kept.returncode != 0:
                self._undo(home)
                raise TicketError(
                    f"the record of row {row.number} could not be committed: "
                    f"{(kept.stdout + kept.stderr).strip()}"
                )
        name = short_name(line.step)
        folder = self.root / WORKTREES / f"{line.id}-{name}"
        branch = f"step/{line.id}-{name}"
        ticket = Ticket(row.number, name, branch, str(folder), part=line.part, row_name=home.name)
        made = git(self.root, "worktree", "add", "-q", "-b", branch, str(folder), home.branch)
        if made.returncode != 0:
            raise TicketError(f"git could not make the worktree: {made.stderr.strip()}")
        self._link(folder)
        return ticket

    def _undo(self, ticket: Ticket) -> None:
        """Remove a worktree and a branch that were made a moment ago and hold no work."""
        git(self.root, "worktree", "remove", "--force", ticket.worktree)
        git(self.root, "branch", "-D", ticket.branch)

    def _link(self, folder: Path) -> None:
        """Give a worktree the untracked ``.local`` folder of the main checkout."""
        if not (folder / ".local").exists():
            (folder / ".local").symlink_to(self.root / ".local", target_is_directory=True)

    def _open(self, row: plan_steps.StepRow) -> Ticket:
        """Make the worktree, the branch and the locked record of a row."""
        ticket = self.home(row)
        number, name, folder = row.number, ticket.name, ticket.folder
        made = git(self.root, "worktree", "add", "-q", "-b", ticket.branch, str(folder), "HEAD")
        if made.returncode != 0:
            raise TicketError(f"git could not make the worktree: {made.stderr.strip()}")
        tool = [sys.executable, str(folder / "tools" / "step_record.py"), "--root", str(folder)]
        locked = subprocess.run(
            [*tool, "new", str(number), name, "--from-plan"],
            capture_output=True,
            text=True,
            check=False,
        )
        if locked.returncode != 0:
            self._undo(ticket)
            raise TicketError(f"row {number} has no locked record: {locked.stdout.strip()}")
        self._link(folder)
        return ticket

    def join(self, ident: int | str) -> str:
        """Merge the commit that ended a ticket into the branch of its row.

        Only the lead joins, one ticket after the other, so parallel tickets never write the
        branch of the row. The commit that ``end`` checked is merged, and nothing after it.
        """
        ticket = self.find(ident, ENDED)
        if not ticket.part:
            raise TicketError(f"row {ident} is merged by its pull request, and not joined")
        row = self.rows(self.plan()).get(ticket.row)
        if row is None:
            raise TicketError(f"the plan has no row {ticket.row}")
        if any(t.id == str(ticket.row) for t in self.all()):
            raise TicketError(f"row {ticket.row} is with one agent already, so nothing joins it")
        home = self.home(row)
        if self.joined(ticket):
            return f"{ticket.label.capitalize()} is in {home.branch} already."
        if gaps := self._unreviewed(ticket, ticket.commit):
            raise TicketError(
                f"{ticket.label} does not join: {'; '.join(gaps)}. For the review, run `python3 "
                f'tools/tickets.py reopen {ticket.id} --reason "It needs a review"`'
            )
        on = git(home.folder, "branch", "--show-current") if home.folder.is_dir() else None
        if on is None or on.stdout.strip() != home.branch:
            raise TicketError(f"{home.worktree} is not a worktree on the branch {home.branch}")
        status = git(home.folder, "status", "--porcelain")
        if status.returncode != 0 or status.stdout.strip():
            raise TicketError(
                f"{home.worktree} holds changes, and only joined tickets write there:\n"
                f"{status.stdout or status.stderr}"
            )
        title = f"Join ticket {ticket.id} into row {ticket.row}"
        done = git(home.folder, "merge", "-q", "--no-ff", "-m", title, ticket.commit)
        if done.returncode != 0:
            files = git(home.folder, "diff", "--name-only", "--diff-filter=U").stdout.split()
            if files == [str(step_record.PLAN_FILE)] and self._questions(home.folder, ticket):
                done, files = git(home.folder, "commit", "-q", "-m", title), []
        if done.returncode != 0:
            git(home.folder, "merge", "--abort")
            raise TicketError(
                f"{ticket.label} does not join ({', '.join(files) or done.stderr.strip()}), and "
                f"the branch of the row is as it was. Its agent settles it: `python3 "
                f'tools/tickets.py reopen {ticket.id} --reason "Merge {home.branch} into your '
                'branch and settle the conflict"`'
            )
        return f"{ticket.label.capitalize()} is in {home.branch}. Run `next`."

    def brief(self, ticket: Ticket) -> str:
        """Return the prompt of the agent that gets a new ticket."""
        plan = self.plan()
        row = self.rows(plan)[ticket.row]
        if ticket.part:
            return self._part_brief(plan, ticket, row)
        weight = self._stated(ticket, row)
        inside = [t for t in self.all() if t.row == ticket.row and t.part]
        closes = (
            f" The tickets {', '.join(t.id for t in inside)} did the work and have joined this "
            f"branch: read {', '.join(f'{HANDOFFS}/{t.stem}' for t in inside)}, run the "
            "done-condition of the row on the joined work, write and close its record, and queue "
            "the work that their notes leave."
            if inside
            else ""
        )
        blockers = [f"{HANDOFFS}/{t.stem}" for t in self.all() if t.row in row.blocked_by]
        read = f" Read first: {', '.join(blockers)}." if blockers else ""
        touches = ", ".join(row.touches or ()) or "no folder besides its own records"
        return (
            f"You own the ticket of row {ticket.row}: {row.step}. Done when: {row.done_when}. "
            f"Importance: {weight} (change-scope.md 3.2). "
            f"Budget: {row.budget or 'not stated'}. Work only in the worktree {ticket.worktree} "
            f"(branch {ticket.branch}): start each command with `cd {shlex.quote(ticket.worktree)}"
            f" &&` and give each file tool a path below it. Change only {touches}, the record "
            f"docs/plan/steps/{ticket.stem}, the handoff note {HANDOFFS}/{ticket.stem}, the logs "
            f"in memory/, review records in {REVIEWS}/, new items in docs/plan/queue.md and your "
            f"cells of the plan.{closes}{read} {RUNS_BRIEF} Follow .claude/agents/row-worker.md."
        )

    def _part_brief(
        self, plan: step_record.Parallel, ticket: Ticket, row: plan_steps.StepRow
    ) -> str:
        """Return the prompt of the agent that gets a ticket inside a row."""
        line = self.planned(plan, ticket.id)
        if not isinstance(line, plan_steps.TicketRow):
            raise TicketError(f"'## Tickets' of the plan no longer lists {ticket.label}")
        notes = [
            f"{HANDOFFS}/{t.stem}"
            for t in self.all()
            if t.id in line.wait_ids or (not t.part and t.row in row.blocked_by)
        ]
        read = f" Read first: {', '.join(notes)}." if notes else ""
        touches = ", ".join(path or "." for path in line.touches or ()) or "no folder"
        return (
            f"You own ticket {ticket.id}: {line.step}. Done when: {line.done_when}. "
            f"Importance: {self._stated(ticket, line)} (change-scope.md 3.2). It is one "
            f"ticket of row {row.number}: {row.step}. Budget: {row.budget or 'not stated'}, "
            f"which the tickets of the row share. Work only in the worktree {ticket.worktree} "
            f"(branch {ticket.branch}): start each command with `cd {shlex.quote(ticket.worktree)}"
            f" &&` and give each file tool a path below it. Change only {touches}, the logs in "
            f"memory/, review records in {REVIEWS}/ and the handoff note "
            f"{HANDOFFS}/{ticket.stem}. The registration in "
            f"docs/plan/steps/{ticket.record} holds for you: read it and do not write that file "
            "or the cells of the row, because the row is closed after its tickets. Write work "
            "that you leave for later into the handoff note, and not into docs/plan/queue.md."
            f"{read} {RUNS_BRIEF} Follow .claude/agents/row-worker.md."
        )

    @staticmethod
    def _questions(folder: Path, ticket: Ticket) -> bool:
        """Settle a conflict over the plan that only the tool caused, and say whether it did.

        ``ask`` adds each question at the end of one table, so the questions of two tickets
        always conflict. When the lines of its own questions are all that *ticket* changed in
        the plan, they go to the end of the table of the row. Any other change is left alone.
        """
        base = git(folder, "merge-base", "HEAD", ticket.commit).stdout.strip()
        shown = [
            git(folder, "show", f"{commit}:{step_record.PLAN_FILE}")
            for commit in (base, ticket.commit, "HEAD")
        ]
        if any(one.returncode != 0 for one in shown):
            return False
        before, after, ours = (one.stdout for one in shown)
        rest, old = _take_decisions(before, ticket.id)
        same, new = _take_decisions(after, ticket.id)
        if rest != same or new[: len(old)] != old:
            return False
        text = _add_decisions(ours, new[len(old) :])
        if text is None:
            return False
        (folder / step_record.PLAN_FILE).write_text(text, encoding="utf-8")
        return git(folder, "add", "--", str(step_record.PLAN_FILE)).returncode == 0

    def set_agent(self, row: int | str, agent: str) -> Ticket:
        """Record which agent owns the ticket."""
        ticket = self.find(row)
        ticket.agent = agent.strip()
        self.save(ticket)
        return ticket

    def wake(self, row: int | str) -> str:
        """Set a ticket to work again and return the message for its agent."""
        ticket = self.find(row, WORKING, WAITING)
        what = "Your turn ended while the ticket is open. Go on with the row."
        if ticket.state == WAITING:
            over, seen = ticket.over()
            if not over:
                raise TicketError(f"{ticket.label} still waits: {seen}")
            what = (
                f"The wait is over: {seen}. That does not say that it succeeded: read its output "
                "and its exit state first, then go on with the row."
            )
            if ticket.job:
                end = ticket.ended()
                ticket.last_job, ticket.job_end = ticket.job, end.stated or scheduler.UNKNOWN
                what = self._job_message(end)
        return self._resume(ticket, what)

    @staticmethod
    def _job_message(end: scheduler.JobEnd) -> str:
        """Return what the agent of a ticket is told about the end of its job."""
        said = end.text()
        said = said[0].upper() + said[1:]
        if end.completed:
            return (
                f"The wait is over. {said}. A completed job can still hold a wrong result: read "
                "its output first, then go on with the row."
            )
        if end.known:
            return (
                f"The wait is over, and the job did not complete. {said}. Read its log, finish "
                "the run as `failed` or `stopped` with `python3 tools/runs.py finish`, and record "
                "the attempt before anything else. Its output is not a result."
            )
        return (
            f"The wait is over, because the job left the queue. {said}. Nothing here says that "
            "it succeeded: read the exit code in its log and its output before you go on."
        )

    def _resume(self, ticket: Ticket, what: str) -> str:
        ticket.state, ticket.job, ticket.until, ticket.question = WORKING, "", "", ""
        self.save(ticket)
        to = ticket.agent or "the agent of this ticket"
        return (
            f"Send this to {to} with SendMessage. Only when that agent cannot be reached, give "
            "it to a new row-worker with the brief below, and record the new id with "
            f"`python3 tools/tickets.py agent {ticket.id} <agent id>`.\n\n"
            f"MESSAGE: {ticket.label.capitalize()}. {what} Close the turn with `tickets.py "
            f"end`, `pause` or `ask`.\n\nBRIEF: {self.brief(ticket)} An earlier agent worked here: "
            "read the record, the handoff note and `git log` of the branch first."
        )

    def answer(self, row: int | str, words: str) -> str:
        """Write the user's answer beside the question and wake the ticket that asked."""
        ticket = self.find(row, ASKING)
        plan = ticket.folder / step_record.PLAN_FILE
        text = plan.read_text(encoding="utf-8")
        start = f"| {_cell(ticket.question)} | {row} |"
        lines = text.split("\n")
        at = [i for i, line in enumerate(lines) if line.startswith(start) and line.endswith("|  |")]
        if not words.strip() or not at:
            raise TicketError(
                "the answer is empty"
                if at
                else f"{plan} holds no open question of {_name(row)} under Open decisions"
            )
        said = f"{_cell(words)} ({date.today().isoformat()})"
        lines[at[-1]] = lines[at[-1]].removesuffix("|  |") + f"| {said} |"
        plan.write_text("\n".join(lines), encoding="utf-8")
        question = ticket.question
        return self._resume(ticket, f'You asked: {question} The user answered: "{words.strip()}".')

    def reopen(self, row: int | str, reason: str) -> str:
        """Give follow-up work on an ended ticket to the agent that did the work."""
        self._within_budget()
        ticket = self.find(row, ENDED)
        if not reason.strip():
            raise TicketError("--reason states the follow-up")
        if not ticket.folder.is_dir():
            raise TicketError(
                f"the worktree is gone; `git worktree add {ticket.worktree} {ticket.branch}` "
                "brings it back while the branch exists. Otherwise the follow-up is a new row"
            )
        if ticket.part and any(t.id == str(ticket.row) for t in self.all()):
            raise TicketError(
                f"row {ticket.row} is with one agent already, who has the work of {ticket.label} "
                f"too: `tickets.py reopen {ticket.row}`, or a message while it is open"
            )
        if reasons := self.reasons(self.plan(), row):
            raise TicketError(f"{_name(row)} cannot reopen now: {'; '.join(reasons)}")
        ticket.reopened += 1
        note = ticket.note.read_text(encoding="utf-8").rstrip("\n")
        ticket.note.write_text(
            f"{note}\n\n## Reopened {date.today().isoformat()} ({ticket.reopened}): "
            f"{' '.join(reason.split())}\n\nTODO\n",
            encoding="utf-8",
        )
        return self._resume(
            ticket,
            f"The ticket is reopened: {reason.strip()} The locked registration stays as it is, "
            "and a correction of a closed record is a dated entry under Amendments. Bring the "
            "branch up to date first when it was merged."
            + (f" Yours follows step/{ticket.row}-{ticket.row_name}." if ticket.part else ""),
        )

    def verify(self) -> str:
        """Run the full form in the main checkout, record its answer, and return its output."""
        commit = clean_commit(self.root)
        if not commit:
            raise TicketError(
                f"{self.root} holds changes that are not committed, and the answer has to hold "
                "for a commit"
            )
        proof: dict[str, object] = {"commit": commit, "passed": False}
        # Written first, so that a run that is cut off leaves no earlier pass behind.
        write_json(self.root / PROOF, {**proof, "said": "it was started and has not ended"})
        problem, output = run_verify(self.root)
        (self.root / PROOF_OUTPUT).write_text(output + "\n", encoding="utf-8")
        write_json(self.root / PROOF, {**proof, "passed": not problem, "said": problem})
        if problem:
            raise TicketError(f"the full form on commit {commit[:10]}: {problem}\n{output}")
        return f"{output}\n\nThe pass is recorded for commit {commit[:10]}."

    def watch(self, minutes: float, every: float) -> list[str]:
        """Block until one wait is over, or until *minutes* have passed."""
        end = time.time() + minutes * 60
        unreadable = 0
        while True:
            waiting = [t for t in self.all() if t.state == WAITING]
            if not waiting:
                return ["No ticket waits for a job."]
            seen = [(t, *t.over()) for t in waiting]
            ready = [f"{t.label.capitalize()}: {text}. Wake it." for t, over, text in seen if over]
            if ready:
                return ready
            unreadable = unreadable + 1 if any(over is None for _, over, _ in seen) else 0
            run = self.run()
            if unreadable >= UNREADABLE_LIMIT or time.time() >= end or (run and run.spent()):
                return [f"{t.label.capitalize()} still waits: {text}." for t, _, text in seen]
            time.sleep(max(0.0, min(every, end - time.time())))

    # -- the commands of a ticket's agent ----------------------------------------------

    def pause(self, row: int | str, job: str, until: str) -> Ticket:
        """Set a ticket to wait, after one check that the wait can be read at all."""
        ticket = self.find(row, WORKING)
        if bool(job) == bool(until.strip()):
            raise TicketError("a wait is either --job <id> or --until <command>")
        if job:
            self._slurm(job)
        ticket.job, ticket.until = job, until.strip()
        over, seen = ticket.over()
        if over is None:
            raise TicketError(f"the wait cannot be read, so nothing would end it: {seen}")
        if over:
            raise TicketError(f"there is nothing to wait for: {seen}. Read the output and go on")
        ticket.state = WAITING
        self.save(ticket)
        return ticket

    def _slurm(self, job: str) -> None:
        """Refuse ``--job`` where the machine record does not state Slurm (6.6)."""
        try:
            record = json.loads((self.root / ENVIRONMENT).read_text(encoding="utf-8"))
            kind = record["scheduler"]["kind"]
        except (OSError, ValueError, KeyError, TypeError):
            kind = "not-verified"
        if kind != "slurm" or shutil.which("squeue") is None:
            raise TicketError(
                f"--job asks squeue, and this machine's scheduler is {kind}. Use --until with a "
                "command that exits 0 once the work is over, such as `test -f runs/<run>/DONE`"
            )
        if not scheduler.JOB_ID.match(job):
            raise TicketError(f"{job!r} is not a Slurm job id")

    def ask(self, row: int | str, question: str, needed_by: str) -> Ticket:
        """Write a question under Open decisions in the ticket's plan, and set it to wait."""
        ticket = self.find(row, WORKING)
        if not question.strip():
            raise TicketError("the question is empty")
        plan = ticket.folder / step_record.PLAN_FILE
        line = f"| {_cell(question)} | {row} | {_cell(needed_by)} |  |"
        text = _add_decisions(plan.read_text(encoding="utf-8"), [line])
        if text is None:
            raise TicketError(f"{plan} has no table under **Open decisions**")
        plan.write_text(text, encoding="utf-8")
        ticket.state, ticket.question = ASKING, " ".join(question.split())
        self.save(ticket)
        return ticket

    def end(self, row: int | str) -> Ticket:
        """Close a ticket whose result, note and commit exist and whose work passes the check.

        A ticket may already wait for this command itself, when its agent started the command
        in the background and paused in the same breath. Any other wait has to be over first.
        """
        ticket = self.find(row)
        if ticket.state != WAITING or ticket.until != END_WAIT:
            ticket = self.find(row, WORKING)
        missing = self._row_open(ticket)
        try:
            state = step_record.StepRecords(ticket.folder).find(ticket.row).state
        except LookupError as exc:
            state = str(exc)
        if not ticket.part and state not in ("closed", "awaiting acceptance"):
            missing.append(f"docs/plan/steps/{ticket.stem} is not settled ({state})")
        missing += [f"{HANDOFFS}/{ticket.stem}: {gap}" for gap in handoff_gaps(ticket.note)]
        status = git(ticket.folder, "status", "--porcelain")
        if status.returncode != 0 or status.stdout.strip():
            missing.append(f"changes are not committed:\n{status.stdout or status.stderr}")
        head = git(ticket.folder, "rev-parse", "HEAD").stdout.strip()
        missing += self._unreviewed(ticket, head)
        if not missing:  # both judge the files on disk, which are now the commit
            missing += self._numbers(ticket)
        if not missing:
            missing += self._unverified(ticket)
        if missing:
            raise TicketError(f"{_name(row)} does not end yet:\n  " + "\n  ".join(missing))
        # The check may take long, and in the background its agent pauses until it is over.
        ticket = self.find(row, WORKING, WAITING)
        ticket.state = ENDED
        if ticket.part:
            ticket.commit = head  # the commit that passed, whatever was committed meanwhile
        self.save(ticket)
        return ticket

    def _row_open(self, ticket: Ticket) -> list[str]:
        """Return what the tickets of a row and its record still ask for at ``end``, or none.

        A row does not end before its tickets, and a ticket does not write the record of its
        row, because the other tickets hold a copy of it.
        """
        if not ticket.part:
            left = self.unfinished(self.plan(), ticket.row)
            return [f"{_names(left)} of this row did not end and join it"] if left else []
        branch = f"step/{ticket.row}-{ticket.row_name}"
        range_ = f"{branch}...HEAD"
        done = git(ticket.folder, "diff", "--name-only", range_, "--", step_record.FOLDER)
        if done.returncode != 0:
            return [f"the branch cannot be compared with {branch}: {done.stderr.strip()}"]
        return [
            f"{path} was changed, and only the agent that closes row {ticket.row} writes the "
            f"record: move your text to the handoff note, and restore the file from {branch}"
            for path in done.stdout.split()
        ]

    def _unverified(self, ticket: Ticket) -> list[str]:
        """Return why the project in the ticket's worktree is not shown to work, or none.

        A check that cannot run has shown nothing, so it holds the ticket open too.
        """
        form = self._form(ticket)
        problem, output = run_verify(ticket.folder, *form)
        if not problem:
            return []
        name = " ".join(["python3 tools/verify.py", *form])
        return [
            f"`{name}` fails in the worktree: {problem}. Correct the cause, and not "
            f"the check:\n{output[-6000:]}"
        ]

    def _form(self, ticket: Ticket) -> list[str]:
        """Return the arguments of the verify command that the ticket's importance asks for."""
        return ["--fast"] if self.importance(ticket) == plan_steps.MARGINAL else []

    # -- the review of a ticket ----------------------------------------------------------

    def _work(self, ticket: Ticket, commit: str) -> tuple[str, list[str], list[str], bool]:
        """Return the state of the work of *ticket* at *commit*, and what that state covers.

        The state is a hash of the id of the ticket and of each file that differs from the
        branch that the work goes to, whether or not it is committed as one piece. The records
        that closing a ticket writes are left out. The other values are the files of the work,
        the review records that the ticket changed, and whether that branch already holds an
        earlier end of the ticket, as it does for a follow-up.
        """
        target = f"step/{ticket.row}-{ticket.row_name}" if ticket.part else "HEAD"
        base = git(self.root, "merge-base", target, commit)
        shown = git(self.root, "diff-tree", "-r", "--no-abbrev", base.stdout.strip(), commit)
        if base.returncode or shown.returncode:
            problem = (base.stderr + shown.stderr).strip()
            raise TicketError(f"{ticket.label} cannot be compared with {target}: {problem}")
        held, files, reviews = [ticket.id], [], []
        for line in shown.stdout.splitlines():
            facts, path = line.split("\t", 1)
            plain = path.strip('"')  # git quotes a path that holds an unusual character
            if plain.startswith(RECORDS) and not plain.startswith(FROZEN):
                reviews += [path] if plain.startswith(f"{REVIEWS}/") else []
                continue
            _, mode, _, content, _ = facts.split()
            held.append(f"{mode} {content} {path}")
            files.append(path)
        note = git(self.root, "cat-file", "-e", f"{base.stdout.strip()}:{HANDOFFS}/{ticket.stem}")
        state = hashlib.sha256("\n".join(held).encode()).hexdigest()[:16]
        return state, files, reviews, not note.returncode

    def _unreviewed(self, ticket: Ticket, commit: str) -> list[str]:
        """Return why the work of *ticket* at *commit* is not reviewed as it has to be, or none.

        Work that is not marginal needs a receipt of a review of its present state, which only
        the reviewing agent can file (``tools/proof.py``), with the record that it filed
        unchanged above the author's answers. A load-bearing row needs two such reviewers. A
        setup row needs none (3.2). A record that the author wrote does not count.
        """
        rows = [self.rows(plan).get(ticket.row) for plan in self._plans(ticket)]
        if all(row is not None and row.kind == "setup" for row in rows):
            return []
        if self.importance(ticket) == plan_steps.MARGINAL:
            return []
        try:
            state, files, reviews, arrived = self._work(ticket, commit)
        except TicketError as exc:
            return [str(exc)]
        if arrived and not files:
            return []  # a follow-up that changed no work since the reviewed end
        filed = proof.Receipts(self.root, commit).reviews(state)
        others = {r["agent_id"] for r in filed if not ticket.agent or r["agent_id"] != ticket.agent}
        both = not ticket.part and any(row is None or row.load_bearing for row in rows)
        if len(others) >= (2 if both else 1):
            return []
        if not filed:
            reason = (
                f"no reviewer has filed a review of its committed work ({len(files)} files, "
                f"state {state})"
            )
            if reviews:
                listed = ", ".join(reviews)
                reason += (
                    f"; {listed} is of the state before a later change, of another ticket, was "
                    "edited above the answers, or was not filed by a reviewer"
                )
        elif not others:
            reason = "the review of its work was filed by its own agent"
        else:
            reason = "it is load-bearing, and one reviewer filed a review of it, not two"
        why = "it is important"
        if self._weight(self.plan(), ticket) == plan_steps.MARGINAL:
            why = (
                "the user has not approved the breakdown that marks it marginal. Without `python3 "
                f'tools/step_record.py approve breakdown --row {ticket.row} --by "<name>"`, which '
                "only the user runs, it counts as important"
            )
        return [
            f"{reason}. It needs a review, because {why}. Once the work is committed, "
            "`python3 tools/review.py prompt` in the worktree prints the prompt that starts an "
            "`independent-reviewer`. That agent files the record and its receipt itself "
            "(/review-component); answer its findings in the record and commit both files"
        ]

    def _numbers(self, ticket: Ticket) -> list[str]:
        """Return why the numbers that the record of a row reports are not shown to hold, or none.

        The tool runs the command of each reported value again, and for a reportable row a
        second agent has computed each one (``tools/recompute.py``). A ticket inside a row
        writes no record, so only the agent that closes the row is asked.
        """
        if ticket.part:
            return []
        try:
            return recompute.Reported(ticket.folder, ticket.row).problems()
        except (recompute.RecomputeError, proof.ProofError) as exc:
            return [str(exc)]

    def review_lines(self, folder: Path) -> str | None:
        """Return what a review record needs in the worktree *folder*; ``None`` without a ticket."""
        held = [t for t in self.all() if t.folder.resolve() == folder.resolve()]
        if not held:
            return None
        # A row and its first ticket never share a worktree, so one ticket is left.
        status = git(folder, "status", "--porcelain", "--untracked-files=all").stdout
        names = [line[3:].split(" -> ")[-1].strip('"') for line in status.splitlines()]
        loose = [n for n in names if not n.startswith(RECORDS) or n.startswith(FROZEN)]
        if loose:
            raise TicketError(
                f"commit the work first, because `end` compares the committed state: {loose[0]}"
                + (f" and {len(loose) - 1} more" if loose[1:] else "")
            )
        state, files, _, _ = self._work(held[0], git(folder, "rev-parse", "HEAD").stdout.strip())
        lines = [
            f"reviewed-state: {state}",
            f"The state is that of {held[0].label}. A review of it counts when the reviewer filed "
            "it: `python3 tools/review.py prompt` prints how one is started. Its "
            f"{len(files)} changed files:",
        ]
        return "\n".join([*lines, *(f"  {name}" for name in files)])


def handoff_gaps(path: Path) -> list[str]:
    """Return each part of a handoff note that is absent, empty or still a placeholder."""
    if not path.is_file():
        return ["the note does not exist"]
    text = step_record.content(path.read_text(encoding="utf-8"))
    parts = dict(re.findall(r"^## (.+?)[ \t]*\n(.*?)(?=^## |\Z)", text, re.M | re.S))
    gaps = [f"no part '{part}'" for part in HANDOFF_PARTS if part not in parts]
    return gaps + [
        f"'{title}' is not written"
        for title, body in parts.items()
        if not body.strip() or step_record.PLACEHOLDER.search(body)
    ]


def _add_decisions(text: str, new: list[str]) -> str | None:
    """Return the plan with *new* lines at the end of its Open decisions table, or ``None``."""
    found = DECISIONS.search(text)
    lines = found.group(0).rstrip("\n").split("\n") if found else []
    table = [i for i, line in enumerate(lines) if line.startswith("|")]
    if found is None or len(table) < 2:
        return None
    lines[table[-1] + 1 : table[-1] + 1] = new
    rest = text[found.end() :]
    body = "\n".join(lines) + ("\n\n" if rest else "\n")
    return text[: found.start()] + body + rest


def _take_decisions(text: str, ident: str) -> tuple[str, list[str]]:
    """Return the plan without the Open decisions lines that *ident* asked, and those lines."""
    found = DECISIONS.search(text)
    if found is None:
        return text, []
    kept: list[str] = []
    own: list[str] = []
    for line in found.group(0).split("\n"):
        asked = line.startswith("|") and plan_steps.cells(line)[1:2] == [ident]
        (own if asked else kept).append(line)
    return text[: found.start()] + "\n".join(kept) + text[found.end() :], own


def _cell(text: str) -> str:
    """Return *text* as one table cell."""
    return re.sub(r"(?<!\\)\|", r"\\|", " ".join(text.split()))


def _split(ident: int | str) -> tuple[int, int]:
    """Return the row and the number inside it that an id names; a whole row has number 0."""
    row, _, part = str(ident).partition(".")
    return int(row), int(part or 0)


def _name(ident: int | str) -> str:
    """Return what a message calls a row or a ticket inside one."""
    return f"{'ticket' if _split(ident)[1] else 'row'} {ident}"


def _names(idents: list[str]) -> str:
    """Return ids in words, such as ``row 1, tickets 3.1, 3.2``."""
    rows = [_split(i)[0] for i in idents if not _split(i)[1]]
    parts = [i for i in idents if _split(i)[1]]
    inside = [("ticket " if len(parts) == 1 else "tickets ") + ", ".join(parts)] if parts else []
    return ", ".join([_rows(rows)] * bool(rows) + inside)


def _ident(text: str) -> str:
    """Return a command-line id in its plain form, and refuse any other text."""
    if not re.fullmatch(r"[0-9]+(\.0*[1-9][0-9]*)?", text):
        raise argparse.ArgumentTypeError(f"{text!r} is not a row such as 3 or a ticket such as 3.1")
    row, part = _split(text)
    return f"{row}.{part}" if part else str(row)


def _rows(numbers: list[int]) -> str:
    """Return row numbers in words."""
    return ("row " if len(numbers) == 1 else "rows ") + ", ".join(str(n) for n in numbers)


def _show(title: str, lines: list[str]) -> None:
    if lines:
        print(f"{title}:\n" + "\n".join(f"  - {line}" for line in lines))


def cmd_next(tickets: Tickets) -> int:
    """Print what the lead does now, in the order in which it does it."""
    run = tickets.run()
    now = tickets.situation(run)
    if run is not None:
        print(
            f"Goal: {run.goal} {run.used} of {run.turns} turns and {run.elapsed:.1f} of "
            f"{run.hours:g} hours used."
        )
        if run.spent():
            print(f"The budget is spent ({run.spent()}): start and wake nothing. Run `check`.")
    plan = tickets.plan()
    busy = tickets.busy(plan)
    units = "Rows and tickets" if any(_split(i)[1] for i in busy) else "Rows"
    print(f"{units} in work: {len(busy)} of at most {plan.cap}.")
    if now.dispatch:
        rows = " ".join(now.dispatch)
        print(
            f"Dispatch now, {len(now.dispatch)} subagent(s):\n"
            f"  1. `python3 tools/tickets.py start {rows}` prints one brief for each row.\n"
            "  2. Start one `row-worker` subagent for each brief, in the background, all in one "
            "message.\n"
            "  3. `python3 tools/tickets.py agent <row> <agent id>` for each."
        )
    _show("Tickets", now.agent)
    _show("For the user, in one message", now.user)
    _show("Held", now.held)
    _show("Confirmed records that the user accepts, which hold up nothing", now.accept)
    _show("Marked marginal without the user's approval", tickets.unapproved(run))
    if not (now.dispatch or now.agent or now.user or now.held):
        print("Every row is settled. Write the report (/work section 8).")
    print("End the turn with `python3 tools/tickets.py check`.")
    return 0


def cmd_check(tickets: Tickets) -> int:
    """Count one turn and print the verdict that ``/goal`` reads."""
    run = tickets.run()
    if run is None:
        raise TicketError("no run is open; `tickets.py goal` opens one")
    run.used += 1
    run.verdict, lines = tickets.verdict(run)
    tickets.save_run(run)
    print(f"RUN {run.verdict} (turn {run.used} of {run.turns})")
    print("\n".join(f"  - {line}" for line in lines))
    after = {
        "DONE": "Write the report (/work section 8) and give the user its path.",
        "WAITS": "Ask the user everything above in one message. After the answers, "
        "`python3 tools/tickets.py goal` prints the line that sets the goal again.",
        "SPENT": "Report what exists and what going on would cost. Start nothing.",
    }
    print(after.get(run.verdict, "Go on in the next turn. Do not wait inside this one."))
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="repository root")
    sub = parser.add_subparsers(dest="command", required=True)
    goal = sub.add_parser("goal", help="open a run and print its /goal line")
    goal.add_argument("goal", nargs="?", default="", help="the goal in one sentence")
    goal.add_argument("--rows", default="", help="plan rows, such as 3,4,5; all without it")
    goal.add_argument("--turns", type=int, default=40)
    goal.add_argument("--hours", type=float, default=8.0)
    sub.add_parser("next", help="what the lead does now")
    sub.add_parser("check", help="the verdict of the run; counts one turn")
    start = sub.add_parser("start", help="make the ticket of each row, or of each id such as 3.1")
    start.add_argument("rows", type=_ident, nargs="+")
    sub.add_parser("verify", help="run the full check of the project for the end of a run")
    watch = sub.add_parser("watch", help="block until a wait is over")
    watch.add_argument("--minutes", type=float, default=110.0)
    watch.add_argument("--every", type=float, default=60.0, help="seconds between two looks")
    for name, text in (
        ("agent", "record the agent of a ticket"),
        ("wake", "go on after a wait"),
        ("answer", "record the user's answer and go on"),
        ("reopen", "follow-up work on an ended ticket"),
        ("pause", "wait for a job"),
        ("ask", "ask the user"),
        ("end", "close a ticket"),
        ("join", "merge an ended ticket into the branch of its row"),
        ("chain", "how a row or a ticket helps the end goal"),
    ):
        command = sub.add_parser(name, help=text)
        command.add_argument("row", type=_ident, help="a row such as 3, or a ticket such as 3.1")
        if name in ("agent", "answer", "ask"):
            command.add_argument("text")
        if name == "ask":
            command.add_argument("--needed-by", default="the row to go on")
        if name == "reopen":
            command.add_argument("--reason", required=True)
        if name == "pause":
            command.add_argument("--job", default="")
            command.add_argument("--until", default="")
    return parser


def _goal(tickets: Tickets, args: argparse.Namespace) -> int:
    if not step_record.plan_approved(tickets.root):
        raise TicketError(
            f"{step_record.PLAN_FILE} is not approved, so the first turn of a run would only wait "
            "for the user. /plan-project asks for the approval"
        )
    if args.goal.strip():
        rows = plan_steps.row_numbers(args.rows) if args.rows else []
        if rows is None:
            raise TicketError(f"--rows {args.rows!r} is not a list of row numbers")
        run = tickets.open_run(args.goal, rows, args.turns, args.hours)
    else:
        held = tickets.run()
        if held is None:
            raise TicketError("no run is open; state the goal in one sentence")
        run = held
    print(run.line())
    return 0


def _one(tickets: Tickets, args: argparse.Namespace) -> str:
    """Run a command on one ticket and return what it says."""
    row = args.row
    label = _name(row).capitalize()
    if args.command == "chain":
        return tickets.chain(row)
    if args.command == "join":
        return tickets.join(row)
    if args.command == "agent":
        return f"{label} is with {tickets.set_agent(row, args.text).agent}."
    if args.command == "wake":
        return tickets.wake(row)
    if args.command == "answer":
        return tickets.answer(row, args.text)
    if args.command == "reopen":
        return tickets.reopen(row, args.reason)
    if args.command == "pause":
        wait = tickets.pause(row, args.job, args.until).waits_on()
        return f"{label} waits for {wait}. End your turn now; the lead wakes you."
    if args.command == "ask":
        tickets.ask(row, args.text, args.needed_by)
        return f"The question of {_name(row)} is under Open decisions. Commit it and end your turn."
    tickets.end(row)
    return f"{label} ended. End your turn with one line for the lead."


def main() -> int:
    """Run the command line."""
    args = _parser().parse_args()
    tickets = Tickets(args.root.resolve())
    try:
        if args.command == "goal":
            return _goal(tickets, args)
        if args.command == "next":
            return cmd_next(tickets)
        if args.command == "check":
            return cmd_check(tickets)
        if args.command == "start":
            for row in args.rows:
                ticket = tickets.start(row)
                print(f"BRIEF of {_name(row)}: {tickets.brief(ticket)}\n", flush=True)
            return 0
        if args.command == "verify":
            print(tickets.verify())
            return 0
        if args.command == "watch":
            print("\n".join(tickets.watch(args.minutes, args.every)))
            return 0
        print(_one(tickets, args))
    except TicketError as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
