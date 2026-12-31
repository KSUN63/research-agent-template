"""Make a tool call as an agent of a given type, as Claude Code would.

A review and the second computation of a number count only as the own call of the agent that
did them (``tools/proof.py``). The tests therefore send each such call to the guard first,
with the event that Claude Code documents: ``agent_type`` and ``agent_id`` stand in the input
of a hook when the call comes from a subagent, and are absent for the session itself. A call
that the guard does not deny is then run.

A folder that holds no tools of its own, as the small projects of ``test_hooks.py``, is served
by the tools and the hooks of this project.
"""

import json
import os
import shlex
import subprocess
from collections.abc import Mapping
from pathlib import Path

from tools_python import PYTHON

OWN = Path(__file__).resolve().parent.parent
REVIEWER, VERIFIER = "independent-reviewer", "result-verifier"
NO_FINDINGS = "No findings\n\n## What was tried\n\n- The committed fixture, and an empty file.\n"
ONE_MAJOR = (
    "MAJOR src/a/x.py:1: an empty input returns 0 and not an error. Input: `[]`.\n\n"
    "## What was tried\n\n- An empty list.\n"
)


def home(folder: Path) -> Path:
    """Return the project whose tools and hooks serve *folder*."""
    return folder if (folder / "tools" / "proof.py").is_file() else OWN


def guard(
    project: Path, event: Mapping[str, object], session: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Send one PreToolUse event to the ``guard_proof.py`` that serves *project*."""
    return subprocess.run(
        [PYTHON, str(home(project) / ".claude" / "hooks" / "guard_proof.py")],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(session or project)},
    )


def denial(done: subprocess.CompletedProcess[str]) -> str:
    """Return why the guard denied or blocked a call, or ``""`` when it let the call go on."""
    if done.returncode == 2:
        return done.stderr
    assert done.returncode == 0, done.stderr
    if not done.stdout.strip():
        return ""
    said = json.loads(done.stdout)["hookSpecificOutput"]
    assert said["permissionDecision"] == "deny"
    return str(said["permissionDecisionReason"])


def bash(
    folder: Path, command: str, agent_type: str = "", agent_id: str = "", lead: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Run *command* in *folder* as one Bash call of an agent, unless the guard denies it.

    A denied call returns exit code 2 and the reason as its error text. *lead* is the checkout
    of the session when the agent works in a worktree: the shell then opens there, and the
    command starts with ``cd``, as the brief of a ticket asks.
    """
    start = lead or folder
    if lead is not None:
        command = f"cd {shlex.quote(str(folder))} && {command}"
    event: dict[str, object] = {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "cwd": str(start),
    }
    if agent_type:
        event.update(agent_type=agent_type, agent_id=agent_id or f"{agent_type}-1")
    reason = denial(guard(start, event))
    if reason:
        return subprocess.CompletedProcess(command, 2, "", reason)
    tools = "tools/" if home(folder) == folder else f"{shlex.quote(str(OWN))}/tools/"
    return subprocess.run(
        ["sh", "-c", command.replace("python3 tools/", f"{shlex.quote(PYTHON)} {tools}")],
        cwd=start,
        capture_output=True,
        text=True,
        check=False,
    )


def start(project: Path, agent: str, prompt: str) -> str:
    """Return why the guard denies the start of *agent* with *prompt*, or ``""``."""
    event = {
        "hook_event_name": "PreToolUse",
        "tool_name": "Agent",
        "tool_input": {"subagent_type": agent, "prompt": prompt, "description": "x"},
        "cwd": str(project),
    }
    return denial(guard(project, event))


def state(folder: Path) -> str:
    """Return the state of the work in *folder*, as ``stop_gate.py --state`` prints it."""
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
    done = subprocess.run(
        [PYTHON, str(home(folder) / ".claude" / "hooks" / "stop_gate.py"), "--state"],
        cwd=folder,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.split()[1]


def review_command(folder: Path, findings: str = NO_FINDINGS, of: str = "") -> str:
    """Return the command with which a reviewer files *findings* for the work in *folder*."""
    return (
        f"python3 tools/review.py file --state {of or state(folder)} <<'REVIEW'\n{findings}REVIEW"
    )


def file_review(
    folder: Path,
    by: str = "reviewer-1",
    findings: str = NO_FINDINGS,
    agent: str = REVIEWER,
    lead: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """File a review of the work in *folder* as the agent *by* of the type *agent*."""
    return bash(folder, review_command(folder, findings), agent, by, lead)


def file_numbers(
    folder: Path, row: int, values: dict[str, str], by: str = "verifier-1", agent: str = VERIFIER
) -> subprocess.CompletedProcess[str]:
    """File the second computation of the values of *row* as the agent *by*."""
    given = " ".join(f"--value {shlex.quote(f'{name}={value}')}" for name, value in values.items())
    command = f'python3 tools/recompute.py file {row} {given} --how "By hand."'
    return bash(folder, command, agent, by)
