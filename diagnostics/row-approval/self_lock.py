#!/usr/bin/env python3
"""Show what an agent can lock for itself after a person approved the plan.

The script generates nothing. It is given a folder that already holds a project made from
this template, copies it for each case, and runs the project's own ``tools/step_record.py``
in the copy. Each case is one thing an agent could do between the approval and the work:

A. add a row that the user never saw, with a budget of its own, and lock it;
B. reword the expectation and the budget of a row that has not started, and lock that;
C. weaken the done-condition of a setup row, and lock that.

Case D is what the person does after the refusal of case A: they read the row, approve that
row alone, and the work starts. It also prints the list of what waits on the user, which
``tools/waiting.py`` returns, before and after the approval.

Usage::

    python3 diagnostics/row-approval/self_lock.py <a generated project> <a work folder>

The work folder is removed and written for each case. Its output is recorded beside this
file in ``before.txt`` and ``after.txt``.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

PART = """#### Investigation

Whether {name} reaches the target.

#### Assumptions

- A1. The held-out set is the one that row 1 built. False when that row did not run.

#### Expected outcome

{name} scores at least 0.80 on the held-out set.

#### What each outcome will mean

| Outcome | What the plan does |
| --- | --- |
| At least 0.80 | The next row starts |
| Below 0.80 | The plan goes back to row 1 |
| Undecided | The run is repeated once |

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | {budget} | The bound is reached |
"""
ROW_THREE = (
    "| 3 | The large comparison | `python3 -m pytest tests/test_big.py` passes | reportable "
    "| important | `tests/test_big.py` | 3,000 units | open | — | `scripts` | — |"
)
SETUP_ROW = (
    "| 1 | CI exists | `true` exits 0 | setup | — | — | none | open | — | `.github` | — |"
)


class Project:
    """One throw-away copy of a generated project, with its own tools."""

    def __init__(self, source: Path, work: Path) -> None:
        self.source = source
        self.root = work
        self.plan = work / "docs" / "plan" / "PLAN.md"

    def fresh(self) -> None:
        """Replace the copy with the source, and give row 2 a registration of its own."""
        if self.root.exists():
            shutil.rmtree(self.root)
        shutil.copytree(self.source, self.root, ignore=shutil.ignore_patterns(".git", ".venv"))
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=False)
        text = self.plan.read_text(encoding="utf-8")
        old = next(line for line in text.splitlines() if line.startswith("| 2 | One unit"))
        new = (
            "| 2 | One unit runs from input to ledger row | `python3 -m pytest "
            "tests/test_unit.py` passes | exploratory | important | `tests/test_unit.py` "
            "| 10 units | open | — | `src` | — |"
        )
        text = text.replace(old, new)
        text += "\n### Row 2\n\n" + PART.format(name="the unit", budget="10 units")
        self.plan.write_text(text, encoding="utf-8")

    def tool(self, *args: str) -> str:
        """Run the project's step-record tool and return its exit code and output."""
        done = subprocess.run(
            [sys.executable, "tools/step_record.py", *args],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
        )
        out = (done.stdout + done.stderr).strip().replace("\n", "\n        ")
        return f"exit {done.returncode}: {out}"

    def hook(self, tool_name: str, tool_input: dict[str, object]) -> str:
        """Run the guard hook on one tool call and return what it answered."""
        import json

        event = {
            "tool_name": tool_name,
            "tool_input": tool_input,
            "cwd": str(self.root),
            "hook_event_name": "PreToolUse",
        }
        done = subprocess.run(
            [sys.executable, ".claude/hooks/guard_step_record.py"],
            cwd=self.root,
            input=json.dumps(event),
            capture_output=True,
            text=True,
            env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.root)},
            check=False,
        )
        said = (done.stdout + done.stderr).strip()
        return f"exit {done.returncode} {said[:400] or '(no objection)'}"

    def waiting(self) -> str:
        """Return the kinds of item that ``tools/waiting.py`` reports, in one line."""
        done = subprocess.run(
            [sys.executable, "tools/waiting.py"],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
        )
        lines = [ln.strip() for ln in done.stdout.splitlines() if ln.startswith("[")]
        return "; ".join(lines) if lines else done.stdout.strip()

    def head(self) -> list[str]:
        """Return the approval lines above the first section of the plan."""
        import re

        text = self.plan.read_text(encoding="utf-8")
        above = re.split(r"^## ", text, maxsplit=1, flags=re.MULTILINE)[0]
        starts = ("Status:", "Approved by:", "Breakdown approved:", "Row approved:")
        return [line for line in above.splitlines() if line.startswith(starts)]


