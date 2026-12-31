#!/usr/bin/env python3
"""The state of a scheduler job, read from the scheduler and not from the agent that ran it.

A job that has left the queue has ended, and that alone does not say how. Slurm keeps the
answer in its accounting: ``sacct`` reports the state and the exit code of a job that is over,
and ``scontrol show job`` knows them for a few minutes where a cluster keeps no accounting.
``tools/tickets.py`` asks here when it wakes a ticket, and ``tools/runs.py`` asks here before
it records a run as done, so the same agent does not both run a job and judge its end
(``docs/rules/memory-and-data.md`` 6.12).

Only Slurm is read. A wait for any other scheduler is a command of ``tickets.py pause
--until``, and its end state is what that command and the log of the job show.

Standard library only, because the tools run under the system ``python3``.

Usage
-----
``python3 tools/scheduler.py end 1234``
    Print how job 1234 ended. Exits 0 when it completed with exit code 0, 1 when it ended in
    any other way, and 2 when no command of the scheduler could say.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass

JOB_ID = re.compile(r"^\d+(_\d+)?$")
COMPLETED = "COMPLETED"
UNKNOWN = "not-verified"  # what a record holds when the scheduler stated no end
# The states in which Slurm will not run a job again. Every other state is a job that waits,
# runs or is being cleaned up.
ENDED = frozenset(
    {
        COMPLETED,
        "BOOT_FAIL",
        "CANCELLED",
        "DEADLINE",
        "FAILED",
        "NODE_FAIL",
        "OUT_OF_MEMORY",
        "PREEMPTED",
        "REVOKED",
        "TIMEOUT",
    }
)
TIMEOUT = 60  # seconds for one command of the scheduler
SCONTROL_STATE = re.compile(r"\bJobState=(\S+)")
SCONTROL_EXIT = re.compile(r"\bExitCode=(\d+:\d+)")


@dataclass(frozen=True)
class JobEnd:
    """How one job ended, as the scheduler reports it."""

    job: str
    state: str = ""  # a Slurm state such as FAILED, or "" when no command could say
    exit_code: str = ""  # as Slurm prints it, such as 1:0, or "" when it is not known
    source: str = ""  # the command that answered, or why none did

    @property
    def known(self) -> bool:
        """Return whether a command of the scheduler stated the end of the job."""
        return self.state in ENDED

    @property
    def completed(self) -> bool:
        """Return whether the scheduler reports a completed job with exit code 0."""
        return self.state == COMPLETED and self.exit_code in ("", "0:0")

    @property
    def stated(self) -> str:
        """Return the state and the exit code as one short value for a record."""
        return " ".join(part for part in (self.state, self.exit_code) if part)

    def text(self) -> str:
        """Return the end of the job as one clause of a sentence."""
        if self.known:
            code = f" with exit code {self.exit_code}" if self.exit_code else ""
            return f"job {self.job} ended {self.state}{code}, as {self.source} reports"
        if self.state:
            return f"job {self.job} is {self.state}, as {self.source} reports, and has not ended"
        return f"the end state of job {self.job} is not known ({self.source})"


class Slurm:
    """The three commands of Slurm that say where a job is and how it ended."""

    @staticmethod
    def _run(*command: str) -> tuple[int | None, str, str]:
        """Return the exit code, the output and the error text; no code when it could not run."""
        try:
            done = subprocess.run(
                command, capture_output=True, text=True, check=False, timeout=TIMEOUT
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return None, "", f"`{command[0]}` could not run: {exc}"
        return done.returncode, done.stdout, done.stderr.strip()

    @staticmethod
    def _state(text: str) -> str:
        """Return a state as one word: sacct prints ``CANCELLED by 1000`` and ``RUNNING+``."""
        return (text.split() or [""])[0].rstrip("+").upper()

    def queued(self, job: str) -> tuple[list[str] | None, str]:
        """Return the states of *job* in the queue, and the error text when squeue gave none.

        An empty list is a job that the queue no longer lists. ``None`` means that the question
        was not answered, which is never read as the end of a job.
        """
        code, out, err = self._run("squeue", "-h", "-j", job, "-o", "%T")
        if code == 0:
            return [self._state(line) for line in out.splitlines() if line.strip()], ""
        if "invalid job id" in err.lower():
            return [], ""
        return None, err[:120]

    def end(self, job: str, queued: list[str] | None = None) -> JobEnd:
        """Return how *job* ended: from sacct, else from scontrol, else from *queued*.

        *queued* is what squeue printed last. It is used only when neither other command
        answers, because it holds no exit code.
        """
        said, unfinished = [], []
        for source, read in (("sacct", self._sacct), ("scontrol", self._scontrol)):
            states, exit_code, problem = read(job)
            found = JobEnd(job, self._worst(states), exit_code, source) if states else None
            if found is not None and found.known:
                return found
            unfinished += [found] if found is not None else []
            said.append(f"{source}: {problem or 'no line for this job'}")
        if queued:
            return JobEnd(job, self._worst(queued), "", "squeue")
        # The accounting may lag behind the queue for some seconds after a job has ended.
        return unfinished[0] if unfinished else JobEnd(job, source="; ".join(said))

    @staticmethod
    def _worst(states: list[str]) -> str:
        """Return the state that stands for a job of several tasks.

        A task that has not ended comes first, then one that ended in another way than
        completed, so that the job counts as completed only when every task did.
        """
        open_ = [state for state in states if state not in ENDED]
        failed = [state for state in states if state in ENDED and state != COMPLETED]
        return (open_ or failed or states)[0]

    def _sacct(self, job: str) -> tuple[list[str], str, str]:
        """Return the states and the first exit code other than 0:0 that sacct holds for *job*."""
        code, out, err = self._run("sacct", "-n", "-X", "-P", "-j", job, "-o", "State,ExitCode")
        if code != 0:
            return [], "", err[:120] or "it printed nothing"
        rows = [line.split("|") for line in out.splitlines() if line.strip()]
        states = [self._state(row[0]) for row in rows]
        codes = [row[1].strip() for row in rows if len(row) > 1 and row[1].strip()]
        return states, next((c for c in codes if c != "0:0"), codes[0] if codes else ""), ""

    def _scontrol(self, job: str) -> tuple[list[str], str, str]:
        """Return the state and the exit code that scontrol still holds for *job*."""
        code, out, err = self._run("scontrol", "show", "job", job, "-o")
        if code != 0:
            return [], "", err[:120] or "it printed nothing"
        states = [self._state(found) for found in SCONTROL_STATE.findall(out)]
        codes = SCONTROL_EXIT.findall(out)
        return states, next((c for c in codes if c != "0:0"), codes[0] if codes else ""), ""


def main() -> int:
    """Run the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("end", help="how a job ended").add_argument("job")
    args = parser.parse_args()
    if not JOB_ID.match(args.job):
        print(f"{args.job!r} is not a Slurm job id", file=sys.stderr)
        return 2
    end = Slurm().end(args.job)
    said = end.text()
    print(said[0].upper() + said[1:] + ".")
    return 0 if end.completed else 1 if end.known else 2


if __name__ == "__main__":
    sys.exit(main())
