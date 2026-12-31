#!/usr/bin/env python3
"""Refuse a change to a committed check that nobody agreed to before. Standard library only.

A test that is edited until it passes shows nothing about the code. So a check that is
committed is locked, and the work that it judges does not change it. The locked files are
the tests, the tools, the hooks, the CI workflow and the pre-commit configuration
(``LOCKED``), and the tables of ``pyproject.toml`` that set how strict ruff, mypy and pytest
are. A new check is not locked until it is committed.

Two things allow a change:

- the approved registration of the step names the file in the row ``Checks that change`` of
  its Discretion part, which a person read before the work (``sequencing.md`` 5.8). A setup
  row has no such part, and names the files after ``Checks that change:`` in its
  done-condition, which the approval of the plan locks;
- the task of the row names the file under its checks, which the user approved with the
  task;
- ``docs/plan/task-log.jsonl`` holds the change with its reason, written by ``python3
  tools/tasks.py note <path> --reason "<why>"``. Inside a task that the user approved, that
  entry is enough, and the acceptance of the task shows it to the user. Without such a task,
  for example after an update of the template, the entry is a request, and the change counts
  once the user has allowed it (``tools/approve.py``). A row of the decision log allows
  nothing by itself, because every author can write one.

A path that ends with ``/`` allows everything in that folder. Patterns are not read.

The hook ``guard_checks.py`` uses the same rules to stop an agent's edit before it happens.
This check reads the diff, so it holds for every author and every way of writing a file.

Usage
-----
``python3 tools/check_locks.py --worktree``
    Compare the files on disk with the last commit, and the last commit with the point where
    this branch left the default branch. Used by ``tools/verify.py``.
``python3 tools/check_locks.py --staged``
    Compare the staged files with the last commit. Used by pre-commit.
``python3 tools/check_locks.py --base origin/main``
    Compare ``HEAD`` with its merge base with ``origin/main``. Used by CI.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import approvals
import step_record
import tasks

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
LOCKED = (
    "tests/",
    "tools/",
    "contracts/build.py",
    "contracts/selftest.py",
    ".claude/hooks/",
    ".claude/settings.json",
    ".github/workflows/",
    ".pre-commit-config.yaml",
)
PYPROJECT = "pyproject.toml"
STRICTNESS = ("tool.ruff", "tool.mypy", "tool.pytest")
DECISION_LOG = "docs/plan/README.md"
DEFAULT_BRANCHES = ("origin/HEAD", "origin/main", "origin/master", "main", "master")
CHECKS_ROW = re.compile(r"^\|[ \t]*Checks that change[ \t]*\|([^|\n]*)\|", re.MULTILINE)
CHECKS_NOTE = re.compile(r"\bChecks that change:([^\n]*)")
TABLE = re.compile(r"^\[+[ \t]*([^\]]+?)[ \t]*\]+[ \t]*(?:#.*)?$")


class LockError(Exception):
    """Git could not answer, so whether a check changed is unknown."""


def covers(declared: str, path: str) -> bool:
    """Return whether the declared file, or folder that ends with ``/``, holds *path*."""
    return declared == path or (declared.endswith("/") and path.startswith(declared))


def is_check(path: str) -> bool:
    """Return whether *path* is a file that this module locks."""
    return any(covers(entry, path) for entry in LOCKED)


def declared_by(record: step_record.StepRecord) -> set[str]:
    """Return the checks that an approved, unaltered registration allows to change."""
    if not record.approved or record.field("Registered") != record.registration_hash():
        return set()
    if record.kind == "setup":
        row = CHECKS_NOTE.search(record.part("Done when"))
    else:
        row = CHECKS_ROW.search(record.part("Discretion"))
    return set(re.findall(r"`([^`]+)`", row.group(1))) if row else set()


def undeclared_tests(root: Path) -> dict[int, list[str]]:
    """Return the rows of the plan whose Tests cell names a test that stays locked for them.

    A test that is committed cannot be edited while the row is in work, unless the registration
    that the approval of the plan locks names it. A row that has a record, is closed or
    dropped, or whose registration is not in the plan yet is left out.
    """
    import plan_steps

    locks = Locks(root)
    started = {record.number for record in step_record.StepRecords(root).all()}
    found: dict[int, list[str]] = {}
    for number, row in sorted(plan_steps.StepsTable.load(root, required=False).rows.items()):
        block = step_record.plan_row(root, number)
        if number in started or row.status in ("closed", "dropped"):
            continue
        if row.kind == "setup":
            stated = CHECKS_NOTE.search(row.done_when)
        elif block is not None:
            stated = CHECKS_ROW.search(step_record.plan_parts(block).get("Discretion", ""))
        else:
            continue
        opened = re.findall(r"`([^`]+)`", stated.group(1)) if stated else []
        named = {text.split("::")[0].strip() for text in re.findall(r"`([^`]+)`", row.tests)}
        held = [
            path
            for path in sorted(named)
            if path.startswith("tests/")
            and (root / path).is_file()
            and locks.committed(path)
            and not any(covers(entry, path) for entry in opened)
        ]
        if held:
            found[number] = held
    return found


def strictness(text: str) -> str:
    """Return the tables of a ``pyproject.toml`` that set how strict the checks are."""
    kept: list[str] = []
    inside = False
    for line in text.splitlines():
        table = TABLE.match(line)
        if table:
            name = table.group(1)
            inside = any(name == s or name.startswith(f"{s}.") for s in STRICTNESS)
        if inside and line.strip() and not line.lstrip().startswith("#"):
            kept.append(line.rstrip())
    return "\n".join(kept)


class Locks:
    """The locked checks of one repository, read from git and from the step records."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def git(self, *args: str) -> str:
        """Return the output of a git command, or raise :class:`LockError`."""
        done = subprocess.run(
            ["git", *args], cwd=self.root, capture_output=True, text=True, check=False
        )
        if done.returncode != 0:
            raise LockError(f"git {args[0]} failed: {done.stderr.strip()}")
        return done.stdout

    def resolves(self, ref: str) -> bool:
        """Return whether *ref* refers to a commit."""
        command = ["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"]
        return subprocess.run(command, cwd=self.root, capture_output=True).returncode == 0

    def committed(self, path: str) -> bool:
        """Return whether the last commit holds *path*."""
        return self.resolves("HEAD") and bool(self.git("ls-tree", "HEAD", "--", path).strip())

    def branch_point(self) -> str | None:
        """Return where this branch left the default branch, or ``None`` without one."""
        for ref in DEFAULT_BRANCHES:
            if self.resolves(ref):
                return self.git("merge-base", ref, "HEAD").strip()
        return None

    def open_declarations(self) -> set[str]:
        """Return what the records of work that is not closed allow to change."""
        records = [r for r in step_record.StepRecords(self.root).all() if r.state != "closed"]
        held = tasks.of(self.root)
        named = {
            check for r in records if r.task in held.table for check in held.table[r.task].checks
        }
        return {d for r in records for d in declared_by(r)} | named

    def in_force(self) -> bool:
        """Return whether a step is approved and not closed, so that checks judge its work."""
        records = step_record.StepRecords(self.root).all()
        return any(r.approved and r.state != "closed" for r in records)

    def _declarations(self, before: str, after: str | None, ends: list[str]) -> set[str]:
        """Return what the records, the tasks and the recorded reasons of this change allow.

        A closed record counts only when the change itself holds it, so that an agreement for
        a finished step does not allow a later edit. Its task adds the checks that the task
        names. A recorded reason counts when the earlier state does not hold it, and when it
        belongs to a task that the user approved or the user allowed it. *ends* are the git
        arguments of the diff.
        """
        held = tasks.of(self.root)
        history = step_record.History(self.root)
        backing = step_record.Backing(self.root)
        records = (
            step_record.StepRecords(self.root).all()
            if after is None
            else [backing.of(record) for record in history.records_at(after) or []]
        )
        allowed: set[str] = set()
        for record in records:
            earlier = history.record_at(before, record.name)
            changed = earlier is None or earlier.text != record.text
            if record.state != "closed" or changed:
                allowed |= declared_by(record)
                task = held.table.get(record.task)
                allowed |= task.checks if task is not None else set()
        within = "" if ends[0] == "--cached" else after
        return allowed | tasks.allowed_since(self.root, before, within)

    def _text(self, ref: str | None, path: str) -> str:
        """Return *path* at *ref*, on disk when *ref* is ``None``; an absent file is empty."""
        if ref is None:
            target = self.root / path
            return target.read_text(encoding="utf-8") if target.is_file() else ""
        if not self.git("ls-tree", ref, "--", path).strip():
            return ""
        return self.git("show", f"{ref}:{path}")

    def violations(self, before: str, after: str | None, staged: bool = False) -> list[str]:
        """Return the checks that changed between two states and that nothing allows.

        *after* is a commit, or ``None`` for the files on disk; *staged* reads the index.
        """
        ends = ["--cached", before] if staged else [before] if after is None else [before, after]
        listing = self.git("diff", "--name-status", "--no-renames", "-z", *ends).split("\0")
        changed = [
            listing[i + 1]
            for i in range(0, len(listing) - 1, 2)
            if listing[i] != "A" and is_check(listing[i + 1])
        ]
        if staged:
            now = self.git("show", f":{PYPROJECT}") if self.committed(PYPROJECT) else ""
        else:
            now = self._text(after, PYPROJECT)
        if strictness(self._text(before, PYPROJECT)) != strictness(now):
            changed.append(PYPROJECT)
        allowed = self._declarations(before, after, ends)
        return sorted(p for p in changed if not any(covers(a, p) for a in allowed))


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--worktree", action="store_true")
    mode.add_argument("--staged", action="store_true")
    mode.add_argument("--base")
    args = ap.parse_args()

    locks = Locks(args.root.resolve())
    try:
        if args.staged:
            if not locks.resolves("HEAD"):
                print("no commit yet, so no check is locked")
                return 0
            found = locks.violations("HEAD", None, staged=True)
        elif args.base:
            shared = locks.git("merge-base", args.base, "HEAD").strip()
            found = locks.violations(shared, "HEAD")
        else:
            found = locks.violations("HEAD", None)
            start = locks.branch_point()
            if start:
                found = sorted({*found, *locks.violations(start, "HEAD")})
    except LockError as error:
        print(f"FAIL {error}", file=sys.stderr)
        return 2
    print(f"{len(found)} locked checks changed without an agreement")
    for path in found:
        print(f"  FAIL {path} changed", file=sys.stderr)
    if found:
        print(
            "  A committed check changes only when the registration of the step names it in the "
            "row 'Checks that change', when its task names it, or when a reason is recorded for "
            'it as the file now reads: `python3 tools/tasks.py note <path> --reason "<why>"`, '
            f"with {approvals.LOG} in the same commit. Inside a task that the user approved, "
            "that entry is enough. Outside one, the user allows the change first: `python3 "
            "tools/approve.py` lists it. A row of the decision log allows nothing by itself. "
            "Otherwise restore it, and report what the check shows.",
            file=sys.stderr,
        )
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
