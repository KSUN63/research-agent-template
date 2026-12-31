#!/usr/bin/env python3
"""Break the ticket tool on purpose, one way at a time, and see that its tests notice.

Usage::

    python3 diagnostics/ticket-tests/break_the_tool.py <generated project> [--workers 8]

The project needs its environment (``uv sync --all-extras``) and no changes that are not
committed. Each case edits one tool in the project, runs ``tests/test_tickets.py``, prints
which tests noticed, and restores the file. The exit code is 1 when a case went unnoticed.
The first case changes nothing, and its run also shows whether a test wrote to the repository
that all of them copy.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Case:
    """One edit of one tool, and what it breaks."""

    what: str
    file: str = ""
    old: str = ""
    new: str = ""


CASES = (
    Case("nothing is broken"),
    Case(
        "the list of worktrees outlives one reading of the plan",
        "tools/step_record.py",
        "    @cached_property\n    def worktrees(self) -> list[Path]:\n",
        "    _kept: dict[Path, list[Path]] = {}\n\n"
        "    @property\n    def worktrees(self) -> list[Path]:\n"
        "        if self.root not in self._kept:\n"
        "            self._kept[self.root] = self.listed()\n"
        "        return self._kept[self.root]\n\n"
        "    def listed(self) -> list[Path]:\n",
    ),
    Case(
        "a linked worktree is taken for the main checkout",
        "tools/tickets.py",
        'if (root / ".git").is_dir():',
        'if (root / ".git").exists():',
    ),
    Case(
        "the records in other worktrees are not seen",
        "tools/step_record.py",
        "for path in self.worktrees]",
        "for path in []]",
    ),
    Case(
        "a row starts although its folder is in use",
        "tools/plan_steps.py",
        "def shared_folders(",
        "def shared_folders(*_: object) -> list[str]:\n    return []\n\n\ndef unused(",
    ),
    Case(
        "important work ends without a review",
        "tools/tickets.py",
        "        missing += self._unreviewed(ticket, head)\n",
        "",
    ),
    Case(
        "a ticket ends although the verify command fails",
        "tools/tickets.py",
        "            missing += self._unverified(ticket)\n",
        "            pass\n",
    ),
)


class Project:
    """A generated project whose tools are broken and restored."""

    def __init__(self, root: Path, workers: int) -> None:
        self.root, self.workers = root, workers

    def git(self, *args: str, where: Path | None = None) -> str:
        """Return what one git command prints."""
        done = subprocess.run(
            ["git", *args], cwd=where or self.root, capture_output=True, text=True, check=True
        )
        return done.stdout.strip()

    def noticed(self, case: Case) -> list[str]:
        """Return the tests that fail while *case* is in place, or none."""
        if case.file:
            path = self.root / case.file
            text = path.read_text(encoding="utf-8")
            if text.count(case.old) != 1:
                raise SystemExit(f"{case.file} does not hold the text of the case: {case.what}")
            path.write_text(text.replace(case.old, case.new), encoding="utf-8")
        with tempfile.TemporaryDirectory() as folder:
            try:
                command = ["uv", "run", "pytest", "tests/test_tickets.py", "-p", "no:cacheprovider"]
                command += ["-n", str(self.workers), "--basetemp", f"{folder}/pytest"]
                done = subprocess.run(
                    command, cwd=self.root, capture_output=True, text=True, check=False
                )
            finally:
                self.git("checkout", "--", "tools")
            if not case.file:
                self.shared_repositories(Path(folder))
        found = re.findall(r"^FAILED \S+?::(\w+)", done.stdout, flags=re.MULTILINE)
        failed = sorted(set(found))
        if done.returncode not in (0, 1) and not failed:
            raise SystemExit(f"pytest could not run the case: {case.what}\n{done.stdout[-1500:]}")
        return failed

    def shared_repositories(self, folder: Path) -> None:
        """Print whether the repositories that the tests copy are as they were built."""
        built = list(folder.glob("pytest/**/approved0/project"))
        changed = [
            path
            for path in built
            if self.git("status", "--porcelain", where=path)
            or self.git("rev-list", "--count", "--all", where=path) != "1"
            or len(self.git("worktree", "list", where=path).splitlines()) != 1
            or list(path.glob(".local/*")) != [path / ".local" / "environment.json"]
        ]
        print(f"{len(built)} shared repositories were built, and {len(changed)} of them changed")


def main() -> int:
    """Run every case and return 1 when one went unnoticed."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("project", type=Path)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    project = Project(args.project.resolve(), args.workers)
    if project.git("status", "--porcelain"):
        raise SystemExit("the project holds changes that are not committed")
    unnoticed = 0
    for case in CASES:
        failed = project.noticed(case)
        wrong = bool(failed) != bool(case.file)
        unnoticed += wrong
        said = f"{len(failed)} test(s) fail, such as" if failed else "every test passes"
        print(f"{'WRONG' if wrong else 'ok':5}  {case.what}: {said}", flush=True)
        for name in failed[:4]:
            print(f"         {name}", flush=True)
    return int(bool(unnoticed))


if __name__ == "__main__":
    raise SystemExit(main())
