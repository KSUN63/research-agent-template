#!/usr/bin/env python3
"""Tickets: one agent for each plan row in work, and what the lead of a run does next.

A **ticket** is one row of ``docs/plan/PLAN.md`` in work: its git worktree, its branch and the
one agent that owns it from its start to its last follow-up (``docs/rules/sequencing.md``
5.12). A **run** is a goal over some rows with a budget of turns and hours. The session that
holds the run is the **lead**. It dispatches, wakes and asks, as ``next`` says, and works no
row itself.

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
    marginal row.
"""

from __future__ import annotations

import argparse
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

import plan_steps
import step_record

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
HANDOFF = "# Handoff of row {row}: {title}\n\n" + "\n".join(
    f"## {part}\n\nTODO\n" for part in HANDOFF_PARTS
)
JOB_ID = re.compile(r"^\d+(_\d+)?$")
DECISIONS = re.compile(r"^## Open decisions[ \t]*\n.*?(?=^## |\Z)", re.MULTILINE | re.DOTALL)
# The session-zero answer that lets the lead merge a finished row (docs/plan/README.md).
MAY_MERGE = re.compile(r"^\|[ \t]*May the agent merge\b[^|]*\|[ \t]*`?yes\b", re.M | re.I)
UNREADABLE_LIMIT = 10
# What the full form of tools/verify.py answered in the main checkout, and what it printed.
PROOF = Path(".local") / "verified.json"
PROOF_OUTPUT = Path(".local") / "verified.txt"
VERIFY_TIMEOUT = 7200  # seconds for one run of tools/verify.py, whatever its form


class TicketError(Exception):
    """A command that the state of the ticket, the plan or the run does not allow."""


