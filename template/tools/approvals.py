#!/usr/bin/env python3
"""The approvals file: every decision of the user is an entry that the user signed.

``docs/plan/approvals.jsonl`` holds one entry on each line. An entry states when it was made,
who made it, the public half of the key that signed it, what it approves (``items``), and
the entries that were the newest ones when it was made (``prev``). The user signs the entry
with ``ssh-keygen -Y sign``, and every tool verifies it with ``ssh-keygen -Y verify``, which
needs only the public key. A line such as ``Status: approved`` in the plan or in a step
record shows the state to a reader, and it counts only when an entry of this file agrees.

Three rules decide whether an entry counts.

- The first line of the file names the first key and is signed with it. A later key counts
  when an entry that already counts names it in an ``approver`` item.
- An entry counts when its own signature verifies, or when a later entry that counts names
  it under ``prev``. The id of an entry is a hash of its text, so one signature covers the
  whole history behind it, and reading a long file costs one or two verifications.
- No entry counts while the file lacks a line that the last commit holds, or while its
  first line differs from the committed one.

Standard library only, because the hooks import this module before any venv exists.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import cached_property
from pathlib import Path
from typing import Any

FILE = "docs/plan/approvals.jsonl"
NAMESPACE = "research-approval"
IDENTITY = "approver"
KEY_ENV = "APPROVAL_KEY"
KEY_POINTER = ".local/approval-key"
# The tests sign with a key that has no passphrase, and say so with this variable. Without it
# no such key signs, because every program of the machine could use it, an agent included.
UNPROTECTED_ENV = "APPROVAL_UNPROTECTED_KEY"
DEFAULT_KEY = "~/.ssh/research_approval_ed25519"
SSH_KEYGEN = "ssh-keygen"
APPROVER = "approver"
EXCEPTION = "exception"
# A public key as an entry states it: the type and the base64 text, and nothing else, because
# the text goes into the file of allowed signers that ``ssh-keygen`` reads.
PUBLIC_KEY = re.compile(r"^[a-z0-9@.-]+ [A-Za-z0-9+/]+={0,3}$")
SIGNATURE = re.compile(r"^[A-Za-z0-9+/]+={0,3}$")
ARMOR = ("-----BEGIN SSH SIGNATURE-----", "-----END SSH SIGNATURE-----")

Item = dict[str, Any]


class ApprovalError(Exception):
    """An approval could not be signed or read; the message says what the user does next."""


def _canonical(value: object) -> str:
    """Return *value* as JSON with one spelling, so that a hash of it is stable."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


@dataclass(frozen=True)
class Entry:
    """One line of the approvals file."""

    at: str
    by: str
    key: str
    items: tuple[Item, ...]
    prev: tuple[str, ...]
    signature: str
    line: str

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
        texts = [held.get(name) for name in ("at", "by", "key", "signature")]
        if not all(isinstance(text, str) for text in texts):
            return None
        if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
            return None
        if not isinstance(prev, list) or not all(isinstance(one, str) for one in prev):
            return None
        at, by, key, signature = (str(text) for text in texts)
        if not PUBLIC_KEY.match(key) or not SIGNATURE.match(signature):
            return None
        return cls(at, by, key, tuple(items), tuple(prev), signature, line)

    @property
    def message(self) -> bytes:
        """Return the text that the signature covers."""
        body = {
            "at": self.at,
            "by": self.by,
            "key": self.key,
            "items": list(self.items),
            "prev": list(self.prev),
        }
        return _canonical(body).encode()

    @cached_property
    def id(self) -> str:
        """Return the hash of the signed text, by which a later entry names this one."""
        return hashlib.sha256(self.message).hexdigest()[:32]

    def text(self) -> str:
        """Return the line that holds this entry."""
        body = json.loads(self.message)
        return _canonical({**body, "signature": self.signature})

    def names(self, key: str) -> bool:
        """Return whether this entry makes *key* the key of an approver."""
        return any(i.get("what") == APPROVER and i.get("key") == key for i in self.items)


