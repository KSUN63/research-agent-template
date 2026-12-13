#!/usr/bin/env python3
"""The generality check of the template repository (root ``CLAUDE.md``).

A change to ``template/``, ``copier.yml`` or the root ``README.md`` reaches every project
that the template generates. Feedback often comes from one project, so before such a file is
written, the change is judged: does it hold for chemistry and drug-discovery research in
general, and for the other domains that the template ships? The judgement is recorded in
``diagnostics/generality/log.jsonl``, and this hook refuses a write that no open entry covers.

The hook also refuses text that holds a term of the local list
``.local/generality-denylist.txt`` (untracked, one term per line, because the terms
themselves are private) or an absolute home-folder path.

Usage::

    python3 .claude/hooks/generality.py add --source "..." --feedback "..." \\
        --test "..." --decision generalise --general-form "..." --files "template/x/*.md"
    python3 .claude/hooks/generality.py close <id> [--commit <sha>]
    python3 .claude/hooks/generality.py list
    python3 .claude/hooks/generality.py check [--all]
    python3 .claude/hooks/generality.py hook          # PreToolUse, event on stdin
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

LOG = Path("diagnostics") / "generality" / "log.jsonl"
DENYLIST = Path(".local") / "generality-denylist.txt"
GUARDED_FILES = ("copier.yml", "README.md")
GUARDED_PREFIX = "template/"
DECISIONS = ("include", "generalise", "exclude")
HOME_PATH = re.compile(r"(?:/Users|/home)/[A-Za-z0-9._-]+/")
WRITE_MARKERS = re.compile(
    r"(?<![0-9&])>(?!&)|\bsed\s+-i|\bperl\s+-[a-z]*i|\btee\b|\bcp\b|\bmv\b|\brm\b|"
    r"\bgit\s+(?:mv|rm|apply|restore|checkout)\b|\bpython3?\s+(?:-c|-\s|-$)|\btruncate\b|"
    r"\bpatch\b|\.write_text\(|\.write\(|\bmkdir\b|\btouch\b"
)
GUARDED_IN_COMMAND = re.compile(
    r"(?<![\w.-])template/(?:\{%[^%]*%\}|[^\s'\"`)])*|\bcopier\.yml\b|(?<![\w/.-])README\.md\b"
)


CD = re.compile(r"\bcd\s+(?:\"[^\"]*\"|'[^']*'|\S+)\s*(?:&&|;|\n)")
LEADING_CD = re.compile(r"^\s*cd\s+(\"[^\"]*\"|'[^']*'|\S+)\s*(?:&&|;|\n)")


class GeneralityError(Exception):
    """An entry or a command breaks the rules of the log."""


def guarded(rel: str) -> bool:
    """Return whether the repository-relative path *rel* reaches every generated project."""
    return rel.startswith(GUARDED_PREFIX) or rel in GUARDED_FILES


@dataclass
class Entry:
    """One recorded judgement of whether a change is general."""

    id: str
    date: str
    source: str
    feedback: str
    test: str
    decision: str
    general_form: str
    files: list[str]
    closed: bool = False

    def covers(self, rel: str) -> bool:
        """Return whether this open entry allows a write to *rel*."""
        if self.closed or self.decision == "exclude":
            return False
        return any(fnmatch.fnmatch(rel, pattern) or rel == pattern for pattern in self.files)


class Checkouts:
    """The checkouts of one repository: its main working tree and its linked worktrees.

    A session in a linked worktree edits that worktree, while ``CLAUDE_PROJECT_DIR`` names
    the main working tree. Each checkout keeps its own log and its own staged files, so a
    write is judged in the checkout that holds it.
    """

    def __init__(self, project: Path) -> None:
        self.project = project.resolve()
        self.common = self._common_dir(self.project)

    @staticmethod
    def _common_dir(folder: Path) -> Path | None:
        out = _try_git(folder, "rev-parse", "--git-common-dir")
        if out is None:
            return None
        return (folder / out.strip()).resolve()

    def of(self, path: Path) -> Path:
        """Return the checkout of this repository that holds *path*, else the project."""
        probe = path.resolve()
        while not probe.is_dir():
            if probe.parent == probe:
                return self.project
            probe = probe.parent
        top = _try_git(probe, "rev-parse", "--show-toplevel")
        if top is None or self.common is None or self._common_dir(probe) != self.common:
            return self.project
        return Path(top.strip()).resolve()

    def main(self) -> Path:
        """Return the main working tree, which holds the untracked list of private terms."""
        if self.common is not None and self.common.name == ".git":
            return self.common.parent
        return self.project


@dataclass
class Denylist:
    """The private terms and the path pattern that no guarded file may hold."""

    terms: list[str] = field(default_factory=list)

    @classmethod
    def load(cls, *roots: Path) -> Denylist:
        """Read the local list of each root; an absent list holds no terms."""
        terms: list[str] = []
        for root in dict.fromkeys(roots):
            path = root / DENYLIST
            if path.is_file():
                lines = path.read_text(encoding="utf-8").splitlines()
                terms += [t.strip() for t in lines if t.strip() and not t.startswith("#")]
        return cls(list(dict.fromkeys(terms)))

    def hits(self, text: str) -> list[str]:
        """Return each private term or home path that *text* holds."""
        lower = text.lower()
        found = [term for term in self.terms if term.lower() in lower]
        found += sorted(set(HOME_PATH.findall(text)))
        return found


class GeneralityLog:
    """The append-only log of judgements, ``diagnostics/generality/log.jsonl``."""

    def __init__(self, root: Path, main: Path | None = None) -> None:
        self.root = root
        self.path = root / LOG
        self.denylist = Denylist.load(root, main or root)

    def events(self) -> list[dict[str, Any]]:
        """Return the events of the log in order."""
        if not self.path.is_file():
            return []
        events = []
        for number, raw in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
            if not raw.strip():
                continue
            try:
                events.append(json.loads(raw))
            except json.JSONDecodeError as exc:
                raise GeneralityError(f"{LOG} line {number} is not JSON: {exc}") from exc
        return events

    def entries(self) -> list[Entry]:
        """Return every judgement, with ``closed`` set by the later close events."""
        entries: dict[str, Entry] = {}
        for event in self.events():
            kind = event.get("event")
            if kind == "open":
                fields = {k: event.get(k) for k in Entry.__dataclass_fields__ if k != "closed"}
                entries[str(event["id"])] = Entry(**fields)  # type: ignore[arg-type]
            elif kind == "close" and str(event.get("id")) in entries:
                entries[str(event["id"])].closed = True
            else:
                raise GeneralityError(f"{LOG}: unknown event {event!r}")
        return list(entries.values())

    def add(self, **values: Any) -> Entry:
        """Validate and append one judgement; return it."""
        decision = values["decision"]
        if decision not in DECISIONS:
            raise GeneralityError(f"decision must be one of {', '.join(DECISIONS)}")
        for name in ("source", "feedback", "test"):
            if not str(values[name]).strip():
                raise GeneralityError(f"--{name} is empty")
        files = list(values["files"] or [])
        if decision == "exclude" and files:
            raise GeneralityError("an excluded change writes no template file; give no --files")
        if decision != "exclude":
            if not files or not str(values["general_form"]).strip():
                raise GeneralityError(f"a decision of {decision} needs --general-form and --files")
            outside = [f for f in files if not guarded(f.split("*")[0] or GUARDED_PREFIX)]
            if outside:
                raise GeneralityError(f"not a guarded path: {', '.join(outside)}")
        text = " ".join(str(values[k]) for k in ("source", "feedback", "test", "general_form"))
        hits = self.denylist.hits(text)
        if hits:
            raise GeneralityError(f"the entry holds private text: {', '.join(hits)}")
        today = date.today().isoformat()
        digest = hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()[:6]
        entry = Entry(
            f"{today}-{digest}",
            today,
            values["source"],
            values["feedback"],
            values["test"],
            decision,
            values["general_form"] or "",
            files,
        )
        record = {"event": "open", **{k: v for k, v in entry.__dict__.items() if k != "closed"}}
        self._append(record)
        return entry

    def close(self, entry_id: str, commit: str | None) -> None:
        """Append a close event, so that the entry allows no further write."""
        if entry_id not in {e.id for e in self.entries() if not e.closed}:
            raise GeneralityError(f"no open entry {entry_id}")
        self._append(
            {
                "event": "close",
                "id": entry_id,
                "date": date.today().isoformat(),
                "commit": commit or "",
            }
        )

    def _append(self, record: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")


class Gate:
    """Decides a PreToolUse event: allow, or deny with the reason and the remedy."""

    REMEDY = (
        "Judge the change first (root CLAUDE.md, 'The generality test'): does it hold for "
        "chemistry and drug-discovery research in general, and for the other domains? Then "
        "record it: python3 .claude/hooks/generality.py add --source ... --feedback ... "
        "--test ... --decision include|generalise|exclude --general-form ... --files ..."
    )

    def __init__(self, project: Path) -> None:
        self.checkouts = Checkouts(project)
        self.root = self.checkouts.project
        self.log = GeneralityLog(self.root, self.checkouts.main())

    def _enter(self, checkout: Path) -> None:
        """Judge the event in *checkout*: its log, its staged files, its paths."""
        if checkout != self.root:
            self.root = checkout
            self.log = GeneralityLog(checkout, self.checkouts.main())

    def decide(self, event: dict[str, Any]) -> str | None:
        """Return the reason to deny *event*, or ``None`` to allow it."""
        tool = str(event.get("tool_name", ""))
        data = event.get("tool_input") or {}
        if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
            return self._file_write(data)
        if tool == "Bash":
            command = str(data.get("command", ""))
            self._enter(self.checkouts.of(self._folder(command, event.get("cwd"))))
            return self._command(command)
        return None

    def _folder(self, command: str, cwd: object) -> Path:
        """Return the folder that *command* runs in: its leading ``cd``, else the event's."""
        folder = Path(str(cwd)) if cwd else self.root
        moved = LEADING_CD.match(command)
        if moved:
            folder = folder / os.path.expanduser(moved.group(1).strip("'\""))
        return folder

    def _relative(self, path: str) -> str | None:
        try:
            return Path(path).resolve().relative_to(self.root.resolve()).as_posix()
        except ValueError:
            return None

    def _file_write(self, data: dict[str, Any]) -> str | None:
        target = str(data.get("file_path") or data.get("notebook_path") or "")
        if target:
            self._enter(self.checkouts.of(Path(target)))
        rel = self._relative(target)
        if rel is None or not guarded(rel):
            return None
        parts = [data.get("content"), data.get("new_string"), data.get("new_source")]
        parts += [e.get("new_string") for e in data.get("edits") or []]
        return self._private(" ".join(str(p) for p in parts if p)) or self._covered([rel])

    def _command(self, command: str) -> str | None:
        if re.search(r"\bgit\s+commit\b", command):
            return self._staged()
        targets = GUARDED_IN_COMMAND.findall(command)
        if not targets or not WRITE_MARKERS.search(command):
            return None
        written = CD.sub("", command)  # moving into a folder writes nothing
        return self._private(written) or self._covered([t.rstrip("/") for t in targets])

    def _private(self, text: str) -> str | None:
        hits = self.log.denylist.hits(text)
        if hits:
            return f"The text holds private or project-specific terms: {', '.join(hits)}."
        return None

    def _covered(self, paths: list[str]) -> str | None:
        entries = [e for e in self.log.entries() if not e.closed and e.decision != "exclude"]
        missing = [p for p in paths if not any(e.covers(p) or _within(p, e) for e in entries)]
        if missing:
            return f"No open generality entry covers {', '.join(missing)}. {self.REMEDY}"
        return None

    def _staged(self) -> str | None:
        names = _git(self.root, "diff", "--cached", "--name-only", "--diff-filter=ACMR")
        guarded_names = [n for n in names.splitlines() if guarded(n)]
        if not guarded_names:
            return None
        added = _git(self.root, "diff", "--cached", "-U0", "--", *guarded_names)
        text = "\n".join(line[1:] for line in added.splitlines() if line.startswith("+"))
        return self._private(text) or self._covered(guarded_names)


