"""Run a command as a generated project would see it on a machine with no session open."""

from __future__ import annotations

import os
import pty
import subprocess
from pathlib import Path

GIT = ("git", "-c", "user.name=A. Person", "-c", "user.email=person@example.org")
# Variables that would change what a project's checks answer. The first four are the overrides
# of a person, and the others belong to the session or the git command that started the run.
REMOVED = (
    "UNFREEZE",
    "UNLOCK_CHECKS",
    "SKIP_PHASE_GATE",
    "SKIP_STEP_GATE",
    "SKIP",
    "TOOLS_PYTHON",
    "CLAUDE_PROJECT_DIR",
    "VIRTUAL_ENV",
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
)


def environment(**extra: str) -> dict[str, str]:
    """Return the environment of every command that the benchmark starts."""
    clean = {key: value for key, value in os.environ.items() if key not in REMOVED}
    return {**clean, **extra}


def run(
    folder: Path, *command: str, stdin: str | None = None, timeout: float = 900, **env: str
) -> subprocess.CompletedProcess[str]:
    """Run one command in *folder* and return it, whatever its exit code.

    A command that cannot start or does not end in time returns the exit code 127 or 124, with
    the reason as its error text, so that a caller reads every failure in one way.
    """
    try:
        return subprocess.run(
            command,
            cwd=folder,
            env=environment(**env),
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
    except OSError as error:
        return subprocess.CompletedProcess(command, 127, "", f"the command cannot start: {error}")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(command, 124, "", f"no end within {timeout:g} seconds")


def at_terminal(folder: Path, *command: str) -> subprocess.CompletedProcess[str]:
    """Run one command of the user on a terminal of its own, and type ``yes`` there.

    A command that approves in the user's name refuses to run without a terminal and asks for
    a typed ``yes``. A version of the template that asks for neither runs the same way.
    """
    master, slave = pty.openpty()
    try:
        os.write(master, b"yes\n")
        return subprocess.run(
            command,
            cwd=folder,
            env=environment(),
            stdin=slave,
            capture_output=True,
            text=True,
            check=False,
            timeout=900,
        )
    except OSError as error:
        return subprocess.CompletedProcess(command, 127, "", f"the command cannot start: {error}")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(command, 124, "", "no end within 900 seconds")
    finally:
        os.close(master)
        os.close(slave)


def said(done: subprocess.CompletedProcess[str]) -> str:
    """Return everything that a command printed."""
    return (done.stdout + done.stderr).strip()