class Signer:
    """The user's signing key, which ``ssh-keygen`` reads and this module never does."""

    def __init__(self, key: Path) -> None:
        self.key = key

    @classmethod
    def path(cls, root: Path) -> Path:
        """Return where the key of this project is: the variable, the pointer, or the default."""
        named = os.environ.get(KEY_ENV, "").strip()
        pointer = root / KEY_POINTER
        if not named and pointer.is_file():
            named = pointer.read_text(encoding="utf-8").strip()
        return Path(named or DEFAULT_KEY).expanduser()

    @classmethod
    def find(cls, root: Path) -> Signer:
        """Return the signer of this project.

        Raises
        ------
        ApprovalError
            No key file exists where the project expects one.
        """
        key = cls.path(root)
        if not key.is_file() or not Path(f"{key}.pub").is_file():
            raise ApprovalError(
                f"no signing key was found at {key}. `python3 tools/approve.py setup` creates "
                f"one, and the variable {KEY_ENV} or the file {KEY_POINTER} names another place"
            )
        return cls(key)

    @property
    def public(self) -> str:
        """Return the public half as an entry states it: the type and the base64 text."""
        words = Path(f"{self.key}.pub").read_text(encoding="utf-8").split()
        key = " ".join(words[:2])
        if not PUBLIC_KEY.match(key):
            raise ApprovalError(f"{self.key}.pub does not hold a public key")
        return key

    def protected(self) -> bool:
        """Return whether the key asks for a passphrase, so that only its owner can sign."""
        done = _run([SSH_KEYGEN, "-y", "-P", "", "-f", str(self.key)])
        return done.returncode != 0

    def sign(self, message: bytes) -> str:
        """Return the signature of *message* as one line of base64.

        ``ssh-keygen`` asks for the passphrase on the terminal. A protected key is therefore
        not tried without a terminal, where the question would reach nobody. A key without a
        passphrase does not sign at all, outside the tests.

        Raises
        ------
        ApprovalError
            The key did not sign.
        """
        asks = os.environ.get("SSH_ASKPASS")
        if not self.protected():
            if os.environ.get(UNPROTECTED_ENV) != "1":
                raise ApprovalError(
                    f"the key {self.key} has no passphrase, so every program of this machine "
                    "could sign with it, an agent included. Set a passphrase with "
                    f"`ssh-keygen -p -f {self.key}` and run the command again"
                )
        elif not sys.stdin.isatty() and not asks:
            raise ApprovalError(
                "the key asks for its passphrase, and this command has no terminal to ask on. "
                "An approval is the user's: the user runs the command in a terminal of their own"
            )
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "entry"
            target.write_bytes(message)
            command = [SSH_KEYGEN, "-Y", "sign", "-f", str(self.key), "-n", NAMESPACE, str(target)]
            try:
                done = subprocess.run(command, capture_output=True, text=True, check=False)
            except OSError as error:
                raise ApprovalError(f"{SSH_KEYGEN} could not start: {error}") from error
            written = Path(f"{target}.sig")
            if done.returncode != 0 or not written.is_file():
                raise ApprovalError(
                    f"the key did not sign: {done.stderr.strip() or 'no reason was given'}"
                )
            lines = written.read_text(encoding="utf-8").strip().splitlines()
        if len(lines) < 3 or (lines[0], lines[-1]) != ARMOR:
            raise ApprovalError(f"{SSH_KEYGEN} wrote a signature in a form that is not known")
        return "".join(lines[1:-1])