def git(folder: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run one git command in *folder*."""
    return subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True, check=False)


def main_checkout(root: Path) -> Path:
    """Return the main checkout of the repository, which git lists first, or *root*."""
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

    @property
    def folder(self) -> Path:
        """Return the worktree of the ticket."""
        return Path(self.worktree)

    @property
    def stem(self) -> str:
        """Return the file name that the step record and the handoff note share."""
        return f"{self.row:02d}-{self.name}.md"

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
        command = shlex.split(self.until) or ["squeue", "-h", "-j", self.job, "-o", "%T"]
        try:
            done = subprocess.run(
                command, cwd=self.folder, capture_output=True, text=True, check=False, timeout=60
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return None, f"`{shlex.join(command)}` could not run ({exc})"
        if self.until:
            return done.returncode == 0, f"`{self.until}` exits {done.returncode}"
        if done.returncode == 0:
            states = " ".join(done.stdout.split())
            return not states, f"job {self.job} is {states or 'no longer in the queue'}"
        if "invalid job id" in done.stderr.lower():
            return True, f"job {self.job} is no longer in the queue"
        return None, f"squeue did not answer ({done.stderr.strip()[:120]})"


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

    dispatch: list[int] = field(default_factory=list)
    agent: list[str] = field(default_factory=list)
    user: list[str] = field(default_factory=list)
    held: list[str] = field(default_factory=list)
    open_rows: list[int] = field(default_factory=list)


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
        return sorted(found, key=lambda t: t.row)

    def find(self, row: int, *states: str) -> Ticket:
        """Return the ticket of *row*, and refuse one that is in none of *states*."""
        for ticket in self.all():
            if ticket.row == row:
                if states and ticket.state not in states:
                    raise TicketError(
                        f"the ticket of row {row} is {ticket.state}, not {' or '.join(states)}"
                    )
                return ticket
        raise TicketError(f"row {row} has no ticket; `tickets.py start {row}` makes one")

    def save(self, ticket: Ticket) -> None:
        """Write one ticket. Each has a file of its own, so two agents never write one file."""
        write_json(self.root / TICKETS / f"{ticket.row}.json", asdict(ticket))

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

    def reasons(self, plan: step_record.Parallel, row: int) -> list[str]:
        """Return why *row* may not be in work now, or none.

        ``step_record.py`` counts the open records. A reopened ticket has a settled record, so
        its place under the cap and its folders are counted here.
        """
        found = plan.reasons(row)
        if found:
            return found
        others = sorted(self.in_work(plan) - {row})
        if len(others) >= plan.cap:
            listed = ", ".join(str(n) for n in others)
            return [f"row(s) {listed} are in work, and {step_record.CAP_FILE} allows {plan.cap}"]
        return [
            f"row {row} and row {other} both change {', '.join(shared)}"
            for other in others
            if (shared := self.shared(plan, row, other))
        ]

    def shared(self, plan: step_record.Parallel, first: int, second: int) -> list[str]:
        """Return the folders that two rows both change."""
        rows = self.rows(plan)
        one, two = rows.get(first), rows.get(second)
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
        """Return whether the user allowed the lead to merge this row (session zero, 3.2)."""
        path = self.root / step_record.CAP_FILE
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        return bool(MAY_MERGE.search(text)) and row is not None and not row.load_bearing

    # -- what comes next ---------------------------------------------------------------

    def situation(self, run: Run | None) -> Situation:
        """Sort what the rows of the run need into the agent's part and the user's part."""
        plan, now = self.plan(), Situation()
        rows = self.rows(plan)
        wanted = [n for n in (run.rows if run else sorted(rows)) if n in rows]
        wanted = [n for n in wanted if rows[n].status != "dropped"]
        now.open_rows = [n for n in wanted if not rows[n].settled]
        tickets = {t.row: t for t in self.all()}
        for ticket in tickets.values():
            self._place(ticket, rows.get(ticket.row), now)
        running = {r.number for r, _ in plan.records.running(everywhere=True)}
        approved = step_record.plan_approved(self.root)
        if now.open_rows and not approved:
            now.user.append("docs/plan/PLAN.md is not approved (/plan-project).")
        free = plan.cap - len(self.in_work(plan))
        for number in now.open_rows:
            row = rows[number]
            if number in tickets or not approved:
                continue
            if number in running:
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
            elif reasons := self.reasons(plan, number):
                now.held.append(f"Row {number}: {'; '.join(reasons)}.")
            elif len(now.dispatch) >= free:
                now.held.append(f"Row {number} waits for a place: the cap is {plan.cap}.")
            elif clash := [n for n in now.dispatch if self.shared(plan, number, n)]:
                now.held.append(f"Row {number} shares a folder with row {clash[0]}.")
            else:
                now.dispatch.append(number)
        if run is not None and not (now.open_rows or now.agent or now.user):
            now.agent += self._unproven()
        return now

    def _place(self, ticket: Ticket, row: plan_steps.StepRow | None, now: Situation) -> None:
        """Add what one ticket needs to *now*."""
        label, who = f"Row {ticket.row}", ticket.agent or "no agent recorded"
        if ticket.state == WORKING:
            now.agent.append(
                f"{label} is with its agent ({who}). When that agent is not running, wake it: "
                f"`python3 tools/tickets.py wake {ticket.row}` prints the message."
            )
        elif ticket.state == WAITING:
            over, seen = ticket.over()
            now.agent.append(
                f"{label}: the wait is over ({seen}). `python3 tools/tickets.py wake {ticket.row}`"
                if over
                else f"{label} waits ({seen}). Keep one `python3 tools/tickets.py watch` running "
                "in the background, and do not poll."
            )
        elif ticket.state == ASKING:
            now.user.append(
                f"{label} asks: {ticket.question} Record the user's words with "
                f'`python3 tools/tickets.py answer {ticket.row} "<their words>"`.'
            )
        elif not self.merged(ticket):
            if self.may_merge(row):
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
        todo = [f"Dispatch {_rows(now.dispatch)}."] if now.dispatch else []
        if not now.open_rows and not now.agent and not now.user:
            return "DONE", [
                f"Every row of the run is settled: {_rows(run.rows)}.",
                "The full `python3 tools/verify.py` passed on the present commit.",
            ]
        if run.spent():
            return "SPENT", [f"{run.spent()}.", *todo, *now.agent, *now.user, *now.held]
        if todo or now.agent:
            return "CONTINUES", [*todo, *now.agent]
        return "WAITS", [*now.user, *now.held]

    def summary(self) -> str | None:
        """Return one paragraph for the SessionStart hook, or ``None`` without an open run."""
        try:
            run = self.run()
            if run is None or run.verdict == "DONE":
                return None
            states = ", ".join(f"row {t.row} {t.state}" for t in self.all()) or "no ticket yet"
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
                return t.stem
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

    def start(self, number: int) -> Ticket:
        """Make the worktree, the branch, the locked record and the handoff note of a row."""
        self._within_budget()
        plan = self.plan()
        row = self.rows(plan).get(number)
        if row is None:
            raise TicketError(f"the plan has no row {number}")
        if any(t.row == number for t in self.all()):
            raise TicketError(f"row {number} has a ticket; a follow-up is `tickets.py reopen`")
        if reasons := self.reasons(plan, number):
            raise TicketError(f"row {number} cannot start now: {'; '.join(reasons)}")
        dirty = git(self.root, "status", "--porcelain", "--", "docs/plan", "memory")
        if dirty.returncode != 0 or dirty.stdout.strip():
            raise TicketError(
                "docs/plan or memory holds changes that are not committed, and a worktree is "
                f"cut from the last commit:\n{dirty.stdout or dirty.stderr}"
            )
        name = short_name(row.step)
        folder = self.root / WORKTREES / f"{number}-{name}"
        ticket = Ticket(number, name, f"step/{number}-{name}", str(folder))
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
            git(self.root, "worktree", "remove", "--force", str(folder))
            git(self.root, "branch", "-D", ticket.branch)
            raise TicketError(f"row {number} has no locked record: {locked.stdout.strip()}")
        if not (folder / ".local").exists():
            (folder / ".local").symlink_to(self.root / ".local", target_is_directory=True)
        ticket.note.parent.mkdir(parents=True, exist_ok=True)
        ticket.note.write_text(HANDOFF.format(row=number, title=row.step), encoding="utf-8")
        self.save(ticket)
        return ticket

    def brief(self, ticket: Ticket) -> str:
        """Return the prompt of the agent that gets a new ticket."""
        row = self.rows(self.plan())[ticket.row]
        blockers = [f"{HANDOFFS}/{t.stem}" for t in self.all() if t.row in row.blocked_by]
        read = f" Read first: {', '.join(blockers)}." if blockers else ""
        touches = ", ".join(row.touches or ()) or "no folder besides its own records"
        return (
            f"You own the ticket of row {ticket.row}: {row.step}. Done when: {row.done_when}. "
            f"Importance: {row.importance_label} (change-scope.md 3.2). "
            f"Budget: {row.budget or 'not stated'}. Work only in the worktree {ticket.worktree} "
            f"(branch {ticket.branch}): start each command with `cd {shlex.quote(ticket.worktree)}"
            f" &&` and give each file tool a path below it. Change only {touches}, the record "
            f"docs/plan/steps/{ticket.stem}, the handoff note {HANDOFFS}/{ticket.stem} and your "
            f"cells of the plan.{read} Follow .claude/agents/row-worker.md."
        )

    def set_agent(self, row: int, agent: str) -> Ticket:
        """Record which agent owns the ticket."""
        ticket = self.find(row)
        ticket.agent = agent.strip()
        self.save(ticket)
        return ticket

    def wake(self, row: int) -> str:
        """Set a ticket to work again and return the message for its agent."""
        ticket = self.find(row, WORKING, WAITING)
        what = "Your turn ended while the ticket is open. Go on with the row."
        if ticket.state == WAITING:
            over, seen = ticket.over()
            if not over:
                raise TicketError(f"row {row} still waits: {seen}")
            what = (
                f"The wait is over: {seen}. That does not say that it succeeded: read its output "
                "and its exit state first, then go on with the row."
            )
        return self._resume(ticket, what)

    def _resume(self, ticket: Ticket, what: str) -> str:
        ticket.state, ticket.job, ticket.until, ticket.question = WORKING, "", "", ""
        self.save(ticket)
        to = ticket.agent or "the agent of this ticket"
        return (
            f"Send this to {to} with SendMessage. Only when that agent cannot be reached, give "
            "it to a new row-worker with the brief below, and record the new id with "
            f"`python3 tools/tickets.py agent {ticket.row} <agent id>`.\n\n"
            f"MESSAGE: Row {ticket.row}. {what} Close the turn with `tickets.py end`, `pause` or "
            f"`ask`.\n\nBRIEF: {self.brief(ticket)} An earlier agent worked here: read the "
            "record, the handoff note and `git log` of the branch first."
        )

    def answer(self, row: int, words: str) -> str:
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
                else f"{plan} holds no open question of row {row} under Open decisions"
            )
        said = f"{_cell(words)} ({date.today().isoformat()})"
        lines[at[-1]] = lines[at[-1]].removesuffix("|  |") + f"| {said} |"
        plan.write_text("\n".join(lines), encoding="utf-8")
        question = ticket.question
        return self._resume(ticket, f'You asked: {question} The user answered: "{words.strip()}".')

    def reopen(self, row: int, reason: str) -> str:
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
        if reasons := self.reasons(self.plan(), row):
            raise TicketError(f"row {row} cannot reopen now: {'; '.join(reasons)}")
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
            "branch up to date first when it was merged.",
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
            ready = [f"Row {t.row}: {text}. Wake it." for t, over, text in seen if over]
            if ready:
                return ready
            unreadable = unreadable + 1 if any(over is None for _, over, _ in seen) else 0
            run = self.run()
            if unreadable >= UNREADABLE_LIMIT or time.time() >= end or (run and run.spent()):
                return [f"Row {t.row} still waits: {text}." for t, _, text in seen]
            time.sleep(max(0.0, min(every, end - time.time())))

    # -- the commands of a ticket's agent ----------------------------------------------

    def pause(self, row: int, job: str, until: str) -> Ticket:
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
        if not JOB_ID.match(job):
            raise TicketError(f"{job!r} is not a Slurm job id")

    def ask(self, row: int, question: str, needed_by: str) -> Ticket:
        """Write a question under Open decisions in the ticket's plan, and set it to wait."""
        ticket = self.find(row, WORKING)
        if not question.strip():
            raise TicketError("the question is empty")
        plan = ticket.folder / step_record.PLAN_FILE
        text = plan.read_text(encoding="utf-8")
        found = DECISIONS.search(text)
        lines = found.group(0).rstrip("\n").split("\n") if found else []
        table = [i for i, line in enumerate(lines) if line.startswith("|")]
        if found is None or len(table) < 2:
            raise TicketError(f"{plan} has no table under **Open decisions**")
        lines.insert(table[-1] + 1, f"| {_cell(question)} | {row} | {_cell(needed_by)} |  |")
        rest = text[found.end() :]
        body = "\n".join(lines) + ("\n\n" if rest else "\n")
        plan.write_text(text[: found.start()] + body + rest, encoding="utf-8")
        ticket.state, ticket.question = ASKING, " ".join(question.split())
        self.save(ticket)
        return ticket

    def end(self, row: int) -> Ticket:
        """Close a ticket whose result, note and commit exist and whose work passes the check."""
        ticket = self.find(row, WORKING)
        missing = []
        try:
            state = step_record.StepRecords(ticket.folder).find(row).state
        except LookupError as exc:
            state = str(exc)
        if state not in ("closed", "awaiting acceptance"):
            missing.append(f"docs/plan/steps/{ticket.stem} is not settled ({state})")
        missing += [f"{HANDOFFS}/{ticket.stem}: {gap}" for gap in handoff_gaps(ticket.note)]
        status = git(ticket.folder, "status", "--porcelain")
        if status.returncode != 0 or status.stdout.strip():
            missing.append(f"changes are not committed:\n{status.stdout or status.stderr}")
        if not missing:  # the check judges the files on disk, which are now the commit
            missing += self._unverified(ticket)
        if missing:
            raise TicketError(f"row {row} does not end yet:\n  " + "\n  ".join(missing))
        # The check may take long, and in the background its agent pauses until it is over.
        ticket = self.find(row, WORKING, WAITING)
        ticket.state = ENDED
        self.save(ticket)
        return ticket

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
        """Return the arguments of the verify command that the row's importance asks for (3.2).

        ``--fast`` only when the plan of the lead and that of the worktree both call the row
        marginal: a row may become important at any time, and its agent does not lower it.
        """
        for root in (self.root, ticket.folder):
            row = self.rows(step_record.Parallel(step_record.StepRecords(root))).get(ticket.row)
            if row is None or row.importance != plan_steps.MARGINAL or row.importance_problem:
                return []
        return ["--fast"]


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


def _cell(text: str) -> str:
    """Return *text* as one table cell."""
    return re.sub(r"(?<!\\)\|", r"\\|", " ".join(text.split()))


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
    print(f"Rows in work: {len(tickets.in_work(plan))} of at most {plan.cap}.")
    if now.dispatch:
        rows = " ".join(str(n) for n in now.dispatch)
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
    start = sub.add_parser("start", help="make the ticket of each row")
    start.add_argument("rows", type=int, nargs="+")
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
    ):
        command = sub.add_parser(name, help=text)
        command.add_argument("row", type=int)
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
    if args.command == "agent":
        return f"Row {row} is with {tickets.set_agent(row, args.text).agent}."
    if args.command == "wake":
        return tickets.wake(row)
    if args.command == "answer":
        return tickets.answer(row, args.text)
    if args.command == "reopen":
        return tickets.reopen(row, args.reason)
    if args.command == "pause":
        wait = tickets.pause(row, args.job, args.until).waits_on()
        return f"Row {row} waits for {wait}. End your turn now; the lead wakes you."
    if args.command == "ask":
        tickets.ask(row, args.text, args.needed_by)
        return f"The question of row {row} is under Open decisions. Commit it and end your turn."
    tickets.end(row)
    return f"Row {row} ended. End your turn with one line for the lead."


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
                print(f"BRIEF of row {row}: {tickets.brief(ticket)}\n", flush=True)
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
