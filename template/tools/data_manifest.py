#!/usr/bin/env python3
"""Keep a tracked manifest of the untracked data files. Standard library only.

``data/`` and ``tests/data_local/`` are ignored by git. ``data/manifest.jsonl`` is tracked
and holds, for each file, its path, size, SHA-256 and source. A result can then state which
bytes it was computed from although the bytes are not in the repository.

Usage
-----
``python tools/data_manifest.py add data/raw/x.csv --source "<repository or URL>, 2026-11-28"``
    Add or update one entry.
``python tools/data_manifest.py verify``
    Compare every listed file with the disk, and report files that the manifest omits.
``python tools/data_manifest.py verify --allow-missing``
    The same, where absent files are reported and tolerated. For CI, which holds no data.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_REL = Path("data") / "manifest.jsonl"
DATA_DIRS = ("data", "tests/data_local")
NOT_DATA = {"data/README.md", "data/manifest.jsonl", "tests/data_local/README.md"}
FIELDS = ("path", "bytes", "sha256", "source", "added", "note")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_manifest(manifest: Path) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Return the entries by path, and the problems found in the manifest itself."""
    entries: dict[str, dict[str, Any]] = {}
    problems: list[str] = []
    if not manifest.exists():
        return entries, [f"{manifest} does not exist"]
    for number, line in enumerate(manifest.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError as exc:
            problems.append(f"line {number}: not JSON: {exc}")
            continue
        if not isinstance(entry, dict) or sorted(entry) != sorted(FIELDS):
            problems.append(f"line {number}: fields must be exactly {', '.join(FIELDS)}")
            continue
        if not str(entry["source"]).strip():
            problems.append(f"line {number}: 'source' is empty; state where the file came from")
        if not any(entry["path"].startswith(d + "/") for d in DATA_DIRS):
            problems.append(f"line {number}: path is outside {' and '.join(DATA_DIRS)}")
        if entry["path"] in entries:
            problems.append(f"line {number}: duplicate path {entry['path']}")
        entries[entry["path"]] = entry
    return entries, problems


def files_on_disk(root: Path) -> set[str]:
    found: set[str] = set()
    for data_dir in DATA_DIRS:
        for folder, _, names in os.walk(root / data_dir, followlinks=True):
            for name in names:
                rel = (Path(folder) / name).relative_to(root).as_posix()
                if rel not in NOT_DATA and name != ".gitkeep":
                    found.add(rel)
    return found


def cmd_add(root: Path, args: argparse.Namespace) -> int:
    manifest = root / MANIFEST_REL
    entries, problems = read_manifest(manifest)
    if problems:
        print("\n".join(f"FAIL {p}" for p in problems), file=sys.stderr)
        return 2
    target = (Path.cwd() / args.path).resolve()
    try:
        rel = target.relative_to(root).as_posix()
    except ValueError:
        print(f"FAIL {args.path} is outside the repository", file=sys.stderr)
        return 2
    if not target.is_file():
        print(f"FAIL {rel} is not a file", file=sys.stderr)
        return 2
    if not any(rel.startswith(d + "/") for d in DATA_DIRS) or rel in NOT_DATA:
        print(f"FAIL {rel} is outside {' and '.join(DATA_DIRS)}", file=sys.stderr)
        return 2
    if not args.source.strip():
        print("FAIL --source is empty; state where the file came from", file=sys.stderr)
        return 2
    entries[rel] = {
        "path": rel,
        "bytes": target.stat().st_size,
        "sha256": sha256(target),
        "source": args.source,
        "added": f"{datetime.now(timezone.utc):%Y-%m-%d}",
        "note": args.note,
    }
    body = "".join(json.dumps(entries[k], ensure_ascii=False) + "\n" for k in sorted(entries))
    manifest.write_text(body, encoding="utf-8")
    print(f"listed {rel} ({entries[rel]['bytes']} bytes)")
    return 0


def cmd_verify(root: Path, allow_missing: bool) -> int:
    entries, problems = read_manifest(root / MANIFEST_REL)
    absent: list[str] = []
    changed: list[str] = []
    matching = 0
    for rel, entry in sorted(entries.items()):
        path = root / rel
        if not path.is_file():
            absent.append(rel)
        elif path.stat().st_size != entry["bytes"] or sha256(path) != entry["sha256"]:
            changed.append(rel)
        else:
            matching += 1
    unlisted = sorted(files_on_disk(root) - set(entries))
    print(
        f"{len(entries)} listed: {matching} present and matching, {len(absent)} absent, "
        f"{len(changed)} changed; {len(unlisted)} on disk and not listed"
    )
    for rel in changed:
        print(f"  FAIL changed since it was listed: {rel}", file=sys.stderr)
    for rel in unlisted:
        print(f"  FAIL on disk and not listed: {rel}", file=sys.stderr)
    for rel in absent:
        print(f"  {'note' if allow_missing else 'FAIL'} absent: {rel}", file=sys.stderr)
    for problem in problems:
        print(f"  FAIL {problem}", file=sys.stderr)
    failed = bool(problems or changed or unlisted or (absent and not allow_missing))
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="repository root")
    sub = ap.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="add or update one entry")
    add.add_argument("path")
    add.add_argument("--source", required=True, help="where the file came from, and when")
    add.add_argument("--note", default="")
    ver = sub.add_parser("verify", help="compare the manifest with the disk")
    ver.add_argument("--allow-missing", action="store_true")
    args = ap.parse_args()
    root = args.root.resolve()
    if args.command == "add":
        return cmd_add(root, args)
    return cmd_verify(root, args.allow_missing)


if __name__ == "__main__":
    raise SystemExit(main())
