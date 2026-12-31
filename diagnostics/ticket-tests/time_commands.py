#!/usr/bin/env python3
"""Time single commands of the ticket tool in two generated projects, in turns.

Usage::

    python3 diagnostics/ticket-tests/time_commands.py <old project> <new project> [--rounds 15]

Both projects need their environment (``uv sync --all-extras``). Each version gets the
repository that its own ticket tests start from, with an approved plan of five rows, in a
temporary folder. The script then runs each command in the old and the new repository in
turns, and prints the median of the wall clock and the number of git processes. The commands
only read, so every round finds the same state.
"""

from __future__ import annotations

import argparse
import os
import shutil
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

COMMANDS = (["next"], ["check"])
# The fixture of the tests builds the repository, and this test copies it out of pytest.
KEEP = """
import os, shutil, sys
sys.path.insert(0, os.environ["TESTS"])
from test_tickets import *  # noqa: F403

def test_keep(repo):
    shutil.copytree(repo, os.environ["KEPT"])
"""


class Version:
    """The ticket tool of one generated project, in a repository of its own."""

    def __init__(self, project: Path, folder: Path) -> None:
        self.python = project / ".venv" / "bin" / "python"
        self.repo = folder / "repo"
        probe = folder / "keep.py"
        probe.write_text(KEEP, encoding="utf-8")
        env = {**self.environment(), "TESTS": str(project / "tests"), "KEPT": str(self.repo)}
        command = [str(self.python), "-m", "pytest", "-q", "-p", "no:cacheprovider"]
        command += ["-c", os.devnull, "--rootdir", str(folder), f"{probe}::test_keep"]
        done = subprocess.run(command, env=env, capture_output=True, text=True, check=False)
        if done.returncode != 0:
            raise SystemExit(f"the repository of {project} was not built\n{done.stdout[-1500:]}")

    @staticmethod
    def environment() -> dict[str, str]:
        """Return the environment without the setting that makes Python compile every time."""
        return {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}

    def run(self, command: list[str], **env: str) -> float:
        """Run one command of the tool and return its wall clock in milliseconds."""
        began = time.perf_counter()
        subprocess.run(
            [str(self.python), "tools/tickets.py", *command],
            cwd=self.repo,
            env={**self.environment(), **env},
            capture_output=True,
            check=False,
        )
        return 1000 * (time.perf_counter() - began)

    def gits(self, command: list[str]) -> int:
        """Return how many git processes one command starts."""
        trace = self.repo.parent / "trace.txt"
        trace.write_text("", encoding="utf-8")  # git writes no file when it does not run
        self.run(command, GIT_TRACE=str(trace))
        return trace.read_text(errors="replace").count("trace: built-in: git ")


def main() -> int:
    """Print one line for each command, with both versions."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path)
    parser.add_argument("--rounds", type=int, default=15)
    args = parser.parse_args()
    folder = Path(tempfile.mkdtemp())
    try:
        versions = {}
        for label in ("old", "new"):
            (folder / label).mkdir()
            versions[label] = Version(getattr(args, label).resolve(), folder / label)
        for command in COMMANDS:
            gits = {label: version.gits(command) for label, version in versions.items()}
            took: dict[str, list[float]] = {label: [] for label in versions}
            for _ in range(args.rounds):
                for label, version in versions.items():
                    took[label].append(version.run(command))
            shown = [
                f"{label} {statistics.median(times):4.0f} ms, {gits[label]:2} git runs"
                for label, times in took.items()
            ]
            print(f"tickets.py {command[0]:6} " + "   ".join(shown), flush=True)
    finally:
        shutil.rmtree(folder)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
