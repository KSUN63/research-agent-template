#!/usr/bin/env python3
"""Refuse large files and data files in git. Standard library only.

``.gitignore`` keeps data out when ``git add`` is used normally. This check covers the two
cases that ``.gitignore`` does not: ``git add -f``, and a large file outside the data
folders.

Usage
-----
``python tools/check_large_files.py --staged``
    Check the files staged for the next commit. Used by pre-commit.
``python tools/check_large_files.py --all``
    Check every tracked file. Used by CI.

A file listed by a pattern in ``.largefiles-allow`` is exempt from the size limit. Each
pattern there carries a comment on its own line that states why the file belongs in git,
and a pattern without one fails the check. A folder that adopts the template lists each
large file that it keeps by its exact path.
"""

from __future__ import annotations

import argparse
import fnmatch
import subprocess
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIRS = ("data/", "tests/data_local/")
TRACKED_IN_DATA = {
    "data/README.md",
    "data/manifest.jsonl",
    "tests/data_local/README.md",
    "tests/data_local/.gitkeep",
}


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--staged", action="store_true")
    mode.add_argument("--all", action="store_true")
    ap.add_argument("--max-kb", type=int, default=1024)
    args = ap.parse_args()
    root = args.root.resolve()

    command = (
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"]
        if args.staged
        else ["git", "ls-files", "-z"]
    )
    done = subprocess.run(command, cwd=root, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        print(f"FAIL git could not list files: {done.stderr.strip()}", file=sys.stderr)
        return 2
    names = [n for n in done.stdout.split("\0") if n]
    if args.all and not names:
        print("FAIL git lists no tracked files, so this check examined nothing", file=sys.stderr)
        return 2

    allow_file = root / ".largefiles-allow"
    allowed: list[str] = []
    failures: list[str] = []
    lines = allow_file.read_text(encoding="utf-8").splitlines() if allow_file.exists() else []
    for number, line in enumerate(lines, 1):
        pattern, _, reason = (part.strip() for part in line.partition("#"))
        if pattern and not reason:
            failures.append(f".largefiles-allow line {number}: {pattern} states no reason")
        elif pattern:
            allowed.append(pattern)

    for name in names:
        if name.startswith(DATA_DIRS) and name not in TRACKED_IN_DATA:
            failures.append(
                f"{name}: data files stay untracked; list the file in data/manifest.jsonl"
            )
            continue
        path = root / name
        if not path.is_file():
            continue
        kb = path.stat().st_size / 1024
        if kb > args.max_kb and not any(fnmatch.fnmatch(name, pattern) for pattern in allowed):
            failures.append(f"{name}: {kb:.0f} kB exceeds the {args.max_kb} kB limit")

    print(f"checked {len(names)} files, {len(failures)} refused")
    for failure in failures:
        print(f"  FAIL {failure}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
