#!/usr/bin/env python3
"""Refuse a change to a frozen value that has no decision-log entry. Standard library only.

The Claude Code hook ``guard_frozen.py`` stops an agent's file tools. It does not see a
person's editor, another agent, or every shell command. This check reads the diff instead,
so it holds for every author.

Usage
-----
``python tools/check_frozen.py --staged``
    Check the staged changes. Used by pre-commit.
``python tools/check_frozen.py --worktree``
    Check the files on disk against the last commit. Used by ``tools/verify.py``.
``python tools/check_frozen.py --base origin/main``
    Check the changes between the merge base with ``origin/main`` and ``HEAD``. Used by CI.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
FROZEN = "docs/plan/frozen/"
DECISION_LOG = "docs/plan/README.md"


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--staged", action="store_true")
    mode.add_argument("--worktree", action="store_true")
    mode.add_argument("--base")
    args = ap.parse_args()

    command = (
        ["git", "diff", "--cached", "--name-only"]
        if args.staged
        else ["git", "diff", "--name-only", "HEAD"]
        if args.worktree
        else ["git", "diff", "--name-only", f"{args.base}...HEAD"]
    )
    done = subprocess.run(
        command, cwd=args.root.resolve(), capture_output=True, text=True, check=False
    )
    if done.returncode != 0:
        print(f"FAIL git could not produce the diff: {done.stderr.strip()}", file=sys.stderr)
        return 2
    names = [n for n in done.stdout.splitlines() if n]
    frozen = [n for n in names if n.startswith(FROZEN)]
    logged = DECISION_LOG in names
    print(
        f"{len(names)} changed files; frozen files changed: {len(frozen)}; "
        f"decision log changed: {'yes' if logged else 'no'}"
    )
    if frozen and not logged:
        print(
            f"  FAIL {', '.join(frozen)} changed and {DECISION_LOG} did not. Record the "
            "decision, its reason and its date in the decision log in the same commit.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
