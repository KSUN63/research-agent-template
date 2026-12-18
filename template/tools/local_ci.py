#!/usr/bin/env python3
"""Run the steps of the CI workflow on this machine. Standard library only.

A project without a remote has no CI service, but step 1 of its plan still has to show that
the checks fail on a broken commit (``sequencing.md`` 5.2). This tool reads the steps from
``.github/workflows/ci.yml``, so the two cannot differ, and runs them in order in a temporary
clone of the last commit. A change that is not committed is therefore not part of the check,
as it would not be on a CI service.

Usage
-----
``python3 tools/local_ci.py``
    Run every step that CI runs on a push, and stop at the first that fails. The exit code is
    1 when a step failed, and 2 when the workflow or the repository cannot be read.
``python3 tools/local_ci.py --list``
    Print the steps that would run and those that would not, and run nothing.

It does not run the steps that only a pull request has, or the actions that set up the CI
machine. A pass holds for this machine and its operating system.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import textwrap
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = Path(".github") / "workflows" / "ci.yml"
KEY = re.compile(r"^(\s*)(- )?([\w-]+):(?:\s+(.*))?$")
PULL_REQUEST_ONLY = "github.event_name == 'pull_request'"
NOT_PULL_REQUEST = "github.event_name != 'pull_request'"
# Settings that change how a step runs and that this tool does not apply.
UNSUPPORTED = ("env", "defaults", "working-directory", "shell", "continue-on-error", "strategy")


class WorkflowError(Exception):
    """The workflow holds something that this tool cannot run as CI would."""


@dataclass
class Step:
    """One step of the workflow, with the keys that decide whether and how it runs."""

    line: int
    keys: dict[str, str] = field(default_factory=dict)

    @property
    def name(self) -> str:
        """Return the name of the step, or what it runs when it has no name."""
        return self.keys.get("name") or self.keys.get("uses") or self.keys.get("run", "")

    def reason_not_run(self) -> str:
        """Return why the step does not run here, or an empty string when it does."""
        if "run" not in self.keys:
            return "it sets up the CI machine"
        condition = self.keys.get("if", "")
        if condition == PULL_REQUEST_ONLY:
            return "only a pull request has it"
        if condition not in ("", NOT_PULL_REQUEST):
            raise WorkflowError(f"line {self.line}: the condition '{condition}' is not known")
        if "${{" in self.keys["run"]:
            raise WorkflowError(f"line {self.line}: the command needs a value that only CI has")
        return ""


class Workflow:
    """The steps of a workflow file, in order."""

    def __init__(self, path: Path) -> None:
        try:
            self.lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            raise WorkflowError(f"it cannot be read: {exc}") from exc
        self.steps = self._read()
        if all([step.reason_not_run() for step in self.steps]):  # reads every condition first
            raise WorkflowError("it holds no step to run")

    def _read(self) -> list[Step]:
        steps: list[Step] = []
        list_indent = -1  # the column of the "- " that starts a step, or -1 outside `steps:`
        expect_list = False
        number = 0
        while number < len(self.lines):
            line = self.lines[number]
            number += 1
            found = KEY.match(line)
            if found is None or line.lstrip().startswith("#"):
                continue
            indent, dash, key, value = len(found[1]), found[2], found[3], (found[4] or "").strip()
            if expect_list and dash:
                list_indent, expect_list = indent, False
            if indent < list_indent or (indent == list_indent and not dash):
                list_indent = -1
            in_step = list_indent >= 0 and indent + (2 if dash else 0) == list_indent + 2
            if (in_step or list_indent < 0) and key in UNSUPPORTED:
                raise WorkflowError(f"line {number}: '{key}' is not applied by this tool")
            if key == "steps" and list_indent < 0:
                expect_list = True
            elif in_step:
                if dash:
                    steps.append(Step(number))
                if value in ("|", "|-", "|+"):
                    value, number = self._block(number, list_indent + 2)
                elif value.startswith(">"):
                    raise WorkflowError(f"line {number}: a folded command is not read")
                steps[-1].keys[key] = value
        return steps

    def _block(self, start: int, indent: int) -> tuple[str, int]:
        """Return the lines of a block that is deeper than *indent*, and where it ends."""
        end = start
        while end < len(self.lines):
            line = self.lines[end]
            if line.strip() and len(line) - len(line.lstrip()) <= indent:
                break
            end += 1
        return textwrap.dedent("\n".join(self.lines[start:end])), end


class LocalRun:
    """One run of the workflow on a temporary clone of the last commit."""

    def __init__(self, root: Path, workflow: Workflow) -> None:
        self.root, self.workflow = root, workflow
        # A virtual environment or a git hook that is active here must not reach the clone.
        self.env = {
            k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV" and not k.startswith("GIT_")
        }
        self.env["CI"] = "true"

    def _git(self, *args: str) -> str:
        done = subprocess.run(
            ["git", "-C", str(self.root), *args],
            capture_output=True,
            text=True,
            check=False,
            env=self.env,
        )
        if done.returncode != 0:
            raise WorkflowError(f"git {args[0]} failed: {done.stderr.strip()}")
        return done.stdout.strip()

    def run(self) -> int:
        """Run the steps in order and return 0, or 1 when one of them failed."""
        commit = self._git("rev-parse", "HEAD")
        changed = len(self._git("status", "--porcelain").splitlines())
        if changed:
            print(f"note: {changed} change(s) are not committed, so they are not checked")
        with tempfile.TemporaryDirectory() as folder:
            clone = Path(folder) / "clone"
            self._git("clone", "-q", "--no-checkout", str(self.root), str(clone))
            self._git("-C", str(clone), "checkout", "-q", "--detach", commit)
            for step in self.workflow.steps:
                if step.reason_not_run():
                    continue
                print(f"== {step.name}", flush=True)
                done = subprocess.run(
                    ["bash", "-eo", "pipefail", "-c", step.keys["run"]],
                    cwd=clone,
                    env=self.env,
                    check=False,
                )
                if done.returncode != 0:
                    self._report(commit, f"FAILED at '{step.name}', exit code {done.returncode}")
                    return 1
        self._report(commit, "passed")
        return 0

    @staticmethod
    def _report(commit: str, outcome: str) -> None:
        print(f"\nlocal CI, {date.today().isoformat()}, commit {commit[:10]}: {outcome}")


def list_steps(workflow: Workflow) -> int:
    """Print what would run and what would not."""
    for step in workflow.steps:
        reason = step.reason_not_run()
        print(f"not run  {step.name} ({reason})" if reason else f"run      {step.name}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="repository root")
    ap.add_argument("--list", action="store_true", help="print the steps and run nothing")
    args = ap.parse_args()
    root = args.root.resolve()
    try:
        workflow = Workflow(root / WORKFLOW)
        return list_steps(workflow) if args.list else LocalRun(root, workflow).run()
    except WorkflowError as exc:
        print(f"{WORKFLOW} was not run: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
