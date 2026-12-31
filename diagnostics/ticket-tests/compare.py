#!/usr/bin/env python3
"""Compare the cost of the same tests in two generated projects, in turns.

Usage::

    python3 diagnostics/ticket-tests/compare.py <old project> <new project> --every 6 \\
        -- tests/test_tickets.py

Both projects need their environment (``uv sync --all-extras``). The wall clock depends on what
else the machine does, so each round runs the old project and then the new one, and the script
also prints two numbers that other work disturbs less: the processor time of all the processes
that pytest started, and how many times git ran, which git itself writes to a trace file.

``--every 6`` takes every sixth of the tests that both projects have. Without ``-n`` they run
one after another, which gives the steadiest numbers on a machine that others use too.
"""

from __future__ import annotations

import argparse
import os
import resource
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

PYTEST = ["uv", "run", "pytest", "-p", "no:cacheprovider"]


@dataclass(frozen=True)
class Run:
    """What one run of the tests cost, and how it ended."""

    label: str
    wall: float
    processor: float
    gits: int
    code: int
    said: str

    def __str__(self) -> str:
        """Return the line that the comparison prints."""
        return (
            f"{self.label:4} {self.wall:7.1f} s  {self.processor:8.1f} s  {self.gits:8}  "
            f"exit {self.code}  {self.said}"
        )


def children_time() -> float:
    """Return the processor seconds of every process that ended below this one."""
    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    return used.ru_utime + used.ru_stime


def names(project: Path, arguments: list[str]) -> list[str]:
    """Return the tests that *arguments* select in *project*, in their order."""
    # Without the options of the project, whose own -q would shorten the list to its counts.
    command = [*PYTEST, "-o", "addopts=", "--collect-only", "-q", *arguments]
    done = subprocess.run(command, cwd=project, capture_output=True, text=True, check=False)
    return [line for line in done.stdout.splitlines() if "::" in line]


def measure(label: str, project: Path, arguments: list[str]) -> Run:
    """Run pytest once in *project* and return what it cost."""
    # The tests would compile every tool again for each call where this is set, unlike in CI.
    env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}
    with tempfile.TemporaryDirectory() as folder:
        trace = Path(folder) / "git.txt"
        env["GIT_TRACE"] = str(trace)
        before, began = children_time(), time.monotonic()
        done = subprocess.run(
            [*PYTEST, *arguments], cwd=project, env=env, capture_output=True, text=True, check=False
        )
        wall, processor = time.monotonic() - began, children_time() - before
        gits = trace.read_text(errors="replace").count("trace: built-in: git ")
    said = [line for line in done.stdout.splitlines() if " passed" in line or " failed" in line]
    return Run(label, wall, processor, gits, done.returncode, "".join(said).strip("= "))


def main() -> int:
    """Alternate the two projects and print one line for each run."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--every", type=int, default=1, help="take every n-th shared test")
    parser.add_argument("arguments", nargs="+", help="what pytest is given, after --")
    args = parser.parse_args()
    if args.every > 1:
        there = set(names(args.new, args.arguments))
        shared = [name for name in names(args.old, args.arguments) if name in there]
        if not shared:
            parser.error("the two projects share no test that the arguments select")
        args.arguments = shared[:: args.every]
        print(f"{len(args.arguments)} of the {len(shared)} tests that both projects have")
    print(f"{'':4} {'wall':>9}  {'processor':>10}  {'git runs':>8}")
    for _ in range(args.rounds):
        for label, project in (("old", args.old), ("new", args.new)):
            print(measure(label, project.resolve(), args.arguments), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
