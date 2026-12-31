#!/usr/bin/env python3
"""Run the suite of a generated project with its hooks and tools under one interpreter.

Usage, from the root of this repository::

    python3 diagnostics/python39/run_under.py --python /usr/bin/python3
    python3 diagnostics/python39/run_under.py --python /usr/bin/python3 --code-from 6b66af4

The first form generates a project from a clean clone of the current commit and runs its
test suite with ``TOOLS_PYTHON`` set to the interpreter. The second form first puts back the
hooks and the tools of an older commit, which shows what the same tests say about the code
from before the fix. Uncommitted changes are not part of the clone.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ANSWERS = {
    "project_name": "Verify Me",
    "end_goal": "State X is reached at a cost below Y on system Z.",
    "author_name": "A. Author",
    "author_email": "a@example.org",
    "package_name": "verify_me",
    "project_slug": "verify-me",
}
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
SUITE = ["uv", "run", "pytest", "-q", "-m", "not compute and not local_data", "-n", "8"]
CODE = ("template/tools/", "template/.claude/hooks/")


class TrialError(Exception):
    """A step of the trial did not run."""


class Trial:
    """A project that is generated from a clean clone of this repository."""

    def __init__(self, repo: Path, work: Path) -> None:
        self.repo = repo
        self.clone = work / "clone"
        self.project = work / "project"

    def _run(self, folder: Path, *command: str) -> str:
        """Run one command and return its output, or raise with what it printed."""
        done = subprocess.run(command, cwd=folder, capture_output=True, text=True, check=False)
        if done.returncode != 0:
            raise TrialError(f"{' '.join(command)}\n{done.stdout}\n{done.stderr}")
        return done.stdout

    def generate(self) -> None:
        """Clone the repository, generate the project from the clone and install it."""
        self._run(self.repo, "git", "clone", "-q", str(self.repo), str(self.clone))
        answers = [part for key, value in ANSWERS.items() for part in ("-d", f"{key}={value}")]
        copy = ["uvx", "copier", "copy", "--defaults", "--vcs-ref", "HEAD", *answers]
        self._run(self.clone, *copy, str(self.clone), str(self.project))
        self._run(self.project, "git", "init", "-q")
        self._run(self.project, "uv", "sync", "--all-extras", "-q")
        self._run(self.project, *GIT, "add", ".")
        self._run(self.project, *GIT, "commit", "-qm", "init")

    def put_back(self, ref: str) -> int:
        """Replace the hooks and the tools by those of an older commit, and count the files."""
        names = self._run(self.repo, "git", "ls-tree", "-r", "--name-only", ref, *CODE).split()
        for name in names:
            text = self._run(self.repo, "git", "show", f"{ref}:{name}")
            target = self.project / name[len("template/") :]
            target.write_text(text, encoding="utf-8")
        return len(names)

    def suite(self, python: str) -> subprocess.CompletedProcess[str]:
        """Run the test suite with the hooks and the tools started under ``python``."""
        return subprocess.run(
            SUITE,
            cwd=self.project,
            env={**os.environ, "TOOLS_PYTHON": python},
            capture_output=True,
            text=True,
            check=False,
        )


def report(python: str, done: subprocess.CompletedProcess[str]) -> None:
    """Print the version of the interpreter, the failures per test file and the totals."""
    version = subprocess.run([python, "--version"], capture_output=True, text=True, check=False)
    print(f"hooks and tools under: {version.stdout.strip() or version.stderr.strip()}")
    failed = re.findall(r"^(?:FAILED|ERROR) (tests/\w+\.py)", done.stdout, flags=re.MULTILINE)
    for name, count in sorted(Counter(failed).items()):
        print(f"{count:5d} failed in {name}")
    selected = re.search(r"selected (\d+) of \d+ collected tests", done.stdout)
    total = selected.group(1) if selected else "an unknown number of"
    print(f"{len(failed)} of {total} tests failed, and pytest ended with exit code {done.returncode}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--python", required=True, help="the interpreter of the hooks and tools")
    parser.add_argument("--code-from", help="a commit whose hooks and tools are put back first")
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[2]
    with tempfile.TemporaryDirectory() as work:
        trial = Trial(repo, Path(work))
        try:
            trial.generate()
            if args.code_from:
                count = trial.put_back(args.code_from)
                print(f"{count} hook and tool files are those of {args.code_from}")
            done = trial.suite(args.python)
        except TrialError as error:
            print(error, file=sys.stderr)
            return 2
    report(args.python, done)
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
