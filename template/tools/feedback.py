#!/usr/bin/env python3
"""What the user said about how to work: short-term notes and permanent preferences.

When the user states a preference, corrects the agent or answers a question about how the
work should be done, the agent records a note. When the user gives the same answer again,
the agent confirms the note. A note confirmed ``PERMANENT_AT`` times is a permanent
preference: the SessionStart hook prints every permanent preference, and the agent reads
them before it asks the user a question (``memory-and-data.md`` 6.9). When the user gives a
different answer, the agent revises the note, and its count starts again at one.

``memory/feedback.jsonl`` is the record: one JSON object per line, append-only, tracked in
git. Standard library only, because the hooks import this module before any venv exists.

Usage
-----
``python3 tools/feedback.py add "Stage files by explicit path" --topic "git staging commit"``
    Record a new note. ``--quote`` holds the user's words, ``--context`` where it was said.
``python3 tools/feedback.py confirm F3 --quote "again, explicit paths"``
    The user gave the same answer again.
``python3 tools/feedback.py revise F3 "Stage with git add -p" --quote "..." [--evidence ...]``
    The user changed the answer. ``--evidence`` records what the agent showed, when the
    change followed a dispute by the agent.
``python3 tools/feedback.py search staging``
    Notes whose topic or statement shares a word with the terms.
``python3 tools/feedback.py match "text of a message"``
    Notes whose topic shares a word with the message; used by the UserPromptSubmit hook.
``python3 tools/feedback.py summary``
    The permanent preferences in full and the short-term notes by topic.
``python3 tools/feedback.py check [--base REF]``
    Check the format, and with ``--base`` that no line present at REF was changed.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LOG_PATH = Path("memory") / "feedback.jsonl"
PERMANENT_AT = 3
KINDS = ("note", "confirm", "revise")
COMMON = ("id", "kind", "recorded_at", "author", "quote", "context")
REQUIRED = {
    "note": (*COMMON, "topic", "statement"),
    "confirm": COMMON,
    "revise": (*COMMON, "statement"),
}
OPTIONAL = ("evidence",)
ID_PATTERN = re.compile(r"^F([1-9][0-9]*)$")
WORD = re.compile(r"[a-z0-9][a-z0-9_.-]*[a-z0-9]")
STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "that",
        "this",
        "with",
        "from",
        "have",
        "will",
        "what",
        "when",
        "should",
        "would",
        "could",
        "about",
        "into",
        "your",
        "they",
        "them",
        "then",
        "than",
        "there",
        "their",
        "which",
        "while",
        "been",
        "were",
        "also",
        "just",
        "only",
        "some",
        "more",
    }
)
ENDINGS = ("ing", "ed", "es", "s", "e")
MAX_MATCHES = 5
MAX_SHORT_TERM_LISTED = 10


class FeedbackError(Exception):
    """The record cannot be read, or a requested change is not valid."""


def words(text: str) -> set[str]:
    """Return the lower-case words of *text* that carry meaning, each with one common ending
    removed, so that "stage", "staged" and "staging" give the same word."""
    found = set()
    for word in WORD.findall(text.lower()):
        if len(word) < 4 or word in STOPWORDS:
            continue
        for ending in ENDINGS:
            if word.endswith(ending) and len(word) - len(ending) >= 3:
                word = word[: -len(ending)]
                break
        found.add(word)
    return found


@dataclass
class Note:
    """The present state of one note, derived from its events."""

    id: str
    topic: str
    statement: str
    count: int = 1

    @property
    def permanent(self) -> bool:
        """True once the same answer was given ``PERMANENT_AT`` times."""
        return self.count >= PERMANENT_AT

    def line(self) -> str:
        """Return the note as one line of text for the agent."""
        state = (
            f"permanent, given {self.count} times"
            if self.permanent
            else f"short-term, {self.count} of {PERMANENT_AT}"
        )
        return f"{self.id} ({state}) [{self.topic}]: {self.statement}"


class FeedbackLog:
    """The record ``memory/feedback.jsonl`` and the notes derived from it."""

    def __init__(self, root: Path) -> None:
        self.path = root / LOG_PATH
        self.root = root
        self.events: list[dict[str, Any]] = []
        if self.path.is_file():
            for number, raw in enumerate(self.path.read_text().splitlines(), start=1):
                if not raw.strip():
                    continue
                try:
                    self.events.append(json.loads(raw))
                except json.JSONDecodeError as exc:
                    raise FeedbackError(f"{LOG_PATH} line {number} is not JSON: {exc}") from exc

    def problems(self) -> list[str]:
        """Return every rule that the record breaks, as complete sentences."""
        found: list[str] = []
        seen: set[str] = set()
        for number, event in enumerate(self.events, start=1):
            where = f"{LOG_PATH} event {number}"
            if not isinstance(event, dict):
                found.append(f"{where} is not a JSON object.")
                continue
            kind = event.get("kind")
            if kind not in KINDS:
                found.append(f"{where} has the kind {kind!r}, not one of {', '.join(KINDS)}.")
                continue
            required = REQUIRED[kind]
            for key in required:
                value = event.get(key)
                if not isinstance(value, str) or not value.strip():
                    found.append(f"{where} ({kind}) needs a non-empty '{key}'.")
            for key in event:
                if key not in required and key not in OPTIONAL:
                    found.append(f"{where} has the unknown field '{key}'.")
            note_id = str(event.get("id", ""))
            if not ID_PATTERN.match(note_id):
                found.append(f"{where} has the id {note_id!r}, not of the form F1, F2.")
            elif kind == "note" and note_id in seen:
                found.append(f"{where} records the note {note_id} a second time.")
            elif kind != "note" and note_id not in seen:
                found.append(f"{where} refers to {note_id}, which no earlier note records.")
            seen.add(note_id)
        return found

    def notes(self) -> list[Note]:
        """Return the present state of every note, in the order they were recorded.

        Raises
        ------
        FeedbackError
            The record breaks a rule of ``problems``.
        """
        problems = self.problems()
        if problems:
            raise FeedbackError(" ".join(problems))
        state: dict[str, Note] = {}
        for event in self.events:
            if event["kind"] == "note":
                state[event["id"]] = Note(event["id"], event["topic"], event["statement"])
            elif event["kind"] == "confirm":
                state[event["id"]].count += 1
            else:
                state[event["id"]].statement = event["statement"]
                state[event["id"]].count = 1
        return list(state.values())

    def _append(self, event: dict[str, Any]) -> None:
        self.events.append(event)
        problems = self.problems()
        if problems:
            self.events.pop()
            raise FeedbackError(" ".join(problems))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as handle:
            handle.write(json.dumps(event, ensure_ascii=False) + "\n")

    def _event(self, note_id: str, kind: str, quote: str, context: str) -> dict[str, Any]:
        return {
            "id": note_id,
            "kind": kind,
            "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "author": self._author(),
            "quote": quote,
            "context": context,
        }

    def _author(self) -> str:
        try:
            done = subprocess.run(
                ["git", "config", "user.name"],
                cwd=self.root,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return "unknown"
        return done.stdout.strip() or "unknown"

    def find(self, note_id: str) -> Note:
        """Return the note *note_id*, or raise ``FeedbackError``."""
        for note in self.notes():
            if note.id == note_id:
                return note
        raise FeedbackError(f"{LOG_PATH} records no note {note_id}.")

    def add(self, statement: str, topic: str, quote: str, context: str) -> Note:
        """Record a new note with the next free id."""
        numbers = [int(m.group(1)) for n in self.notes() if (m := ID_PATTERN.match(n.id))]
        note_id = f"F{max(numbers, default=0) + 1}"
        event = self._event(note_id, "note", quote, context)
        event.update(topic=topic.strip(), statement=statement.strip())
        self._append(event)
        return self.find(note_id)

    def confirm(self, note_id: str, quote: str, context: str) -> Note:
        """Record that the user gave the same answer again."""
        self.find(note_id)
        self._append(self._event(note_id, "confirm", quote, context))
        return self.find(note_id)

    def revise(
        self, note_id: str, statement: str, quote: str, context: str, evidence: str = ""
    ) -> Note:
        """Record that the user gave a different answer; the count starts again at one."""
        self.find(note_id)
        event = self._event(note_id, "revise", quote, context)
        event["statement"] = statement.strip()
        if evidence.strip():
            event["evidence"] = evidence.strip()
        self._append(event)
        return self.find(note_id)

    def search(self, text: str) -> list[Note]:
        """Return the notes whose topic or statement shares a word with *text*."""
        wanted = words(text)
        return [n for n in self.notes() if wanted & words(f"{n.topic} {n.statement}")]

    def match(self, message: str) -> list[Note]:
        """Return up to ``MAX_MATCHES`` notes whose topic shares a word with *message*."""
        said = words(message)
        scored = [(len(said & words(n.topic)), n) for n in self.notes()]
        ranked = sorted((pair for pair in scored if pair[0]), key=lambda p: -p[0])
        return [note for _, note in ranked[:MAX_MATCHES]]

    def summary(self) -> str:
        """Return the permanent preferences in full and the short-term notes by topic."""
        notes = self.notes()
        permanent = [n for n in notes if n.permanent]
        short = [n for n in notes if not n.permanent]
        text = (
            f"{LOG_PATH}: {len(permanent)} permanent preferences of the user and "
            f"{len(short)} short-term notes."
        )
        if permanent:
            text += "\nPermanent preferences:" + "".join(f"\n- {n.line()}" for n in permanent)
        if short:
            listed = short[-MAX_SHORT_TERM_LISTED:]
            text += "\nShort-term notes, most recent last: " + "; ".join(
                f"{n.id} [{n.topic}] {n.count} of {PERMANENT_AT}" for n in listed
            )
        return text

    def changed_since(self, base: str) -> str | None:
        """Return a reason when a line present at *base* was changed or removed."""
        try:
            done = subprocess.run(
                ["git", "show", f"{base}:{LOG_PATH.as_posix()}"],
                cwd=self.root,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return f"git could not read {LOG_PATH} at {base}: {exc}"
        if done.returncode != 0:
            return None
        now = self.path.read_text() if self.path.is_file() else ""
        if not now.startswith(done.stdout):
            return f"A line of {LOG_PATH} that exists at {base} was changed or removed."
        return None


def main() -> int:
    """Run the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="record a new note")
    add.add_argument("statement")
    add.add_argument("--topic", required=True, help="a few words that a later message would use")
    for name, cmd in (
        ("confirm", "the same answer again"),
        ("revise", "a different answer"),
    ):
        p = sub.add_parser(name, help=f"the user gave {cmd}")
        p.add_argument("id")
        if name == "revise":
            p.add_argument("statement")
            p.add_argument("--evidence", default="", help="what the agent showed, if it disputed")
    for p in (add, sub.choices["confirm"], sub.choices["revise"]):
        p.add_argument("--quote", required=True, help="the user's own words")
        p.add_argument("--context", default="conversation", help="the session, step or file")
    sub.add_parser("search", help="notes that share a word with the terms").add_argument(
        "terms", nargs="+"
    )
    sub.add_parser("match", help="notes whose topic a message mentions").add_argument("message")
    sub.add_parser("summary", help="permanent preferences and short-term notes")
    sub.add_parser("check", help="check the format").add_argument("--base", default="")
    args = parser.parse_args()

    try:
        log = FeedbackLog(args.root)
        if args.command == "add":
            print(log.add(args.statement, args.topic, args.quote, args.context).line())
        elif args.command in ("confirm", "revise"):
            note = (
                log.confirm(args.id, args.quote, args.context)
                if args.command == "confirm"
                else log.revise(args.id, args.statement, args.quote, args.context, args.evidence)
            )
            print(note.line())
            if args.command == "confirm" and note.count == PERMANENT_AT:
                print(f"{note.id} is now a permanent preference. Tell the user in one line.")
        elif args.command in ("search", "match"):
            text = " ".join(args.terms) if args.command == "search" else args.message
            found = log.search(text) if args.command == "search" else log.match(text)
            for note in found:
                print(note.line())
        elif args.command == "summary":
            print(log.summary())
        else:
            problems = log.problems()
            if args.base:
                changed = log.changed_since(args.base)
                problems += [changed] if changed else []
            for problem in problems:
                print(problem, file=sys.stderr)
            if problems:
                return 1
            print(f"{LOG_PATH}: {len(log.events)} events, format correct.")
    except FeedbackError as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
