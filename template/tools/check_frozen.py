#!/usr/bin/env python3
"""Refuse a change to a frozen value that the user did not agree to. Standard library only.

The Claude Code hook ``guard_frozen.py`` stops an agent's file tools. It does not see a
person's editor, another agent, or every shell command. This check reads the diff instead,
so it holds for every author.

Two things are needed for a change of a committed frozen file. The decision log in
``docs/plan/README.md`` records the decision in the same change, for the reader. The user
signs an exception that names the file or its folder (``python3 tools/approve.py exception
<path> --reason "<why>"``), because every author can write a row of the decision log and
only the user can sign. A frozen file that is new needs the decision log alone.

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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import approvals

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

    root = args.root.resolve()
    ends = ["--cached"] if args.staged else ["HEAD"] if args.worktree else [f"{args.base}...HEAD"]
    command = ["git", "diff", "--name-status", "--no-renames", *ends]
    done = subprocess.run(command, cwd=root, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        print(f"FAIL git could not produce the diff: {done.stderr.strip()}", file=sys.stderr)
        return 2
    changes = [line.split("\t", 1) for line in done.stdout.splitlines() if "\t" in line]
    names = [name for _, name in changes]
    frozen = [name for _, name in changes if name.startswith(FROZEN)]
    held_before = [name for status, name in changes if name in frozen and status != "A"]
    logged = DECISION_LOG in names
    since = "HEAD"
    if args.base:
        shared = subprocess.run(
            ["git", "merge-base", args.base, "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        since = shared.stdout.strip() or args.base
    within = "" if args.staged else None if args.worktree else "HEAD"
    allowed = approvals.exceptions_since(root, since, within) if held_before else set()
    unsigned = [name for name in held_before if not approvals.excepted(name, allowed)]
    print(
        f"{len(names)} changed files; frozen files changed: {len(frozen)}; "
        f"decision log changed: {'yes' if logged else 'no'}; "
        f"without a signed exception: {len(unsigned)}"
    )
    if frozen and not logged:
        print(
            f"  FAIL {', '.join(frozen)} changed and {DECISION_LOG} did not. Record the "
            "decision, its reason and its date in the decision log in the same commit.",
            file=sys.stderr,
        )
    if unsigned:
        print(
            f"  FAIL {', '.join(unsigned)} changed, and {approvals.FILE} holds no new exception "
            "that the user signed for it. A row of the decision log does not allow the change, "
            "because every author can write one. The user runs `python3 tools/approve.py "
            'exception <path> --reason "<why>"`. Otherwise restore the file.',
            file=sys.stderr,
        )
    return 1 if (frozen and not logged) or unsigned else 0


if __name__ == "__main__":
    raise SystemExit(main())
