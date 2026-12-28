#!/usr/bin/env python3
"""Record and query past attempts. Standard library only.

``memory/attempts.jsonl`` is the record: one JSON object per line, append-only, tracked in
git. ``.memory/index.db`` is an untracked SQLite index that is rebuilt from the record
whenever the record changes. The index is never authoritative.

Usage
-----
``python tools/memory.py record --goal ... --outcome failed ...``
    Append one entry. Refuses an entry that breaks a rule in ``check_entry``.
``python tools/memory.py search sampler timeout --outcome failed``
    List prior attempts that match the terms, most relevant first.
``python tools/memory.py validate --base origin/main``
    Check every entry, and check that no line present at the base was changed or removed.
``python tools/memory.py stats``
    Count entries by outcome.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
LOG_REL = Path("memory") / "attempts.jsonl"
INDEX_REL = Path(".memory") / "index.db"

OUTCOMES = ("worked", "failed", "partial", "inconclusive", "abandoned")
NOT_VERIFIED = "not-verified"
MAX_BYTES = 4096
IDENTITY = ("id", "recorded_at", "author", "step", "commit")
TEXT = ("goal", "approach", "observed", "interpretation", "lesson")
FIELDS = (*IDENTITY, *TEXT, "outcome", "evidence", "retry_if", "tags", "supersedes")


def check_entry(entry: Any, earlier_ids: set[str]) -> list[str]:
    """Return every rule that *entry* breaks. An empty list means the entry is accepted."""
    if not isinstance(entry, dict):
        return ["entry is not a JSON object"]
    problems = [f"missing field '{k}'" for k in FIELDS if k not in entry]
    problems += [f"unknown field '{k}'" for k in entry if k not in FIELDS]
    if problems:
        return problems

    for key in (*IDENTITY, *TEXT):
        if not isinstance(entry[key], str) or not entry[key].strip():
            problems.append(f"'{key}' must be a non-empty string")
    if entry["outcome"] not in OUTCOMES:
        problems.append(f"'outcome' must be one of {', '.join(OUTCOMES)}")

    evidence = entry["evidence"]
    if (
        not isinstance(evidence, list)
        or not evidence
        or not all(isinstance(e, str) and e.strip() for e in evidence)
    ):
        problems.append(f"'evidence' must be a non-empty list of strings, or ['{NOT_VERIFIED}']")
    elif NOT_VERIFIED in evidence and len(evidence) > 1:
        problems.append(f"'{NOT_VERIFIED}' cannot be combined with other evidence")
    elif NOT_VERIFIED in evidence and entry["outcome"] == "worked":
        problems.append(
            "outcome 'worked' requires evidence that a reader can open; "
            f"with '{NOT_VERIFIED}' evidence the outcome is 'inconclusive'"
        )

    retry_if = entry["retry_if"]
    if not isinstance(retry_if, str):
        problems.append("'retry_if' must be a string")
    elif entry["outcome"] != "worked" and not retry_if.strip():
        problems.append("'retry_if' is required unless the outcome is 'worked'")

    if (
        isinstance(entry["observed"], str)
        and isinstance(entry["interpretation"], str)
        and entry["observed"].strip() == entry["interpretation"].strip()
    ):
        problems.append(
            "'interpretation' repeats 'observed'; keep what was seen and what is inferred apart"
        )

    tags = entry["tags"]
    if not isinstance(tags, list) or not all(isinstance(t, str) and t.strip() for t in tags):
        problems.append("'tags' must be a list of non-empty strings")

    supersedes = entry["supersedes"]
    if supersedes is not None and supersedes not in earlier_ids:
        problems.append(f"'supersedes' refers to '{supersedes}', which is not an earlier entry")
    if isinstance(entry["id"], str) and entry["id"] in earlier_ids:
        problems.append(f"duplicate id '{entry['id']}'")
    return problems


def read_log(log: Path) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """Return the accepted entries, the raw lines, and the problems found in *log*."""
    entries: list[dict[str, Any]] = []
    problems: list[str] = []
    if not log.exists():
        return entries, [], [f"{log} does not exist"]
    raw = log.read_bytes()
    if raw and not raw.endswith(b"\n"):
        problems.append("the last line has no newline; a writer stopped during an append")
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeDecodeError as exc:
        return entries, [], [f"not valid UTF-8: {exc}"]
    ids: set[str] = set()
    for number, line in enumerate(lines, 1):
        if not line.strip():
            problems.append(f"line {number}: blank line")
            continue
        if len(line.encode("utf-8")) > MAX_BYTES:
            problems.append(
                f"line {number}: longer than {MAX_BYTES} bytes; link to the detail instead"
            )
        try:
            entry = json.loads(line)
        except json.JSONDecodeError as exc:
            problems.append(f"line {number}: not JSON: {exc}")
            continue
        found = check_entry(entry, ids)
        problems += [f"line {number}: {p}" for p in found]
        if not found:
            ids.add(entry["id"])
            entries.append(entry)
    return entries, lines, problems


def git(root: Path, *args: str) -> str | None:
    """Return the output of a git command, or ``None`` when git cannot answer."""
    try:
        done = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, timeout=20, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def cmd_validate(root: Path, base: str, require_base: bool) -> int:
    entries, lines, problems = read_log(root / LOG_REL)
    before = git(root, "show", f"{base}:{LOG_REL.as_posix()}")
    base_exists = git(root, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}") is not None
    if before is None and base_exists:
        # The base is readable and has no record yet, as on the push that adds it.
        append_only = f"nothing to compare: '{base}' has no {LOG_REL.as_posix()}"
    elif before is None:
        append_only = f"{NOT_VERIFIED} (no readable copy at '{base}')"
        if require_base:
            problems.append(f"append-only check could not run against '{base}'")
    else:
        current = set(lines)
        base_lines = [ln for ln in before.splitlines() if ln.strip()]
        lost = [ln for ln in base_lines if ln not in current]
        problems += [
            f"an entry present at '{base}' was changed or removed: {ln[:80]}" for ln in lost
        ]
        append_only = f"{len(base_lines)} earlier lines checked against '{base}'"
    print(f"{len(entries)} entries accepted, {len(problems)} problems; append-only: {append_only}")
    for problem in problems:
        print(f"  FAIL {problem}", file=sys.stderr)
    return 1 if problems else 0


def cmd_record(root: Path, args: argparse.Namespace) -> int:
    log = root / LOG_REL
    entries, _, problems = read_log(log)
    if problems:
        print("the record has problems; fix them before appending:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        return 2
    author = args.author or os.environ.get("ATTEMPT_AUTHOR", "")
    head = git(root, "rev-parse", "--short", "HEAD")
    dirty = git(root, "status", "--porcelain")
    commit = "no-commit" if head is None else head.strip() + ("-dirty" if dirty else "")
    now = datetime.now(timezone.utc).replace(microsecond=0)
    entry: dict[str, Any] = {
        "recorded_at": now.isoformat(),
        "author": author,
        "step": args.step,
        "commit": commit,
        "goal": args.goal,
        "approach": args.approach,
        "observed": args.observed,
        "interpretation": args.interpretation,
        "lesson": args.lesson,
        "outcome": args.outcome,
        "evidence": args.evidence or [],
        "retry_if": args.retry_if,
        "tags": args.tag or [],
        "supersedes": args.supersedes,
    }
    digest = hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()[:6]
    entry["id"] = f"{now:%Y-%m-%d}-{digest}"
    found = check_entry(entry, {e["id"] for e in entries})
    line = json.dumps({k: entry[k] for k in FIELDS}, ensure_ascii=False)
    if len(line.encode("utf-8")) > MAX_BYTES:
        found.append(f"entry is longer than {MAX_BYTES} bytes; link to the detail instead")
    if found:
        print("entry refused:", file=sys.stderr)
        for problem in found:
            print(f"  {problem}", file=sys.stderr)
        return 2
    with log.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")
    print(f"recorded {entry['id']} ({entry['outcome']})")
    return 0


def build_index(root: Path) -> sqlite3.Connection:
    """Open the index, and rebuild it when the record has changed since it was built."""
    log = root / LOG_REL
    entries, _, _ = read_log(log)
    signature = hashlib.sha256(log.read_bytes() if log.exists() else b"").hexdigest()
    index = root / INDEX_REL
    index.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(index)
    db.execute("create table if not exists meta (key text primary key, value text)")
    row = db.execute("select value from meta where key = 'signature'").fetchone()
    if row is not None and row[0] == signature:
        return db
    superseded = {e["supersedes"]: e["id"] for e in entries if e["supersedes"]}
    db.execute("drop table if exists attempts")
    db.execute("drop table if exists attempts_fts")
    db.execute(
        "create table attempts (id text primary key, recorded_at text, author text, step text,"
        " commit_id text, outcome text, goal text, approach text, observed text,"
        " interpretation text, lesson text, retry_if text, evidence text, tags text,"
        " supersedes text, superseded_by text)"
    )
    for e in entries:
        db.execute(
            "insert into attempts values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                e["id"],
                e["recorded_at"],
                e["author"],
                e["step"],
                e["commit"],
                e["outcome"],
                e["goal"],
                e["approach"],
                e["observed"],
                e["interpretation"],
                e["lesson"],
                e["retry_if"],
                "\n".join(e["evidence"]),
                " ".join(e["tags"]),
                e["supersedes"],
                superseded.get(e["id"]),
            ),
        )
    try:
        db.execute(
            "create virtual table attempts_fts using fts5"
            "(id unindexed, goal, approach, observed, interpretation, lesson, tags, step)"
        )
        db.execute(
            "insert into attempts_fts select id, goal, approach, observed, interpretation,"
            " lesson, tags, step from attempts"
        )
    except sqlite3.OperationalError:
        pass  # declared fallback: this SQLite has no FTS5; cmd_search then matches with LIKE
    db.execute("insert or replace into meta values ('signature', ?)", (signature,))
    db.commit()
    return db


def cmd_search(root: Path, args: argparse.Namespace) -> int:
    db = build_index(root)
    total = db.execute("select count(*) from attempts").fetchone()[0]
    has_fts = db.execute("select 1 from sqlite_master where name = 'attempts_fts'").fetchone()
    terms = [t for t in args.terms if t.strip()]
    if terms and has_fts:
        query = " OR ".join('"' + t.replace('"', "") + '"' for t in terms)
        ids = [
            r[0]
            for r in db.execute(
                "select id from attempts_fts where attempts_fts match ? order by rank", (query,)
            )
        ]
    elif terms:
        columns = "goal || ' ' || approach || ' ' || observed || ' ' || lesson || ' ' || tags"
        where = " or ".join(f"({columns}) like ?" for _ in terms)
        ids = [
            r[0]
            for r in db.execute(
                f"select id from attempts where {where} order by recorded_at desc",
                [f"%{t}%" for t in terms],
            )
        ]
    else:
        ids = [r[0] for r in db.execute("select id from attempts order by recorded_at desc")]

    hits = []
    for attempt_id in ids:
        row = db.execute(
            "select id, recorded_at, outcome, step, goal, observed, lesson, retry_if, evidence,"
            " tags, superseded_by from attempts where id = ?",
            (attempt_id,),
        ).fetchone()
        if args.outcome and row[2] != args.outcome:
            continue
        if args.tag and args.tag not in row[9].split():
            continue
        hits.append(row)
    shown = hits[: args.limit]

    if args.json:
        keys = (
            "id",
            "recorded_at",
            "outcome",
            "step",
            "goal",
            "observed",
            "lesson",
            "retry_if",
            "evidence",
            "tags",
            "superseded_by",
        )
        print(json.dumps([dict(zip(keys, h, strict=True)) for h in shown], indent=2))
        return 0
    print(f"{len(hits)} of {total} recorded attempts match; showing {len(shown)}.")
    for h in shown:
        note = f"  [superseded by {h[10]}]" if h[10] else ""
        print(f"\n{h[0]}  {h[2]}  step={h[3]}{note}")
        print(f"  goal:     {h[4]}")
        print(f"  observed: {h[5]}")
        print(f"  lesson:   {h[6]}")
        if h[7]:
            print(f"  retry if: {h[7]}")
        print(f"  evidence: {h[8].replace(chr(10), '; ')}")
    return 0


def cmd_stats(root: Path) -> int:
    entries, _, problems = read_log(root / LOG_REL)
    print(f"{len(entries)} entries accepted, {len(problems)} problems")
    for outcome in OUTCOMES:
        print(f"  {outcome:<13}{sum(1 for e in entries if e['outcome'] == outcome)}")
    unverified = sum(1 for e in entries if e["evidence"] == [NOT_VERIFIED])
    print(f"  with '{NOT_VERIFIED}' evidence: {unverified} of {len(entries)}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="repository root")
    sub = ap.add_subparsers(dest="command", required=True)

    rec = sub.add_parser("record", help="append one entry")
    rec.add_argument("--goal", required=True, help="what the attempt was meant to achieve")
    rec.add_argument("--approach", required=True, help="what was done")
    rec.add_argument("--outcome", required=True, choices=OUTCOMES)
    rec.add_argument("--observed", required=True, help="what was seen; facts only")
    rec.add_argument(
        "--evidence", action="append", help=f"command, path, row id, URL; or '{NOT_VERIFIED}'"
    )
    rec.add_argument("--interpretation", required=True, help="what the author infers; may be wrong")
    rec.add_argument("--lesson", required=True, help="what to do differently next time")
    rec.add_argument(
        "--retry-if", default="", help="the condition under which a retry is reasonable"
    )
    rec.add_argument("--step", required=True, help="plan row or branch")
    rec.add_argument("--tag", action="append")
    rec.add_argument("--supersedes", default=None, help="id of the entry that this one corrects")
    rec.add_argument(
        "--author", default=None, help="'human:<who>' or 'agent:<model>'; or ATTEMPT_AUTHOR"
    )

    find = sub.add_parser("search", help="list prior attempts")
    find.add_argument("terms", nargs="*")
    find.add_argument("--outcome", choices=OUTCOMES)
    find.add_argument("--tag")
    find.add_argument("--limit", type=int, default=10)
    find.add_argument("--json", action="store_true")

    val = sub.add_parser("validate", help="check the record")
    val.add_argument(
        "--base", default="HEAD", help="git ref the append-only check compares against"
    )
    val.add_argument("--require-base", action="store_true", help="fail when the base is unreadable")

    sub.add_parser("stats", help="count entries by outcome")

    args = ap.parse_args()
    root = args.root.resolve()
    if args.command == "record":
        return cmd_record(root, args)
    if args.command == "search":
        return cmd_search(root, args)
    if args.command == "validate":
        return cmd_validate(root, args.base, args.require_base)
    return cmd_stats(root)


if __name__ == "__main__":
    raise SystemExit(main())