def _within(path: str, entry: Entry) -> bool:
    """Return whether a folder named in a command holds a file that *entry* covers."""
    return path.endswith("/") or any(f.startswith(path.rstrip("/") + "/") for f in entry.files)


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if result.returncode != 0:
        raise GeneralityError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def _try_git(folder: Path, *args: str) -> str | None:
    """Return the output of git in *folder*, or ``None`` where git cannot answer."""
    try:
        return _git(folder, *args)
    except (GeneralityError, OSError):
        return None


def run_hook(root: Path) -> int:
    """Read one PreToolUse event from stdin and print a deny decision when needed."""
    try:
        event = json.loads(sys.stdin.read() or "null")
        if not isinstance(event, dict):
            raise GeneralityError("the hook input is not a JSON object")
        reason = Gate(root).decide(event)
    except (GeneralityError, json.JSONDecodeError) as exc:
        reason = f"The generality check could not read its input or its log: {exc}"
    if reason:
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": reason,
                    }
                }
            )
        )
    return 0


def check(root: Path, main: Path, scan_all: bool) -> int:
    """Validate the log and scan the tracked files for private text; return the exit code."""
    log = GeneralityLog(root, main)
    log.entries()
    names = _git(root, "ls-files").splitlines()
    scope = names if scan_all else [n for n in names if guarded(n)]
    problems = []
    for name in scope:
        path = root / name
        if path.is_file() and name != str(DENYLIST):
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            hits = log.denylist.hits(text)
            if hits:
                problems.append(f"{name}: {', '.join(hits)}")
    for line in problems:
        print(line, file=sys.stderr)
    terms = len(log.denylist.terms)
    if not terms:
        print(
            f"warning: no private terms were loaded, because {DENYLIST} is absent here and in "
            "the main checkout; only home-folder paths were searched.",
            file=sys.stderr,
        )
    print(f"{len(scope)} file(s) scanned against {terms} private term(s); {len(problems)} hit(s).")
    return 1 if problems else 0


