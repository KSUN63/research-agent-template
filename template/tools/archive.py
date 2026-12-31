#!/usr/bin/env python3
"""Archive superseded plans, handoffs and drafts into one folder with an index.

A folder that adopts the template often holds several generations of plans, handoffs and
drafts, and a later session cannot tell which one is current. The cleanup row of an adopted
plan (``/adopt``) moves the superseded ones to ``docs/archive/``, keeping their relative
paths, and lists each in ``docs/archive/README.md`` with what superseded it.

A file that something still cites is not moved, because the citation would break. The tool
refuses the move and names the citing files. When a test, a release manifest or a closed
record cites the file, it stays in place. When a current document cites it, the citation is
changed first, or the citing document is archived in the same command. The planning records
that list the candidates (``docs/plan/adoption.md``, ``PLAN.md``, ``queue.md`` and the step
records) are not counted as citations.

Standard library only.

Usage
-----
``python3 tools/archive.py move <path> [<path> ...] --why "<what superseded it>"``
    Move tracked files with ``git mv`` and add a row of the index for each.
``python3 tools/archive.py check [--require]``
    Check that each archived file is in the index and at its archived path, that its old path
    is free, and that no file outside the planning records cites the old path. The exit code
    is 1 on a problem. When ``docs/archive/`` does not exist, the check prints
    ``not-verified``, because an absent archive is not a clean one. It then exits 0, since a
    project without an archive is in order, or 2 with ``--require``, which a cleanup that
    archives files uses so that it cannot pass with no archive.

.. note::
   A citation is found by the file's path from the repository root, as a whole path. A
   relative link such as ``../old.md`` and a bare file name are not found, so the step
   record of the cleanup states which kinds of citation were searched.
"""

from __future__ import annotations

import argparse
import datetime
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = "docs/archive"
INDEX = f"{ARCHIVE}/README.md"
HEADER = "| Archived file | Was at | Superseded by | Date |"
DIVIDER = "| --- | --- | --- | --- |"
INTRO = (
    "# Archive\n\n"
    "Superseded plans, handoffs and drafts, kept for the record. Nothing here is current.\n"
    "`tools/archive.py` writes this index; each row names what superseded the file.\n\n"
)
PLANNING_RECORDS = (
    "docs/plan/adoption.md",
    "docs/plan/PLAN.md",
    "docs/plan/queue.md",
    "docs/plan/steps/",
    f"{ARCHIVE}/",
)


class ArchiveError(Exception):
    """A move or the index breaks a rule of the archive."""


@dataclass(frozen=True)
class Row:
    """One row of the index."""

    archived: str
    was_at: str
    why: str
    date: str

    def line(self) -> str:
        """Return the row as a Markdown table line."""
        cells = (f"`{self.archived}`", f"`{self.was_at}`", self.why.replace("|", "/"), self.date)
        return "| " + " | ".join(cells) + " |"


