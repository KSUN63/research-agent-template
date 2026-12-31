#!/usr/bin/env python3
"""Refuse a change to a frozen value that the user did not agree to. Standard library only.

The Claude Code hook ``guard_frozen.py`` stops an agent's file tools. It does not see a
person's editor, another agent, or every shell command. This check reads the diff instead,
so it holds for every author.

Two things are needed for a change of a committed frozen file. The decision log in
``docs/plan/README.md`` records the decision in the same change, for the reader. And
``docs/plan/task-log.jsonl`` holds the change with its reason, written by ``python3
tools/tasks.py note <path> --reason "<why>"``. Inside a task that the user approved and that
names the file among its frozen files, that entry is enough, and the acceptance of the task
shows it to the user. For any other frozen file, and without such a task, the entry is a
request, and the change counts once the user has allowed it (``tools/approve.py``). A row
of the decision log allows nothing by itself, because every author can write one. A frozen
file that is new needs the decision log alone.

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
import tasks

GUARDED = '`python3 tools/tasks.py note <path> --reason "<why>"`'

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
    allowed = tasks.allowed_since(root, since, within) if held_before else set()
    unsigned = [name for name in held_before if not approvals.excepted(name, allowed)]
    print(
        f"{len(names)} changed files; frozen files changed: {len(frozen)}; "
        f"decision log changed: {'yes' if logged else 'no'}; "
        f"without a recorded reason that counts: {len(unsigned)}"
    )
    if frozen and not logged:
        print(
            f"  FAIL {', '.join(frozen)} changed and {DECISION_LOG} did not. Record the "
            "decision, its reason and its date in the decision log in the same commit.",
            file=sys.stderr,
        )
    if unsigned:
        print(
            f"  FAIL {', '.join(unsigned)} changed, and nothing allows it. Record the change as "
            f"the file now reads with {GUARDED}, and commit "
            f"{approvals.LOG} with it. Inside a task that the user approved and that names "
            "the file among its frozen files, that entry is enough. For any other frozen file "
            "the user allows the change first: `python3 tools/approve.py` lists it. A row of "
            "the decision log allows nothing, because every author can write one. Otherwise "
            "restore the file.",
            file=sys.stderr,
        )
    return 1 if (frozen and not logged) or unsigned else 0


if __name__ == "__main__":
    raise SystemExit(main())
