#!/usr/bin/env python3
"""Check the record of this machine's resources. Standard library only.

``.local/environment.json`` states which machine this copy of the repository is on, which
scheduler and which resources the user has allowed, and where data and run outputs live.
The file is untracked, because each value is specific to one machine and one account.
``/onboard`` writes it in a session with the user. Nothing in it is guessed.

Usage
-----
``python tools/environment.py template``
    Print the file with every value set to ``not-verified``.
``python tools/environment.py check``
    Fail when the file is absent, malformed, holds a blank value, or holds a credential.
``python tools/environment.py check --compute``
    Also fail when a value that a job submission needs is still ``not-verified``.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
FILE_REL = Path(".local") / "environment.json"
NOT_VERIFIED = "not-verified"
SCHEDULERS = ("slurm", "pbs", "sge", "lsf", "none")
CREDENTIAL_WORDS = ("token", "password", "passwd", "secret", "api_key", "apikey", "private_key")

TEMPLATE: dict[str, Any] = {
    "recorded_at": NOT_VERIFIED,
    "recorded_by": NOT_VERIFIED,
    "machine": NOT_VERIFIED,
    "scheduler": {
        "kind": NOT_VERIFIED,
        "submit_command": NOT_VERIFIED,
        "account": NOT_VERIFIED,
        "partitions_allowed": [NOT_VERIFIED],
        "gpu_types_allowed": [NOT_VERIFIED],
        "max_concurrent_jobs": NOT_VERIFIED,
        "max_walltime_hours": NOT_VERIFIED,
        "agent_may_submit": NOT_VERIFIED,
    },
    "submission_script": {
        "reference": NOT_VERIFIED,
        "environment_setup": NOT_VERIFIED,
    },
    "paths": {
        "data_root": NOT_VERIFIED,
        "runs_root": NOT_VERIFIED,
        "scratch": NOT_VERIFIED,
    },
    "network_from_compute_nodes": NOT_VERIFIED,
    "notes": NOT_VERIFIED,
}
COMPUTE_KEYS = (
    "scheduler.kind",
    "scheduler.submit_command",
    "scheduler.partitions_allowed",
    "scheduler.max_concurrent_jobs",
    "scheduler.max_walltime_hours",
    "scheduler.agent_may_submit",
    "submission_script.reference",
    "paths.runs_root",
)


def leaves(node: Any, where: str = "") -> list[tuple[str, Any]]:
    """Return ``(key path, value)`` for every value under *node*. A list is one value."""
    if isinstance(node, dict):
        return [
            leaf
            for key, value in node.items()
            for leaf in leaves(value, f"{where}.{key}" if where else str(key))
        ]
    return [(where, node)]


def is_unverified(value: Any) -> bool:
    return bool(value == NOT_VERIFIED or value == [NOT_VERIFIED])


def check(root: Path, compute: bool) -> tuple[list[str], list[str]]:
    """Return the failures and the notes for the environment file under *root*."""
    path = root / FILE_REL
    if not path.is_file():
        return [f"{FILE_REL} is absent. /onboard writes it in a session with the user."], []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [f"{FILE_REL} is not readable JSON: {exc}"], []
    if not isinstance(data, dict):
        return [f"{FILE_REL} must hold a JSON object"], []

    failures: list[str] = []
    notes: list[str] = []
    found = dict(leaves(data))
    for key, _ in leaves(TEMPLATE):
        if key not in found:
            failures.append(f"'{key}' is missing; write '{NOT_VERIFIED}' when it is unknown")
    for key, value in found.items():
        if any(word in key.lower() for word in CREDENTIAL_WORDS):
            failures.append(f"'{key}' looks like a credential; this file never holds one")
        if value is None or value == "" or value == []:
            failures.append(f"'{key}' is blank; write '{NOT_VERIFIED}' when it is unknown")
    if failures:
        return failures, notes

    kind = found["scheduler.kind"]
    if not is_unverified(kind) and kind not in SCHEDULERS:
        failures.append(f"'scheduler.kind' must be one of {', '.join(SCHEDULERS)}")
    may_submit = found["scheduler.agent_may_submit"]
    if not is_unverified(may_submit) and not isinstance(may_submit, bool):
        failures.append("'scheduler.agent_may_submit' must be true or false")
    for key in ("paths.data_root", "paths.runs_root", "paths.scratch"):
        value = found[key]
        if not is_unverified(value) and not Path(str(value)).expanduser().is_dir():
            failures.append(f"'{key}' is {value!r}, which is not a directory on this machine")
    command = found["scheduler.submit_command"]
    needs_command = kind not in ("none", NOT_VERIFIED) and not is_unverified(command)
    if needs_command and shutil.which(str(command).split()[0]) is None:
        notes.append(f"'{command}' is not on PATH here; submission is not-verified")
    reference = found["submission_script.reference"]
    if not is_unverified(reference) and not Path(str(reference)).expanduser().is_file():
        failures.append(f"'submission_script.reference' is {reference!r}, which is not a file")

    unverified = sorted(k for k, v in found.items() if is_unverified(v))
    notes.append(f"{len(unverified)} of {len(found)} values are {NOT_VERIFIED}")
    notes += [f"{NOT_VERIFIED}: {k}" for k in unverified]
    if compute and kind != "none":
        failures += [
            f"'{k}' is {NOT_VERIFIED}; a job submission needs it"
            for k in COMPUTE_KEYS
            if k in unverified
        ]
    return failures, notes


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="repository root")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("template", help="print the file with every value not-verified")
    chk = sub.add_parser("check", help="check the file")
    chk.add_argument("--compute", action="store_true", help="require the values a job needs")
    args = ap.parse_args()

    if args.command == "template":
        print(json.dumps(TEMPLATE, indent=2))
        return 0
    failures, notes = check(args.root.resolve(), args.compute)
    for note in notes:
        print(f"  note {note}")
    for failure in failures:
        print(f"  FAIL {failure}", file=sys.stderr)
    print(f"{FILE_REL}: {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