class Archive:
    """The archive folder and its index in one repository."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def git(self, *args: str) -> str:
        """Run git in the repository and return its output."""
        done = subprocess.run(
            ["git", *args], cwd=self.root, capture_output=True, text=True, check=False
        )
        if done.returncode not in (0, 1):
            raise ArchiveError(f"git {' '.join(args)} failed: {done.stderr.strip()}")
        return done.stdout

    def tracked(self) -> list[str]:
        """Return the tracked files that exist in the working tree."""
        names = self.git("ls-files", "-z").split("\0")
        return [n for n in names if n and (self.root / n).is_file()]

    def rows(self) -> list[Row]:
        """Read the index; an absent index holds no row."""
        index = self.root / INDEX
        if not index.exists():
            return []
        rows = []
        for number, line in enumerate(index.read_text(encoding="utf-8").splitlines(), 1):
            if not line.startswith("|") or line in (HEADER, DIVIDER):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) != 4 or not all(cells):
                raise ArchiveError(f"{INDEX} line {number} is not a row of four cells")
            rows.append(Row(cells[0].strip("`"), cells[1].strip("`"), cells[2], cells[3]))
        return rows

    def citations(self, path: str, ignore: set[str]) -> list[str]:
        """Return the tracked files that cite ``path`` as a whole path from the root."""
        pattern = re.compile(r"(?<![\w./-])" + re.escape(path) + r"(?![\w/-])")
        citing = []
        for name in self.git("grep", "-l", "-F", "-e", path).splitlines():
            if name in ignore or name.startswith(PLANNING_RECORDS):
                continue
            if pattern.search((self.root / name).read_text(encoding="utf-8", errors="replace")):
                citing.append(name)
        return citing

    def move(self, paths: list[str], why: str) -> list[Row]:
        """Move tracked files into the archive and add their rows to the index."""
        if not why.strip():
            raise ArchiveError("--why must say what superseded the files")
        tracked = set(self.tracked())
        names = [Path(p).as_posix().removeprefix("./") for p in paths]
        for name in names:
            if name not in tracked:
                raise ArchiveError(f"{name} is not a tracked file; only tracked files move")
            if name.startswith(PLANNING_RECORDS):
                raise ArchiveError(f"{name} is a planning record or already archived")
            if (self.root / ARCHIVE / name).exists():
                raise ArchiveError(f"{ARCHIVE}/{name} exists already")
        blocked = {name: self.citations(name, set(names)) for name in names}
        blocked = {name: citing for name, citing in blocked.items() if citing}
        if blocked:
            lines = [f"  {name} is cited by {', '.join(c)}" for name, c in blocked.items()]
            raise ArchiveError(
                "nothing was moved, because these files are still cited:\n"
                + "\n".join(lines)
                + "\nKeep a file in place when a test, a release manifest or a closed record "
                "cites it. Otherwise change the citation first, or archive the citing file "
                "in the same command."
            )
        today = datetime.date.today().isoformat()
        rows = [Row(f"{ARCHIVE}/{name}", name, why.strip(), today) for name in names]
        for row in rows:
            (self.root / row.archived).parent.mkdir(parents=True, exist_ok=True)
            self.git("mv", row.was_at, row.archived)
        index = self.root / INDEX
        text = index.read_text(encoding="utf-8") if index.exists() else ""
        if HEADER not in text:
            text = (text or INTRO).rstrip("\n") + f"\n\n{HEADER}\n{DIVIDER}\n"
        text = text.rstrip("\n") + "\n" + "\n".join(row.line() for row in rows) + "\n"
        index.write_text(text, encoding="utf-8")
        return rows

    def check(self) -> list[str]:
        """Return each way in which the archive and its index disagree."""
        rows = self.rows()
        problems = []
        listed = {row.archived for row in rows}
        for row in rows:
            if not row.archived.startswith(f"{ARCHIVE}/"):
                problems.append(f"{row.archived} is not under {ARCHIVE}/")
            if not (self.root / row.archived).is_file():
                problems.append(f"{row.archived} is in the index and does not exist")
            if (self.root / row.was_at).exists():
                problems.append(f"{row.was_at} was archived and exists again at its old path")
            for citing in self.citations(row.was_at, set()):
                problems.append(f"{citing} cites {row.was_at}, which is now {row.archived}")
        archive = self.root / ARCHIVE
        if archive.is_dir():
            for path in sorted(archive.rglob("*")):
                name = path.relative_to(self.root).as_posix()
                if path.is_file() and name != INDEX and name not in listed:
                    problems.append(f"{name} is in the archive and not in the index")
        return problems


def main() -> int:
    """Parse the command line and run one command."""
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    sub = ap.add_subparsers(dest="command", required=True)
    move = sub.add_parser("move", help="archive tracked files")
    move.add_argument("paths", nargs="+")
    move.add_argument("--why", required=True, help="what superseded the files")
    check = sub.add_parser("check", help="check the archive against its index")
    check.add_argument(
        "--require", action="store_true", help="exit 2 when docs/archive/ does not exist"
    )
    args = ap.parse_args()
    archive = Archive(args.root.resolve())
    try:
        if args.command == "move":
            for row in archive.move(args.paths, args.why):
                print(f"archived {row.was_at} -> {row.archived}")
            return 0
        if not (archive.root / ARCHIVE).exists():
            print(f"not-verified: {ARCHIVE}/ does not exist, so no archive was checked.")
            return 2 if args.require else 0
        problems = archive.check()
    except ArchiveError as error:
        print(f"FAIL {error}", file=sys.stderr)
        return 1
    print(f"{len(archive.rows())} archived files, {len(problems)} problems")
    for problem in problems:
        print(f"  FAIL {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
