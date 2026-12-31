"""Stand-ins for the three Slurm commands that the tools read, for the tests.

Each test states what the scheduler holds for a job: its state in the queue, its line in the
accounting, and what ``scontrol`` still knows. The stand-ins answer as Slurm does for a job
that they do not hold: ``squeue`` reports an invalid job id, ``sacct`` prints nothing, and
``scontrol`` reports an invalid job id.
"""

import os
from pathlib import Path

SQUEUE = """#!/bin/sh
echo "squeue $*" >> "{calls}"
if [ -f "{state}/down" ]; then
  echo "slurm_load_jobs error: Unable to contact controller" >&2
  exit 1
fi
if [ -f "{state}/queue/$3" ]; then cat "{state}/queue/$3"; exit 0; fi
echo "slurm_load_jobs error: Invalid job id specified" >&2
exit 1
"""
SACCT = """#!/bin/sh
echo "sacct $*" >> "{calls}"
if [ -f "{state}/no_accounting" ]; then echo "Slurm accounting storage is disabled" >&2; exit 1; fi
if [ -f "{state}/acct/$5" ]; then cat "{state}/acct/$5"; fi
exit 0
"""
SCONTROL = """#!/bin/sh
echo "scontrol $*" >> "{calls}"
if [ -f "{state}/ctl/$3" ]; then cat "{state}/ctl/$3"; exit 0; fi
echo "slurm_load_jobs error: Invalid job id specified" >&2
exit 1
"""


class FakeSlurm:
    """A scheduler that holds what a test tells it, as three programs on a search path."""

    def __init__(self, folder: Path) -> None:
        self.state = folder / "slurm"
        self.bin = folder / "slurm-bin"
        self.log = self.state / "calls.log"
        for name in ("queue", "acct", "ctl"):
            (self.state / name).mkdir(parents=True)
        self.bin.mkdir()
        programs = (("squeue", SQUEUE), ("sacct", SACCT), ("scontrol", SCONTROL))
        for name, text in programs:
            program = self.bin / name
            program.write_text(text.format(state=self.state, calls=self.log))
            program.chmod(0o755)

    @property
    def path(self) -> str:
        """Return a search path on which the stand-ins come first."""
        return f"{self.bin}:{os.environ['PATH']}"

    @property
    def env(self) -> dict[str, str]:
        """Return an environment in which the stand-ins come first."""
        return {**os.environ, "PATH": self.path}

    def queue(self, job: str, state: str = "") -> None:
        """List *job* in the queue in *state*, or take it out of the queue without one."""
        path = self.state / "queue" / job
        if state:
            path.write_text(state + "\n")
        else:
            path.unlink(missing_ok=True)

    def account(self, job: str, *lines: str) -> None:
        """Hold *lines* of the form ``STATE|EXIT`` for *job* in the accounting."""
        (self.state / "acct" / job).write_text("".join(f"{line}\n" for line in lines))

    def control(self, job: str, state: str, exit_code: str) -> None:
        """Hold what ``scontrol show job`` prints for *job* shortly after its end."""
        text = f"JobId={job} JobName=x JobState={state} Reason=None ExitCode={exit_code}\n"
        (self.state / "ctl" / job).write_text(text)

    def no_accounting(self) -> None:
        """Answer as a cluster that keeps no accounting."""
        (self.state / "no_accounting").write_text("")

    def down(self, is_down: bool = True) -> None:
        """Let ``squeue`` fail as it does when the controller does not answer."""
        if is_down:
            (self.state / "down").write_text("")
        else:
            (self.state / "down").unlink(missing_ok=True)

    def calls(self, program: str = "") -> list[str]:
        """Return each call of the stand-ins, or of one of them, in order."""
        lines = self.log.read_text().splitlines() if self.log.is_file() else []
        return [line for line in lines if line.startswith(program)]
