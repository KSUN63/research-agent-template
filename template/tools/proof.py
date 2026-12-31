#!/usr/bin/env python3
"""Receipts: the proof that a second agent looked, which the author of the work cannot write.

A review, and the second computation of a reported number, count only when the agent that
did them filed the result itself (``docs/rules/working-method.md`` 4.4). The agent files with
one command, ``tools/review.py file`` or ``tools/recompute.py file``. The hook
``.claude/hooks/guard_proof.py`` sees that call before it runs. Claude Code tells the hook
which agent made the call, and the hook admits it only from the agent whose role it is. For an
admitted call the hook leaves a **filing note**, and the command takes the note and writes a
**receipt** with the id of that agent.

The receipts are lines of ``docs/reviews/receipts.jsonl``, one JSON object each, append-only
and tracked, so that they travel with the branch and stand in the pull request. The filing
note is ``.claude/.proof_filing``, which git ignores. The guard denies an agent's write to
both files. A shell program that no guard recognises can still write them, and the check of
the receipts at each commit shows every new line to the reader of the pull request.

Standard library only, because the hooks import this module under the system ``python3``.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

RECEIPTS = Path("docs") / "reviews" / "receipts.jsonl"
NOTE = Path(".claude") / ".proof_filing"
# The kind of a receipt, and the agent file whose agent alone may file it.
ROLES = {"review": "independent-reviewer", "result": "result-verifier"}
NOTE_AGE = 120  # seconds between the admitted call and the command that takes the note
COMMON = ("id", "kind", "agent_id", "agent_type", "filed_at")
REQUIRED = {
    "review": (*COMMON, "state", "record", "record_sha256", "findings"),
    "result": (*COMMON, "row", "registration", "values", "reads", "how"),
}


class ProofError(Exception):
    """A receipt cannot be read or written, or a filing is not admitted."""


def checkout(folder: Path) -> Path:
    """Return the root of the git checkout that holds *folder*.

    Raises
    ------
    ProofError
        *folder* is in no git checkout.
    """
    try:
        done = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=folder,
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ProofError(f"git could not be asked about {folder}: {exc}") from exc
    if done.returncode != 0:
        raise ProofError(f"{folder} is in no git checkout")
    return Path(done.stdout.strip()).resolve()


def json_objects(text: str) -> list[dict[str, Any] | None]:
    """Return each line of *text* that is not empty as a JSON object, or ``None`` for another."""
    found: list[dict[str, Any] | None] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except ValueError:
            value = None
        found.append(value if isinstance(value, dict) else None)
    return found


def digest(text: str) -> str:
    """Return a hash of *text* that does not depend on the spaces at the ends of its lines."""
    lines = [line.rstrip() for line in text.strip().splitlines()]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


class Filing:
    """The note that the guard leaves for one admitted filing command."""

    def __init__(self, root: Path) -> None:
        self.path = root / NOTE

    def admit(self, kind: str, agent_id: str, agent_type: str, content: str) -> None:
        """Leave the note. Only ``guard_proof.py`` calls this, for a call that it admits."""
        note = {
            "kind": kind,
            "agent_id": agent_id,
            "agent_type": agent_type,
            "content": digest(content),
            "at": time.time(),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(note) + "\n", encoding="utf-8")

    def take(self, kind: str, content: str) -> dict[str, str]:
        """Return who files, and remove the note, so that it admits one command only.

        Raises
        ------
        ProofError
            No note admits this command: none exists, or it is of another kind, of other
            content or too old.
        """
        try:
            note = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            note = None
        self.path.unlink(missing_ok=True)
        role = ROLES[kind]
        fits = (
            isinstance(note, dict)
            and note.get("kind") == kind
            and note.get("agent_type") == role
            and note.get("content") == digest(content)
            and isinstance(note.get("at"), (int, float))
            and 0 <= time.time() - note["at"] <= NOTE_AGE
        )
        if not fits or not isinstance(note, dict):
            raise ProofError(
                f"this command files the work of the agent `{role}`, and nothing shows that "
                "such an agent runs it. It counts only as that agent's own tool call, in the "
                "form that its brief prints: the hook guard_proof.py admits the call and this "
                "command then writes the receipt. The author of the work does not file it"
            )
        return {"agent_id": str(note.get("agent_id") or ""), "agent_type": role}


class Receipts:
    """The receipts of one checkout, or of one commit of it."""

    def __init__(self, root: Path, commit: str = "") -> None:
        self.root = root
        self.commit = commit
        self.path = root / RECEIPTS

    def _text(self, path: Path) -> str | None:
        """Return the text of *path* in the checkout, or at the commit when one is set."""
        if not self.commit:
            full = self.root / path
            return full.read_text(encoding="utf-8", errors="replace") if full.is_file() else None
        done = subprocess.run(
            ["git", "show", f"{self.commit}:{path.as_posix()}"],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
        )
        return done.stdout if done.returncode == 0 else None

    def all(self) -> list[dict[str, Any]]:
        """Return every receipt that can be read. ``problems`` names the lines that cannot."""
        lines = json_objects(self._text(RECEIPTS) or "")
        return [value for value in lines if value is not None and not self._problem(value)]

    @staticmethod
    def _problem(receipt: dict[str, Any]) -> str:
        """Return what is wrong with the fields of one receipt, or ``""``."""
        kind = receipt.get("kind")
        if kind not in REQUIRED:
            return f"has the kind {kind!r}, not one of {', '.join(REQUIRED)}"
        missing = [key for key in REQUIRED[kind] if key not in receipt]
        if missing:
            return f"lacks {', '.join(missing)}"
        if receipt["agent_type"] != ROLES[kind]:
            return f"is of the agent {receipt['agent_type']!r}, not of `{ROLES[kind]}`"
        if receipt["id"] != Receipts._id(receipt):
            return "does not hold the id of its own content"
        return ""

    @staticmethod
    def _id(receipt: dict[str, Any]) -> str:
        """Return the id of a receipt, a hash of everything else that it holds."""
        rest = {key: value for key, value in receipt.items() if key != "id"}
        return hashlib.sha256(json.dumps(rest, sort_keys=True).encode()).hexdigest()[:16]

    def problems(self) -> list[str]:
        """Return every line of the file that is not a receipt, as complete sentences."""
        found = []
        for number, value in enumerate(json_objects(self._text(RECEIPTS) or ""), start=1):
            problem = self._problem(value) if value is not None else "is not a JSON object"
            if problem:
                found.append(f"{RECEIPTS} receipt {number} {problem}.")
        return found

    def removed_since(self, base: str) -> str | None:
        """Return a reason when a receipt that exists at *base* is no longer in the file.

        The lines are compared as a set, so a merge of the base branch, which may put its
        lines anywhere, does not count as a change.
        """
        before = Receipts(self.root, base)._text(RECEIPTS)
        if before is None:
            return None
        now = set((self._text(RECEIPTS) or "").splitlines())
        gone = [line for line in before.splitlines() if line.strip() and line not in now]
        if gone:
            return f"{len(gone)} receipt(s) of {RECEIPTS} at {base} were changed or removed."
        return None

    def add(self, kind: str, who: dict[str, str], **fields: Any) -> dict[str, Any]:
        """Append one receipt of the agent *who* and return it."""
        receipt: dict[str, Any] = {
            "kind": kind,
            **who,
            "filed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **fields,
        }
        receipt = {"id": self._id(receipt), **receipt}
        problem = self._problem(receipt)
        if problem:
            raise ProofError(f"the receipt {problem}")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(receipt, ensure_ascii=False, sort_keys=True) + "\n")
        return receipt

    def reviews(self, state: str) -> list[dict[str, Any]]:
        """Return the receipts of a review of *state* whose record still reads as it was filed."""
        found = []
        for receipt in self.all():
            if receipt["kind"] != "review" or receipt["state"] != state:
                continue
            text = self._text(Path(str(receipt["record"])))
            if text is not None and digest(reviewer_part(text)) == receipt["record_sha256"]:
                found.append(receipt)
        return found

    def results(self, row: int, registration: str) -> list[dict[str, Any]]:
        """Return the receipts of a second computation for *row* under its locked registration."""
        return [
            receipt
            for receipt in self.all()
            if receipt["kind"] == "result"
            and receipt["row"] == row
            and receipt["registration"] == registration
        ]


ANSWERS = "## Answers of the author"


def reviewer_part(text: str) -> str:
    """Return the part of a review record that the reviewer filed, above the author's answers."""
    return text.split(f"\n{ANSWERS}", 1)[0]


def result_content(row: int, values: list[str]) -> str:
    """Return the content of one filing of numbers, as the guard and the command both read it."""
    return "\n".join([str(row), *sorted(value.strip() for value in values)])
