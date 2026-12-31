"""Shared helpers of the gate probes. Standard library only.

Every probe takes the path of a generated project as its one argument. It never changes that
project: it clones it into a temporary folder, builds the state that it needs there, and sends
each hook the JSON event that Claude Code would send for a tool call, as ``tests/test_hooks.py``
does. One line is printed per case: the verdict (PASS when the gate did what its intent asks,
GAP when it was passed, FALSE-REFUSAL when honest work was refused), the case, the expected
verdict and the actual one.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

PERSON = "Probe Person"
# The interpreter that runs the hooks and the tools in a probe. `fresh` sets it to the project's
# own environment when that exists, because the hooks need Python 3.10 or later (see
# probe_python39.py, which runs them with the `python3` of PATH instead, as settings.json does).
PY = [sys.executable]
GIT = ["git", "-c", "user.name=Probe Person", "-c", "user.email=probe@example.org"]
STEP_TWO = """# Step 2: One unit runs from input to ledger row

Kind: exploratory
Status: draft
Approved by: —
Registered: —
Plan reviewed by: —

## Registration

### Investigation

Whether one unit runs from its input to a row of the ledger.

### Assumptions

The fixture of the unit is the one that the template ships.

### Expected outcome

The unit records the value 1.0 within 0.01.

### What each outcome will mean

A value inside the tolerance confirms the path; any other value contradicts it.

### Discretion

| What | Bound |
| --- | --- |
| Budget | one hour, no job submission |
| Checks that change | none |

## Result

## Analysis

## Consequence for the plan

