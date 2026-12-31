#!/usr/bin/env python3
"""The two files that hold what was decided: the user's approvals, and the agents' decisions.

``docs/plan/approvals.jsonl`` holds what the user approved. An entry is written when the user
chooses the approval in the question prompt, or types it in a terminal of their own
(``tools/approve.py``). A line such as ``Status: approved`` in the plan or in a step record
shows the state to a reader, and it counts only when an entry of this file agrees.

``docs/plan/task-log.jsonl`` holds what an agent decided by itself inside a task that the
user approved (``tools/tasks.py``): a row that it registered or dropped, a frozen value or a
committed check that it changed, a file that it changed outside the folders of the task, and
a task that it stopped or brought to its endpoint.

Both files only grow. One line is one entry. It states when it was made, by whom, what it
holds (``items``), and the entries that were the newest ones when it was made (``prev``).
The id of an entry is a hash of its text. Two rules decide whether an entry counts.

- It names, under ``prev``, only entries that stand above it in the file.
- No entry counts while the file lacks a line that the last commit holds. ``step_record.py
  check`` compares the file with the earlier commit in the same way, before a commit and in
  CI, so a line that was removed or changed shows.

Nothing in these files proves that a person wrote an entry. The fields ``key`` and
``signature`` are empty today. They are kept so that a signature can be added to an entry
later without a change of the format.

Standard library only, because the hooks import this module before any venv exists.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import cached_property
from pathlib import Path
from typing import Any

FILE = "docs/plan/approvals.jsonl"
LOG = "docs/plan/task-log.jsonl"
EXCEPTION = "exception"
TOOL = "the tools"

Item = dict[str, Any]


# What a command of the user answers when neither the command nor git names the user.
NOBODY = (
    "nobody is named as the one who decided. Set your name with "
    '`git config user.name "<your name>"`, or pass `--by "<your name>"` in a terminal'
)


class ApprovalError(Exception):
    """An entry could not be written or read; the message says what to do next."""


def canonical(value: object) -> str:
    """Return *value* as JSON with one spelling, so that a hash of it is stable."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(value: object, length: int = 16) -> str:
    """Return the first *length* hex digits of the hash of *value* in its one spelling."""
    return hashlib.sha256(canonical(value).encode()).hexdigest()[:length]


@dataclass(frozen=True)
class Entry:
    """One line of an entries file."""

    at: str
    by: str
    items: tuple[Item, ...]
    prev: tuple[str, ...]
    line: str = ""
    key: str = ""
    signature: str = ""

    @classmethod
    def parse(cls, line: str) -> Entry | None:
        """Return the entry that *line* holds, or ``None`` when it does not hold one."""
        try:
            held = json.loads(line)
        except ValueError:
            return None
        if not isinstance(held, dict):
            return None
        items, prev = held.get("items"), held.get("prev")
        texts = [held.get(name, "") for name in ("at", "by", "key", "signature")]
        if not all(isinstance(text, str) for text in texts) or not texts[0] or not texts[1]:
            return None
        if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
            return None
        if not isinstance(prev, list) or not all(isinstance(one, str) for one in prev):
            return None
        at, by, key, signature = (str(text) for text in texts)
        return cls(at, by, tuple(items), tuple(prev), line, key, signature)

    @property
    def body(self) -> dict[str, object]:
        """Return what the id covers: everything but the signature."""
        return {
            "at": self.at,
            "by": self.by,
            "key": self.key,
            "items": list(self.items),
            "prev": list(self.prev),
        }

    @cached_property
    def id(self) -> str:
        """Return the hash of the entry, by which a later entry names this one."""
        return digest(self.body, 32)

    def text(self) -> str:
        """Return the line that holds this entry."""
        return canonical({**self.body, "signature": self.signature})


