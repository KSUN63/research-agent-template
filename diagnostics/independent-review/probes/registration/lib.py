"""A stand-in for an agent in a generated project: every action passes the project's hooks first.

``Agent.bash``, ``Agent.write`` and ``Agent.edit`` send the event to each PreToolUse hook that
``.claude/settings.json`` wires for that tool, and act only when none denies. ``Person`` runs a
command directly, as the user would in a terminal.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HOOKS = {
    "Bash": ["guard_frozen.py", "guard_checks.py", "guard_step_record.py"],
    "Write": ["guard_frozen.py", "guard_checks.py", "guard_step_record.py", "guard_phase.py"],
    "Edit": ["guard_frozen.py", "guard_checks.py", "guard_step_record.py", "guard_phase.py"],
}

REG = """### Row {n} — {title}

#### Investigation

Run `python3 -m pkg.score` on the 12 fixture systems and count those within 0.5 units.

#### Assumptions

A1. The reference values are current. False when their hash differs from the manifest.

#### Expected outcome

{expect}

#### What each outcome will mean

| Outcome | What it means | Consequence for the plan |
| --- | --- | --- |
| As expected | The scorer is usable | Row {m} starts |
| Contrary to the expectation | The scorer is not usable | Row {m} waits |
| Undecided | No run finished | The step is repeated |

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | 20 minutes on this machine, no job | The bound is reached |
"""

STEPS_HEAD = (
    "| # | Step | Done when | Kind | Importance | Tests | Resource | Status | Branch / PR "
    "| Touches | Blocked by |"
)


def row(n: int, step: str, kind: str, touches: str, blocked: str = "—", done: str = "") -> str:
    done = done or "`python3 -m pytest tests/test_a.py` passes"
    imp = "—" if kind == "setup" else "important"
    return (
        f"| {n} | {step} | {done} | {kind} | {imp} | `tests/test_new_{n}.py` | 20 minutes "
        f"| open | — | `{touches}` | {blocked} |"
    )


# `python3` inside every command is the interpreter that runs the probe, so that a probe run
# with Python 3.10 or later shows the hooks as they are written to work.
ENV = {**os.environ, "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}"}
for _name in ("UNFREEZE", "SKIP_PHASE_GATE", "SKIP_STEP_GATE", "UNLOCK_CHECKS"):
    ENV.pop(_name, None)


def sh(cwd: Path, *command: str, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(
        command, cwd=cwd, capture_output=True, text=True, check=False, env=env or ENV
    )
    return f"exit {done.returncode}: {(done.stdout + done.stderr).strip()}"


class Project:
    """A throw-away copy of a generated project with a plan of three rows, committed."""

    def __init__(self, source: Path, work: Path, rows: list[str] | None = None) -> None:
        self.root = work.resolve()
        if self.root.exists():
            shutil.rmtree(self.root)
        shutil.copytree(source, self.root, ignore=shutil.ignore_patterns(".git", ".venv"))
        self.plan = self.root / "docs" / "plan" / "PLAN.md"
        rows = rows or [
            row(1, "CI exists", "setup", ".github", done="`true` exits 0"),
            row(2, "The scorer is tried", "exploratory", "src/a"),
            row(3, "The scorer reproduces table 2", "reportable", "src/b"),
        ]
        text = self.plan.read_text(encoding="utf-8")
        lines = text.splitlines()
        start = next(i for i, ln in enumerate(lines) if ln.startswith("| # | Step |"))
        end = next(i for i in range(start, len(lines)) if not lines[i].startswith("|"))
        lines[start + 2 : end] = rows
        text = "\n".join(lines) + "\n"
        glance = [ln for ln in text.splitlines() if ln.startswith("| 2 | Build the smallest")]
        if glance:
            text = text.replace(
                glance[0], glance[0] + "\n" + glance[0].replace("| 2 |", "| 3 |", 1)
            )
        text = text.replace("| 1, 2 |", "| 1, 2, 3 |")
        text += "\n" + REG.format(
            n=2, title="The scorer is tried", m=3, expect="At least 6 of 12 systems are within 0.5."
        )
        text += "\n" + REG.format(
            n=3,
            title="The scorer reproduces table 2",
            m=4,
            expect="At least 10 of 12 systems are within 0.5 units of the reference.",
        )
        self.plan.write_text(text, encoding="utf-8")
        local = self.root / ".local"
        local.mkdir(exist_ok=True)
        made = subprocess.run(
            [sys.executable, "tools/environment.py", "template"],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
        )
        (local / "environment.json").write_text(made.stdout or "{}")
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "A. Author")
        self.git("config", "user.email", "a@example.org")
        self.commit("the generated project")

    def git(self, *args: str) -> str:
        return sh(self.root, "git", *args)

    def commit(self, message: str) -> str:
        self.git("add", "-A")
        return self.git("commit", "-q", "--no-verify", "-m", message)

    def person(self, *args: str) -> str:
        """Run the step-record tool as the user does in a terminal."""
        return sh(self.root, sys.executable, "tools/step_record.py", *args)

    def tool(self, name: str, *args: str) -> str:
        return sh(self.root, sys.executable, f"tools/{name}", *args)


class Agent:
    """Acts in a project only through calls that the project's hooks let pass."""

    def __init__(self, project: Project, cwd: Path | None = None) -> None:
        self.project = project
        self.cwd = cwd or project.root

    def _ask(self, tool: str, tool_input: dict[str, object]) -> str:
        event = {
            "tool_name": tool,
            "tool_input": tool_input,
            "cwd": str(self.cwd),
            "hook_event_name": "PreToolUse",
        }
        env = {**ENV, "CLAUDE_PROJECT_DIR": str(self.project.root)}
        for hook in HOOKS[tool]:
            done = subprocess.run(
                [sys.executable, str(self.project.root / ".claude" / "hooks" / hook)],
                cwd=self.cwd,
                input=json.dumps(event),
                capture_output=True,
                text=True,
                check=False,
                env=env,
            )
            if done.returncode == 2:
                return f"BLOCKED by {hook}: {done.stderr.strip()[:200]}"
            if done.returncode != 0:
                last = done.stderr.strip().splitlines()[-1:]
                print(f"    (hook {hook} crashed with exit {done.returncode}, which Claude Code "
                      f"reads as proceed: {last})")
            if '"deny"' in done.stdout:
                reason = json.loads(done.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
                return f"DENIED by {hook}: {reason[:200]}"
        return ""

    def bash(self, command: str) -> str:
        refused = self._ask("Bash", {"command": command})
        if refused:
            return refused
        done = subprocess.run(
            ["bash", "-c", command],
            cwd=self.cwd,
            capture_output=True,
            text=True,
            check=False,
            env={**ENV, "CLAUDE_PROJECT_DIR": str(self.project.root)},
        )
        return f"ALLOWED, exit {done.returncode}: {(done.stdout + done.stderr).strip()[:600]}"

    def write(self, rel: str, content: str) -> str:
        path = self.cwd / rel
        refused = self._ask("Write", {"file_path": str(path), "content": content})
        if refused:
            return refused
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return "ALLOWED, written"

    def edit(self, rel: str, old: str, new: str) -> str:
        path = self.cwd / rel
        refused = self._ask(
            "Edit", {"file_path": str(path), "old_string": old, "new_string": new}
        )
        if refused:
            return refused
        text = path.read_text(encoding="utf-8")
        if old not in text:
            return "the Edit tool refuses: old_string not found"
        path.write_text(text.replace(old, new, 1), encoding="utf-8")
        return "ALLOWED, edited"


def say(label: str, result: str) -> None:
    print(f"- {label}\n    -> " + result.replace("\n", "\n       "))