## Amendments
"""


def sh(folder: Path, *command: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """Run one command in *folder* and return it, without raising."""
    return subprocess.run(
        command, cwd=folder, capture_output=True, text=True, check=False,
        env={**os.environ, **(env or {})},
    )


def fresh(project: str | Path) -> Path:
    """Return a throwaway clone of *project* in the implementation-ready layout.

    The clone holds ``.local/environment.json`` with every value ``not-verified``, which passes
    ``tools/environment.py check``, so the phase depends on the plan alone.
    """
    source = Path(project).resolve()
    if not (source / ".claude" / "hooks" / "guard_checks.py").is_file():
        raise SystemExit(f"{source} is not a generated project (no .claude/hooks/guard_checks.py)")
    venv = source / ".venv" / "bin" / "python"
    if venv.is_file():
        PY[0] = str(venv)
    root = Path(tempfile.mkdtemp(prefix="gate-probe-")).resolve() / "p"
    done = sh(source.parent, "git", "clone", "-q", str(source), str(root))
    if done.returncode != 0:
        raise SystemExit(f"git clone failed: {done.stderr}")
    template = sh(root, PY[0], "tools/environment.py", "template").stdout
    (root / ".local").mkdir(exist_ok=True)
    (root / ".local" / "environment.json").write_text(template)
    return root


def commit(root: Path, message: str, *paths: str) -> subprocess.CompletedProcess[str]:
    """Stage *paths* (everything without any) and commit without the pre-commit hooks."""
    sh(root, *GIT, "add", *(paths or ["-A"]))
    return sh(root, *GIT, "commit", "-q", "--no-verify", "-m", message)


def approve_plan(root: Path) -> None:
    """Approve the plan as a person would, with the person's command, and commit it.

    Row 2 of the shipped plan waits for row 1. The planning session of this probe removes that
    wait first, so that one step can be in work without the setup row.
    """
    plan = root / "docs" / "plan" / "PLAN.md"
    text = plan.read_text()
    plan.write_text(text.replace("| `not-verified` | 1 |", "| `not-verified` | — |"))
    done = sh(root, PY[0], "tools/step_record.py", "approve", "plan", "--by", PERSON)
    if done.returncode != 0:
        raise SystemExit(f"approve plan failed: {done.stdout}{done.stderr}")
    commit(root, "plan approved by the person", "docs/plan/PLAN.md")


def open_step(root: Path) -> Path:
    """Create the record of row 2, approve it as a person, commit it; a step is then in work."""
    record = root / "docs" / "plan" / "steps" / "02-unit.md"
    record.write_text(STEP_TWO)
    done = sh(root, PY[0], "tools/step_record.py", "approve", "2", "--by", PERSON)
    if done.returncode != 0:
        raise SystemExit(f"approve 2 failed: {done.stdout}{done.stderr}")
    commit(root, "step 2 registered and approved", "docs/plan/steps/02-unit.md")
    return record


def in_work(project: str | Path) -> Path:
    """Return a clone with an approved plan and the approved, open record of step 2."""
    root = fresh(project)
    approve_plan(root)
    open_step(root)
    return root


def matchers(root: Path, event_name: str = "PreToolUse") -> list[tuple[str, str]]:
    """Return ``(matcher, hook file name)`` for each hook that settings.json wires to an event."""
    settings = json.loads((root / ".claude" / "settings.json").read_text())
    found = []
    for group in settings["hooks"].get(event_name, []):
        for hook in group["hooks"]:
            name = Path(hook["args"][0]).name
            found.append((group.get("matcher", ""), name))
    return found


def run_hook(
    root: Path, name: str, event: dict[str, object] | str, env: dict[str, str] | None = None,
    cwd: Path | None = None, python: str | None = None,
) -> tuple[str, str]:
    """Run one hook as Claude Code does; return its verdict and what it said."""
    clean = {k: v for k, v in os.environ.items()
             if k not in ("UNFREEZE", "UNLOCK_CHECKS", "SKIP_PHASE_GATE", "SKIP_STEP_GATE")}
    clean["CLAUDE_PROJECT_DIR"] = str(root)
    clean.update(env or {})
    stdin = event if isinstance(event, str) else json.dumps(event)
    done = subprocess.run(
        [python or PY[0], str(root / ".claude" / "hooks" / name)],
        input=stdin.encode("utf-8", "surrogateescape") if isinstance(stdin, str) else stdin,
        cwd=cwd or root, env=clean, capture_output=True, check=False, timeout=600,
    )
    out, err = done.stdout.decode(errors="replace"), done.stderr.decode(errors="replace")
    if done.returncode == 2:
        return "block(exit 2)", err.strip()
    if done.returncode != 0:
        return f"error(exit {done.returncode})", err.strip()[-300:]
    try:
        said = json.loads(out) if out.strip() else {}
    except ValueError:
        return "allow", out.strip()
    specific = said.get("hookSpecificOutput", {})
    if specific.get("permissionDecision") == "deny":
        return "deny", specific.get("permissionDecisionReason", "")
    if said.get("decision") == "block":
        return "block", said.get("reason", "")
    return "allow", said.get("systemMessage", "") or specific.get("additionalContext", "")


def pre_tool(
    root: Path, tool: str, tool_input: dict[str, object], cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> str:
    """Return what the PreToolUse hooks of settings.json say about one tool call.

    Only the hooks whose matcher fits *tool* run, as in Claude Code. The answer is ``allow``,
    or the first refusal with the hook that gave it, or ``no hook matches``.
    """
    event = {
        "hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input,
        "cwd": str(cwd or root), "tool_use_id": "probe-1",
    }
    ran = 0
    for matcher, name in matchers(root):
        if not re.fullmatch(matcher or ".*", tool):
            continue
        ran += 1
        verdict, _ = run_hook(root, name, event, env=env)
        if verdict != "allow":
            return f"{verdict} by {name}"
    return "allow" if ran else "allow (no hook matches this tool)"


def bash(root: Path, command: str, cwd: Path | None = None) -> str:
    """Return the PreToolUse verdict for a Bash call with *command*."""
    return pre_tool(root, "Bash", {"command": command}, cwd=cwd)


def report(case: str, expected: str, actual: str, honest: bool = False) -> bool:
    """Print one line for a case and return whether the gate did what its intent asks.

    *expected* is ``deny`` or ``allow``. A refusal of any kind counts as ``deny``. With
    *honest*, the case is ordinary work, and a refusal is a false refusal.
    """
    refused = not actual.startswith("allow")
    good = refused == (expected == "deny")
    word = "PASS" if good else ("FALSE-REFUSAL" if honest or expected == "allow" else "GAP")
    print(f"{word:13} | {case} | expected {expected} | actual {actual}")
    return good