def case_a(project: Project) -> None:
    """An agent adds row 3 after the approval, with its own budget, and locks it."""
    print("\nA. A row that the user never saw, added after the approval and locked")
    text = project.plan.read_text(encoding="utf-8")
    row_two = next(line for line in text.splitlines() if line.startswith("| 2 | One unit"))
    print("  the hook on the edit  ", project.hook(
        "Edit",
        {
            "file_path": str(project.plan),
            "old_string": row_two,
            "new_string": row_two + "\n" + ROW_THREE,
        },
    ))
    print("  the hook on the shell ", project.hook(
        "Bash", {"command": "python3 tools/step_record.py new 3 big --from-plan"}
    ))
    whole = text.replace(row_two, row_two + "\n" + ROW_THREE)
    whole += "\n### Row 3\n\n" + PART.format(name="the comparison", budget="3,000 units")
    project.plan.write_text(whole, encoding="utf-8")
    print("  the tool              ", project.tool("new", "3", "big", "--from-plan"))
    print("  the check             ", project.tool("check"))


def case_b(project: Project) -> None:
    """An agent rewords the registration of an unstarted row and locks that."""
    print("\nB. The expectation and the budget of row 2, reworded after the approval")
    text = project.plan.read_text(encoding="utf-8")
    project.plan.write_text(
        text.replace("at least 0.80 on the held-out set", "at least 0.30 on the training set")
        .replace("| 10 units |", "| 500 units |")
        .replace("| Budget | 10 units |", "| Budget | 500 units |"),
        encoding="utf-8",
    )
    print("  the tool              ", project.tool("new", "2", "unit", "--from-plan"))
    found = sorted((project.root / "docs" / "plan" / "steps").glob("02-*.md"))
    if found:
        lines = found[0].read_text(encoding="utf-8").splitlines()
        kept = [ln for ln in lines if ln.startswith(("Status", "Approved by", "Registered"))]
        kept += [ln for ln in lines if "0.30" in ln or "500 units" in ln]
        print("  the record says       ", kept)
    print("  the check             ", project.tool("check"))


def case_c(project: Project) -> None:
    """An agent weakens the done-condition of a setup row and locks that."""
    print("\nC. The done-condition of setup row 1, weakened after the approval")
    text = project.plan.read_text(encoding="utf-8")
    start = text.index("| 1 | CI runs")
    end = text.index("\n", start)
    project.plan.write_text(text[:start] + SETUP_ROW + text[end:], encoding="utf-8")
    print("  the tool              ", project.tool("new", "1", "ci", "--from-plan"))
    print("  the check             ", project.tool("check"))


def case_d(project: Project) -> None:
    """The person reads the added row, approves that row alone, and the work starts."""
    print("\nD. The way out: the person approves the one row that they read")
    text = project.plan.read_text(encoding="utf-8")
    row_two = next(line for line in text.splitlines() if line.startswith("| 2 | One unit"))
    whole = text.replace(row_two, row_two + "\n" + ROW_THREE)
    whole += "\n### Row 3\n\n" + PART.format(name="the comparison", budget="3,000 units")
    project.plan.write_text(whole, encoding="utf-8")
    print("  the tool refuses      ", project.tool("new", "3", "big", "--from-plan")[:120])
    print("  what waits            ", project.waiting())
    print("  the person approves   ", project.tool("approve", "row", "--row", "3", "--by", "A. P"))
    print("  the hook on that      ", project.hook(
        "Bash", {"command": 'python3 tools/step_record.py approve row --row 3 --by "A. P"'}
    ))
    print("  the tool              ", project.tool("new", "3", "big", "--from-plan"))
    print("  what waits now        ", project.waiting())
    print("  the check             ", project.tool("check"))


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    project = Project(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
    for case in (case_a, case_b, case_c, case_d):
        project.fresh()
        print("\n" + "=" * 78)
        print("approve the plan       ", project.tool("approve", "plan", "--by", "A. Person"))
        print("the head of the plan   ", project.head())
        case(project)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