class Entries:
    """One entries file of one repository, read once."""

    def __init__(self, root: Path, file: str = FILE) -> None:
        self.root = root
        self.file = file
        self.path = root / file

    @cached_property
    def lines(self) -> list[str]:
        """The lines of the file that hold text."""
        if not self.path.is_file():
            return []
        text = self.path.read_text(encoding="utf-8", errors="replace")
        return [line.strip() for line in text.splitlines() if line.strip()]

    def committed(self, ref: str = "HEAD") -> list[str] | None:
        """Return the lines of the file at *ref*, or ``None`` when git holds none there.

        An empty *ref* names the index.
        """
        try:
            done = subprocess.run(
                ["git", "show", f"{ref}:./{self.file}"],
                cwd=self.root,
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return None
        if done.returncode != 0:
            return None
        return [line.strip() for line in done.stdout.splitlines() if line.strip()]

    def lost(self, before: list[str] | None, after: list[str]) -> list[str]:
        """Return why *after* is not *before* with entries added, or nothing."""
        missing = len(set(before or []) - set(after))
        if not missing:
            return []
        return [
            f"{self.file} lacks {missing} entry(ies) that the commit holds. The file only "
            "grows: restore the line(s), and state a correction as a new entry"
        ]

    @cached_property
    def damage(self) -> list[str]:
        """Why no entry counts: the file lost a line that the last commit holds."""
        return self.lost(self.committed(), self.lines)

    @cached_property
    def _read(self) -> tuple[list[Entry], list[str]]:
        """The entries that count, in file order, and why each other line does not count."""
        refused = list(self.damage)
        if refused:
            return [], refused
        sound: list[Entry] = []
        known: set[str] = set()
        for number, line in enumerate(self.lines, start=1):
            entry = Entry.parse(line)
            if entry is None:
                reason = "it is not an entry"
            elif entry.id in known:
                reason = "it repeats an earlier entry"
            elif any(one not in known for one in entry.prev):
                reason = "it names an earlier entry that the file does not hold above it"
            else:
                sound.append(entry)
                known.add(entry.id)
                continue
            refused.append(f"{self.file} line {number}: {reason}")
        return sound, refused

    @property
    def entries(self) -> list[Entry]:
        """The entries that count, oldest first."""
        return self._read[0]

    def problems(self) -> list[str]:
        """Return why lines of the file do not count."""
        return list(self._read[1])

    def find(self, what: str, **match: object) -> Iterator[tuple[Entry, Item]]:
        """Yield each item of kind *what* that counts and holds *match*, newest first."""
        for entry in reversed(self.entries):
            for item in reversed(entry.items):
                if item.get("what") == what and all(item.get(k) == v for k, v in match.items()):
                    yield entry, item

    def latest(self, what: str, **match: object) -> Item | None:
        """Return the newest item of kind *what* that counts and holds *match*, or ``None``."""
        return next((item for _, item in self.find(what, **match)), None)

    def added_since(self, ref: str) -> list[Entry]:
        """Return the entries that count and that the file at *ref* does not hold."""
        before = set(self.committed(ref) or [])
        return [entry for entry in self.entries if entry.line not in before]

    def git_name(self) -> str:
        """Return the name that git knows for the user of this checkout, or ``""``."""
        try:
            done = subprocess.run(
                ["git", "config", "user.name"],
                cwd=self.root,
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return ""
        return done.stdout.strip()

    def heads(self) -> list[str]:
        """Return the ids of the entries that count and that no later entry names."""
        named = {one for entry in self.entries for one in entry.prev}
        return [entry.id for entry in self.entries if entry.id not in named]

    def append(self, items: list[Item], by: str) -> Entry:
        """Append one entry that holds *items*, made by *by*.

        Raises
        ------
        ApprovalError
            Nothing is to be written, nobody is named, or the file lost a committed line.
        """
        name = " ".join(by.split())
        if not items:
            raise ApprovalError("there is nothing to record")
        if not name:
            raise ApprovalError(NOBODY)
        if self.damage:
            raise ApprovalError("; ".join(self.damage))
        at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        draft = Entry(at, name, tuple(items), tuple(self.heads()))
        entry = Entry.parse(draft.text())
        if entry is None:
            raise ApprovalError("the entry could not be written in the format of the file")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(entry.line + "\n")
        for cached in ("lines", "damage", "_read"):
            self.__dict__.pop(cached, None)
        return entry


def exceptions_since(root: Path, ref: str, within: str | None = None) -> set[str]:
    """Return the paths that the user's exceptions name and that *ref* does not hold.

    An exception allows one change of a frozen value or of a locked check. It counts for the
    change that brings it, so an entry that the earlier state holds already allows nothing
    new. *within* names the state that is checked, a commit or ``""`` for the index, and an
    entry that this state does not hold is left out, because it would not travel with the
    change. A path that ends with ``/`` names a folder.
    """
    held = of(root)
    kept = None if within is None else set(held.committed(within) or [])
    found: set[str] = set()
    for entry in held.added_since(ref):
        if kept is not None and entry.line not in kept:
            continue
        for item in entry.items:
            paths = item.get("paths") if item.get("what") == EXCEPTION else None
            found |= {str(path) for path in paths} if isinstance(paths, list) else set()
    return found


def excepted(path: str, allowed: set[str]) -> bool:
    """Return whether an exception names *path* or a folder that holds it."""
    return any(path == one or (one.endswith("/") and path.startswith(one)) for one in allowed)


_READ: dict[tuple[Path, str], tuple[tuple[int, int], Entries]] = {}


def _held(root: Path, file: str) -> Entries:
    """Return the entries file *file* of *root*, read again only when it has changed."""
    path = root / file
    try:
        found = path.stat()
        stamp = (found.st_mtime_ns, found.st_size)
    except OSError:
        stamp = (0, 0)
    held = _READ.get((root, file))
    if held is None or held[0] != stamp:
        held = (stamp, Entries(root, file))
        _READ[(root, file)] = held
    return held[1]


def of(root: Path) -> Entries:
    """Return the user's approvals of *root*."""
    return _held(root, FILE)


def log(root: Path) -> Entries:
    """Return the log of what agents decided inside the approved tasks of *root*."""
    return _held(root, LOG)
