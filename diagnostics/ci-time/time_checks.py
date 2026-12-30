#!/usr/bin/env python3
"""Time each check that CI runs in a generated project, to show where the minutes go.

Usage::

    python3 diagnostics/ci-time/time_checks.py <the template repository> <a work folder>

It generates one project, builds its environment, then runs each check of
``template/.github/workflows/ci.yml.jinja`` on its own and prints how long each took. The
last lines name the slowest checks, which is the answer the exercise is after. The test
suite is run twice, once test after test and once with one worker per core, so that the two
numbers stand side by side.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path

ANSWERS = [
    "project_name=Timing",
    "package_name=timing",
    "project_slug=timing",
    "end_goal=State X is reached at a cost below Y on system Z.",
    "author_name=A. Author",
    "author_email=a@example.org",
]
CHECKS: list[list[str]] = [
    ["uv", "lock", "--check"],
    ["uv", "run", "python", "tools/baseline.py", "check"],
    ["uv", "run", "lint-imports"],
    ["uv", "run", "python", "contracts/build.py", "--check"],
    ["uv", "run", "python", "contracts/selftest.py"],
    ["uv", "run", "pytest", "-q", "-m", "not compute and not local_data"],
    ["uv", "run", "pytest", "-q", "-m", "not compute and not local_data", "-n", "auto"],
    ["uv", "run", "pre-commit", "run", "--all-files"],
]


class Timer:
    """Run commands in one folder and keep how long each one took."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.taken: list[tuple[float, int, str]] = []

    def run(self, *command: str) -> subprocess.CompletedProcess[str]:
        """Run one command, print its time and exit code, and keep both."""
        began = time.monotonic()
        done = subprocess.run(command, cwd=self.folder, capture_output=True, text=True, check=False)
        self.taken.append((time.monotonic() - began, done.returncode, " ".join(command)))
        print(f"{self.taken[-1][0]:7.1f} s  exit {done.returncode}  {' '.join(command)}")
        return done

    def total(self) -> float:
        """Return the seconds that every command took together."""
        return sum(seconds for seconds, _, _ in self.taken)

    def slowest(self, count: int = 5) -> list[tuple[float, int, str]]:
        """Return the *count* commands that took longest."""
        return sorted(self.taken, reverse=True)[:count]


def main() -> int:
    """Generate a project, time each check, and print the slowest."""
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    template, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    project = work / "project"
    timer = Timer(work)
    answers = [part for answer in ANSWERS for part in ("-d", answer)]
    timer.run(
        "uvx",
        "copier",
        "copy",
        "--defaults",
        "--trust",
        "--vcs-ref",
        "HEAD",
        *answers,
        str(template),
        str(project),
    )
    if not project.is_dir():
        print("the project was not generated; the line above says why")
        return 1
    timer.folder = project
    author = ["-c", "user.name=t", "-c", "user.email=t@example.org"]
    timer.run("git", "init", "-q")
    timer.run("uv", "sync", "--all-extras")
    timer.run("git", *author, "add", ".")
    timer.run("git", *author, "commit", "-qm", "init")
    for check in CHECKS:
        timer.run(*check)
    print(f"\n{timer.total():7.1f} s in all\n\nthe slowest:")
    for seconds, code, command in timer.slowest():
        print(f"{seconds:7.1f} s  exit {code}  {command}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
