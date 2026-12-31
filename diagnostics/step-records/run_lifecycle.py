#!/usr/bin/env python3
"""Walk one step through its whole life in a freshly generated project.

The unit tests in ``template/tests/`` check each hook and each command alone. This script
checks that they agree with each other when they run in the order of a real step, in a
project that Copier generated from the working tree. It prints every decision. The
recorded run is in the tag v0.0.2:
``git show v0.0.2:diagnostics/step-records/output.txt``.

Usage: ``uvx --with copier python diagnostics/step-records/run_lifecycle.py``
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2]
RECORD = "docs/plan/steps/03-scorer.md"
ANSWERS = {
    "project_name": "Lifecycle",
    "end_goal": "State X is reached at a cost below Y on system Z.",
    "author_name": "A. Author",
    "author_email": "a@example.org",
}


class Lifecycle:
    """Runs hooks and commands in one generated project and counts what disagrees."""

    def __init__(self, project: Path) -> None:
        self.project = project
        self.failures = 0

    def hook(self, name: str, event: dict[str, object]) -> str:
        """Run one hook as Claude Code runs it, and return its decision in one word."""
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.project)}
        done = subprocess.run(
            ["python3", f".claude/hooks/{name}"],
            input=json.dumps(event),
            cwd=self.project,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if not done.stdout:
            return "allow"
        out = json.loads(done.stdout)
        specific = out.get("hookSpecificOutput", {})
        return specific.get("permissionDecision") or out.get("decision") or "message"

    def tool(self, *args: str) -> int:
        """Run ``tools/step_record.py`` and return its exit code."""
        done = subprocess.run(
            ["python3", "tools/step_record.py", *args],
            cwd=self.project,
            capture_output=True,
            text=True,
            check=False,
        )
        return done.returncode

    def expect(self, what: str, observed: object, expected: object) -> None:
        """Print one line of the run, and count it when it differs from the expectation."""
        verdict = "ok  " if observed == expected else "FAIL"
        self.failures += observed != expected
        print(f"{verdict} {what}: expected {expected!r}, observed {observed!r}")

    def edit(self, old: str, new: str, apply: bool = True) -> str:
        """Ask the record guard about an edit, and apply the edit when it is allowed."""
        event: dict[str, object] = {
            "tool_name": "Edit",
            "tool_input": {"file_path": RECORD, "old_string": old, "new_string": new},
        }
        decision = self.hook("guard_step_record.py", event)
        path = self.project / RECORD
        if decision == "allow" and apply:
            path.write_text(path.read_text().replace(old, new, 1))
        return decision

    def src_edit(self) -> str:
        """Ask the gate on ``src/`` about an edit of an implementation file."""
        event = {"tool_name": "Write", "tool_input": {"file_path": "src/lifecycle/a.py"}}
        return self.hook("guard_phase.py", event)

    def stop(self) -> str:
        """Ask the re-evaluation gate whether the turn may end."""
        (self.project / ".claude" / ".reevaluate_gate_state").unlink(missing_ok=True)
        return self.hook("reevaluate_gate.py", {"hook_event_name": "Stop"})

    def run(self) -> int:
        """Walk one step from the plan approval to the closed record."""
        project = self.project
        (project / ".local").mkdir()
        (project / ".local" / "environment.json").write_text("{}")
        plan = project / "docs" / "plan" / "PLAN.md"
        plan.write_text(plan.read_text().replace("Status: draft", "Status: approved"))

        print("# 1. The plan is approved and no step is registered")
        self.expect("edit under src/", self.src_edit(), "deny")
        self.expect("check on a project with no record", self.tool("check"), 0)

        print("# 2. The agent registers step 3")
        self.expect("new", self.tool("new", "3", "scorer", "--title", "The scorer runs"), 0)
        self.expect("approve an unfinished registration", self.tool("approve", "3", "--by", "A"), 1)
        for part in ("Investigation", "Assumptions", "Expected outcome"):
            filled = f"### {part}\n\nAt least 10 of 12 systems within 0.5 kcal/mol."
            self.expect(f"fill {part}", self.edit(f"### {part}\n\nTODO", filled), "allow")
        for _ in range(3):
            self.edit("| TODO | TODO |", "| The scorer is usable | Row 4 starts |")
        self.expect(
            "agent sets Status itself", self.edit("Status: draft", "Status: approved"), "deny"
        )
        approve = {
            "tool_name": "Bash",
            "tool_input": {"command": "python3 tools/step_record.py approve 3 --by A"},
        }
        self.expect("agent runs approve", self.hook("guard_step_record.py", approve), "deny")
        self.expect("edit under src/ before approval", self.src_edit(), "deny")
        self.expect("end of turn with a complete draft", self.stop(), "message")

        print("# 3. A person approves, and the work runs")
        self.expect("approve", self.tool("approve", "3", "--by", "A. Author"), 0)
        self.expect("edit under src/ after approval", self.src_edit(), "allow")
        self.expect("end of turn during the work", self.stop(), "allow")

        print("# 4. The result contradicts the expectation")
        self.expect(
            "write the result",
            self.edit("## Result\n", "## Result\n\n9 of 12 within 0.5.\n"),
            "allow",
        )
        self.expect(
            "lower the expectation to fit",
            self.edit("At least 10 of 12", "At least 9 of 12"),
            "deny",
        )
        self.expect("end of turn without analysis", self.stop(), "block")
        self.expect("accept before the analysis", self.tool("accept", "3", "--by", "A"), 1)

        print("# 5. The analysis is added on top, and the plan change is proposed")
        self.expect("write the verdict", self.edit("Verdict: —", "Verdict: contradicted"), "allow")
        proposal = "| 4 | change the tolerance question | 9 of 12 |\n\n## Amendments"
        self.expect("write the consequence", self.edit("## Amendments", proposal), "allow")
        self.expect("end of turn with a complete analysis", self.stop(), "message")
        self.expect("check", self.tool("check"), 0)

        print("# 6. A person accepts, and the record is closed")
        self.expect("accept", self.tool("accept", "3", "--by", "A. Author"), 0)
        self.expect(
            "rewrite the result afterwards", self.edit("9 of 12 within", "12 of 12 within"), "deny"
        )
        self.expect(
            "add an amendment",
            self.edit("## Amendments\n", "## Amendments\n\n2026-11-29: note.\n"),
            "allow",
        )
        self.expect("edit under src/ after closure", self.src_edit(), "deny")
        self.expect("check", self.tool("check"), 0)

        print("# 7. The lock is checked outside Claude Code as well")
        path = project / RECORD
        path.write_text(path.read_text().replace("At least 10 of 12", "At least 9 of 12", 1))
        self.expect("check after an edit in an editor", self.tool("check"), 1)

        print(f"\n{self.failures} of the lines above differ from the expectation.")
        return 1 if self.failures else 0


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "project"
        command = ["copier", "copy", "--defaults", "--vcs-ref", "HEAD"]
        for key, value in ANSWERS.items():
            command += ["-d", f"{key}={value}"]
        done = subprocess.run(
            [*command, str(TEMPLATE), str(project)], capture_output=True, text=True, check=False
        )
        if done.returncode != 0:
            print(f"Copier failed: {done.stderr}", file=sys.stderr)
            return 2
        subprocess.run(["git", "init", "-q"], cwd=project, check=True)
        return Lifecycle(project).run()


if __name__ == "__main__":
    raise SystemExit(main())