def _run(command: list[str], message: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    """Run ``ssh-keygen`` without a terminal; a program that cannot start has failed."""
    try:
        return subprocess.run(
            command,
            input=message,
            stdin=subprocess.DEVNULL if message is None else None,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        return subprocess.CompletedProcess(command, 127, b"", str(error).encode())


def verifies(entry: Entry) -> bool:
    """Return whether the signature of *entry* is one of the key that the entry names."""
    armored = "\n".join([ARMOR[0], *textwrap.wrap(entry.signature, 70), ARMOR[1], ""])
    with tempfile.TemporaryDirectory() as folder:
        signers, signature = Path(folder) / "signers", Path(folder) / "signature"
        signers.write_text(f"{IDENTITY} {entry.key}\n", encoding="utf-8")
        signature.write_text(armored, encoding="utf-8")
        command = [SSH_KEYGEN, "-Y", "verify", "-f", str(signers), "-I", IDENTITY]
        command += ["-n", NAMESPACE, "-s", str(signature)]
        return _run(command, entry.message).returncode == 0


class Approvals:
    """The approvals file of one repository, read once."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.path = root / FILE

    @cached_property
    def lines(self) -> list[str]:
        """The lines of the file that hold text."""
        if not self.path.is_file():
            return []
        text = self.path.read_text(encoding="utf-8", errors="replace")
        return [line.strip() for line in text.splitlines() if line.strip()]

    def committed(self, ref: str = "HEAD") -> list[str] | None:
        """Return the lines of the file at *ref*, or ``None`` when git holds none there."""
        try:
            done = subprocess.run(
                ["git", "show", f"{ref}:./{FILE}"],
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

    @staticmethod
    def lost(before: list[str] | None, after: list[str]) -> list[str]:
        """Return why *after* is not *before* with entries added, or nothing."""
        if not before:
            return []
        found = []
        if not after or after[0] != before[0]:
            found.append(
                f"the first entry of {FILE} differs from the committed one, and that entry "
                "names the first key"
            )
        missing = len(set(before) - set(after))
        if missing:
            found.append(f"{FILE} lacks {missing} entry(ies) that the commit holds")
        return found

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
        known: dict[str, Entry] = {}
        for number, line in enumerate(self.lines, start=1):
            entry = Entry.parse(line)
            reason = self._unsound(entry, number, known)
            if entry is None or reason:
                refused.append(f"{FILE} line {number}: {reason}")
                continue
            sound.append(entry)
            known[entry.id] = entry
        vouched: set[str] = set()
        valid: list[Entry] = []
        for entry in reversed(sound):
            if entry.id in vouched or verifies(entry):
                valid.append(entry)
                vouched.update(entry.prev)
            else:
                refused.append(
                    f"{FILE}: the entry of {entry.at} by {entry.by} carries no signature of "
                    "the key that it names, so it does not count"
                )
        return valid[::-1], refused

    def _unsound(self, entry: Entry | None, number: int, known: dict[str, Entry]) -> str:
        """Return why line *number* cannot count whatever its signature is, or ``""``."""
        if entry is None:
            return "it is not an entry"
        if entry.id in known:
            return "it repeats an earlier entry"
        if any(one not in known for one in entry.prev):
            return "it names an earlier entry that the file does not hold above it"
        if number == 1:
            return "" if entry.names(entry.key) and not entry.prev else "it names no first key"
        if not entry.prev:
            return "only the first line may stand without an earlier entry"
        if not any(self._enrolled(entry.key, known[one], known) for one in entry.prev):
            return "no earlier entry makes its key the key of an approver"
        return ""

    def _enrolled(self, key: str, entry: Entry, known: dict[str, Entry]) -> bool:
        """Return whether *entry* or an entry behind it makes *key* the key of an approver."""
        seen: set[str] = set()
        queue = [entry]
        while queue:
            one = queue.pop()
            if one.id in seen:
                continue
            seen.add(one.id)
            if one.names(key):
                return True
            queue += [known[earlier] for earlier in one.prev]
        return False

    @property
    def entries(self) -> list[Entry]:
        """The entries that count, oldest first."""
        return self._read[0]

    def problems(self) -> list[str]:
        """Return why lines of the file do not count."""
        return list(self._read[1])

    def approvers(self) -> dict[str, str]:
        """Return each key that may sign, with the name that it was given."""
        found: dict[str, str] = {}
        for entry in self.entries:
            for item in entry.items:
                if item.get("what") == APPROVER and isinstance(item.get("key"), str):
                    found[item["key"]] = str(item.get("name") or entry.by)
        return found

    def find(self, what: str, **match: object) -> Iterator[tuple[Entry, Item]]:
        """Yield each item of kind *what* that counts and holds *match*, newest first."""
        for entry in reversed(self.entries):
            for item in entry.items:
                if item.get("what") == what and all(item.get(k) == v for k, v in match.items()):
                    yield entry, item

    def latest(self, what: str, **match: object) -> Item | None:
        """Return the newest item of kind *what* that counts and holds *match*, or ``None``."""
        return next((item for _, item in self.find(what, **match)), None)

    def added_since(self, ref: str) -> list[Entry]:
        """Return the entries that count and that the file at *ref* does not hold."""
        before = set(self.committed(ref) or [])
        return [entry for entry in self.entries if entry.line not in before]

    def _git_name(self) -> str:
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

    def sign(self, items: list[Item], by: str = "", signer: Signer | None = None) -> Entry:
        """Append one entry that holds *items*, signed with the user's key.

        The first entry of a project also names its key as that of the first approver, with
        the name *by* or the one that git knows.

        Raises
        ------
        ApprovalError
            The key is missing, is not the key of an approver, or did not sign.
        """
        if not items:
            raise ApprovalError("there is nothing to sign")
        if self.damage:
            raise ApprovalError("; ".join(self.damage))
        signer = signer or Signer.find(self.root)
        key = signer.public
        known = self.approvers()
        first = not self.lines
        name = " ".join((by or known.get(key, "") or (self._git_name() if first else "")).split())
        if first and not any(i.get("what") == APPROVER and i.get("key") == key for i in items):
            items = [{"what": APPROVER, "key": key, "name": name}, *items]
        if not first and key not in known:
            raise ApprovalError(
                f"the key {signer.key} is not the key of an approver of this project. {FILE} "
                f"names {len(known)} key(s), and none is this one. An approver adds a key with "
                "`python3 tools/approve.py setup --add <public key file>`"
            )
        if not name:
            raise ApprovalError("--by states who approves, because git knows no user.name here")
        at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        draft = Entry(at, name, key, tuple(items), tuple(self.heads()), "", "")
        signed = Entry(at, name, key, draft.items, draft.prev, signer.sign(draft.message), "")
        entry = Entry.parse(signed.text())
        if entry is None or not verifies(entry):
            raise ApprovalError("the signature that the key gave does not verify")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(entry.line + "\n")
        for cached in ("lines", "damage", "_read"):
            self.__dict__.pop(cached, None)
        return entry


def exceptions_since(root: Path, ref: str, within: str | None = None) -> set[str]:
    """Return the paths that the user's signed exceptions name and that *ref* does not hold.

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
    """Return whether a signed exception names *path* or a folder that holds it."""
    return any(path == one or (one.endswith("/") and path.startswith(one)) for one in allowed)


_READ: dict[Path, tuple[tuple[int, int], Approvals]] = {}


def of(root: Path) -> Approvals:
    """Return the approvals file of *root*, read again only when the file has changed.

    One process asks many questions of the same file, and each reading verifies a signature.
    """
    path = root / FILE
    try:
        found = path.stat()
        stamp = (found.st_mtime_ns, found.st_size)
    except OSError:
        stamp = (0, 0)
    held = _READ.get(root)
    if held is None or held[0] != stamp:
        held = (stamp, Approvals(root))
        _READ[root] = held
    return held[1]