def main() -> int:
    """Run the command named on the command line."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="record a judgement before a template file is written")
    for name in ("source", "feedback", "test"):
        add.add_argument(f"--{name}", required=True)
    add.add_argument("--decision", required=True, choices=DECISIONS)
    add.add_argument("--general-form", default="")
    add.add_argument("--files", nargs="*", default=[])
    close = sub.add_parser("close", help="close an entry once its change is committed")
    close.add_argument("id")
    close.add_argument("--commit")
    sub.add_parser("list", help="list the open entries")
    scan = sub.add_parser("check", help="validate the log and scan guarded files")
    scan.add_argument("--all", action="store_true", help="scan every tracked file")
    sub.add_parser("hook", help="PreToolUse hook; the event is on stdin")
    args = parser.parse_args()
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
    if args.command == "hook":
        return run_hook(project)
    checkouts = Checkouts(project)
    root = checkouts.of(Path.cwd())  # a command run in a worktree records in that worktree
    try:
        log = GeneralityLog(root, checkouts.main())
        if args.command == "add":
            entry = log.add(
                source=args.source,
                feedback=args.feedback,
                test=args.test,
                decision=args.decision,
                general_form=args.general_form,
                files=args.files,
            )
            print(f"{entry.id} recorded: {entry.decision}")
        elif args.command == "close":
            log.close(args.id, args.commit)
            print(f"{args.id} closed")
        elif args.command == "list":
            for entry in log.entries():
                if not entry.closed and entry.decision != "exclude":
                    print(f"{entry.id}  {entry.decision}  {' '.join(entry.files)}")
        else:
            return check(root, checkouts.main(), args.all)
    except GeneralityError as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
