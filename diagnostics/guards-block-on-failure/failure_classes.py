#!/usr/bin/env python3
"""Show how each way a guard can fail ends, and which guards the settings make block.

Usage, from the root of this repository::

    python3 diagnostics/guards-block-on-failure/failure_classes.py

The guard starts under the interpreter that runs this script.

The script copies the hooks of the template into a temporary project, breaks one guard in
six ways beside a healthy start, and starts it as Claude Code does. For each way it prints what Claude Code
receives, and what the documented rule makes of it without and with ``"onFailure": "block"``
(https://code.claude.com/docs/en/hooks, "Block the action when a hook fails"). The two
outcome columns apply that rule. No Claude Code session runs here, so they are not observed.
It then lists each hook of the template's settings with its value of ``onFailure``.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

REPO = Path(__file__).resolve().parents[2]
HOOKS = REPO / "template" / ".claude" / "hooks"
SETTINGS = REPO / "template" / ".claude" / "settings.json"
GUARD = "guard_frozen.py"
EVENT = {"tool_name": "Write", "tool_input": {"file_path": "notes.txt", "content": "x"}}


@dataclass
class Outcome:
    """What Claude Code receives from one start of the guard."""

    received: str
    verdict: bool

    @property
    def unset(self) -> str:
        """Return what happens to the tool call when ``onFailure`` is not set."""
        if self.verdict:
            return "blocked" if self.received == "exit code 2" else "goes ahead"
        return "goes ahead"

    @property
    def block(self) -> str:
        """Return what happens to the tool call with ``"onFailure": "block"``."""
        return "goes ahead" if self.received == "exit code 0" else "blocked"


class BrokenGuard:
    """A copy of the template's hooks in a temporary project, with one fault."""

    def __init__(self, folder: Path) -> None:
        self.project = folder
        self.hooks = folder / ".claude" / "hooks"
        shutil.copytree(HOOKS, self.hooks)
        subprocess.run(["git", "init", "-q"], cwd=folder, check=True)

    def append(self, name: str, text: str) -> None:
        """Add a line to one file of the hooks."""
        with (self.hooks / name).open("a", encoding="utf-8") as file:
            file.write(text)

    def start(self, python: str = sys.executable, timeout: float = 30) -> Outcome:
        """Start the guard with a harmless event, as Claude Code starts a hook."""
        try:
            done = subprocess.run(
                [python, str(self.hooks / GUARD)],
                input=json.dumps(EVENT),
                cwd=self.project,
                env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.project)},
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except FileNotFoundError:
            return Outcome("the command cannot start", False)
        except subprocess.TimeoutExpired:
            return Outcome("the timeout is reached", False)
        return Outcome(f"exit code {done.returncode}", done.returncode in (0, 2))


def healthy(guard: BrokenGuard) -> Outcome:
    return guard.start()


def import_fails(guard: BrokenGuard) -> Outcome:
    guard.append("_common.py", "\nimport a_module_that_does_not_exist\n")
    return guard.start()


def syntax_error(guard: BrokenGuard) -> Outcome:
    guard.append(GUARD, "\ndef (:\n")
    return guard.start()


def crash_in_main(guard: BrokenGuard) -> Outcome:
    guard.append("_common.py", "\ndef project_dir(event):\n    raise RuntimeError('fault')\n")
    return guard.start()


def file_missing(guard: BrokenGuard) -> Outcome:
    (guard.hooks / GUARD).unlink()
    return guard.start()


def no_interpreter(guard: BrokenGuard) -> Outcome:
    return guard.start(python="a-python3-that-does-not-exist")


def too_slow(guard: BrokenGuard) -> Outcome:
    guard.append("_common.py", "\nimport time\n\ntime.sleep(5)\n")
    return guard.start(timeout=1)


CASES: dict[str, Callable[[BrokenGuard], Outcome]] = {
    "The guard is healthy": healthy,
    "A module that the guard imports cannot be imported": import_fails,
    "The guard file has a syntax error": syntax_error,
    "The guard raises an error while it judges": crash_in_main,
    "The guard file is missing": file_missing,
    "python3 is not on the machine": no_interpreter,
    "The guard runs longer than its timeout": too_slow,
}


def wired() -> list[tuple[str, str, str]]:
    """Return each hook of the template's settings: its event, its file and ``onFailure``."""
    settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
    rows = []
    for event, groups in settings["hooks"].items():
        for group in groups:
            for hook in group["hooks"]:
                name = Path(hook["args"][0]).name
                rows.append((event, name, hook.get("onFailure", "not set")))
    return rows


def main() -> int:
    print("| How the guard fails | Claude Code receives | onFailure not set | onFailure block |")
    print("| --- | --- | --- | --- |")
    for title, case in CASES.items():
        with tempfile.TemporaryDirectory() as folder:
            outcome = case(BrokenGuard(Path(folder) / "project"))
        print(f"| {title} | {outcome.received} | {outcome.unset} | {outcome.block} |")
    print()
    print("| Event | Hook | onFailure |")
    print("| --- | --- | --- |")
    for event, name, value in wired():
        print(f"| {event} | {name} | {value} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
