#!/usr/bin/env python3
"""Drive the step tools of the template through the three kinds of row, without an agent.

The scenario copies ``template/tools/`` into a temporary project, writes an approved plan
with a setup row, an exploratory row and a reportable row, and runs the commands that an
agent and a person would run. Each case states what it expects, and the script prints every
command with its output and whether the case held. It exits with 1 when a case did not hold.

Usage: ``python3 diagnostics/step-kinds/scenario.py [--keep]``
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2] / "template"

REGISTRATION = """
#### Investigation

The comparison runs both estimates on the fixed table of ten molecules.

#### Assumptions

- The table holds ten molecules with measured values; false if fewer than ten load.

#### Expected outcome

Estimate A has a lower mean absolute error than estimate B.

#### What each outcome will mean

| Outcome | What it means | Consequence for the plan |
| --- | --- | --- |
| As expected | A is the better starting point | Row 3 uses A |
| Contrary to the expectation | B is better | Row 3 uses B |
| Undecided | The difference is within noise | Row 3 compares both |

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | 10 minutes of processor time | The bound is reached |
"""


def plan(kind_column: bool = True, first_kind: str = "setup") -> str:
    """Return an approved plan with three rows, with or without the Kind column."""
    kind_head, kind_sep = ("Kind | ", "--- | ") if kind_column else ("", "")

    def kind(value: str) -> str:
        return f"{value} | " if kind_column else ""

    return (
        "# Global plan\n\nStatus: approved\nApproved by: A. Person, 2026-12-21\n\n## Steps\n\n"
        f"| # | Step | Done when | {kind_head}Tier | Tests | Resource | Status | Branch / PR "
        "| Blocked by |\n"
        f"| --- | --- | --- | {kind_sep}--- | --- | --- | --- | --- | --- |\n"
        f"| 1 | CI runs the CI-safe subset | `python3 tools/local_ci.py` passes | "
        f"{kind(first_kind)}standard | the workflow | none | open | — | — |\n"
        f"| 2 | Compare two estimates on ten molecules | the comparison table exists | "
        f"{kind('exploratory')}standard | tests/test_compare.py | 10 minutes | open | — | 1 |\n"
        f"| 3 | Report the chosen estimate | `report.md` states the error | "
        f"{kind('reportable')}load-bearing | tests/test_report.py | 10 minutes | open | — | 2 |\n"
        "\n## Registrations\n\n### Row 2 — Compare two estimates on ten molecules\n" + REGISTRATION
    )


@dataclass
class Scenario:
    """A temporary project, the commands run in it, and the cases that held or did not."""

    root: Path
    failures: list[str] = field(default_factory=list)

    @classmethod
    def create(cls, folder: Path) -> Scenario:
        """Copy the tools into *folder* and write the plan."""
        shutil.copytree(TEMPLATE / "tools", folder / "tools")
        (folder / "docs" / "plan" / "steps").mkdir(parents=True)
        (folder / "docs" / "plan" / "PLAN.md").write_text(plan())
        return cls(folder)

    def run(self, *args: str) -> subprocess.CompletedProcess[str]:
        """Run ``tools/step_record.py`` or another tool, and print the command and output."""
        tool = args[0] if args[0].endswith(".py") else "step_record.py"
        rest = args[1:] if args[0].endswith(".py") else args
        done = subprocess.run(
            [sys.executable, f"tools/{tool}", *rest],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
        )
        print(f"$ python3 tools/{tool} {' '.join(rest)}  -> exit {done.returncode}")
        for line in (done.stdout + done.stderr).strip().splitlines():
            print(f"    {line}")
        return done

    def expect(self, case: str, held: bool) -> None:
        """Print whether *case* held, and remember it when it did not."""
        print(f"{'HELD' if held else 'FAILED'}: {case}\n")
        if not held:
            self.failures.append(case)

    def record(self, name: str) -> Path:
        """Return the path of one step record."""
        return self.root / "docs" / "plan" / "steps" / name

    def edit(self, path: Path, old: str, new: str) -> None:
        """Replace *old* with *new* in *path*, once."""
        text = path.read_text()
        assert old in text, (path, old)
        path.write_text(text.replace(old, new, 1))

    def play(self) -> int:
        """Run every case and return the exit code."""
        made = self.run("new", "1", "ci", "--from-plan")
        setup = self.record("01-ci.md")
        text = setup.read_text() if setup.is_file() else ""
        self.expect(
            "A setup row gets a short, approved record without the five-part registration",
            made.returncode == 0 and "Kind: setup" in text and "### Investigation" not in text,
        )

        refused = self.run("done", "1")
        self.expect(
            "`done` refuses while the Result holds no output",
            refused.returncode == 1 and "no fenced code block" in refused.stdout,
        )

        refused = self.run("accept", "1", "--by", "A. Person")
        self.expect("`accept` refuses a setup record", refused.returncode == 1)

        self.edit(
            setup,
            "## Result\n",
            "## Result\n\n```\n$ python3 tools/local_ci.py\nall checks passed\n```\n",
        )
        closed = self.run("done", "1")
        status = self.run("status")
        self.expect(
            "`done` closes the record once the output is in the Result",
            closed.returncode == 0 and "closed" in status.stdout and "(setup)" in status.stdout,
        )

        sys.path.insert(0, str(self.root / "tools"))
        import step_record

        before = step_record.StepRecord.read(setup)
        forged = step_record.StepRecord(
            "01-ci.md", before.text.replace(before.head, before.head.replace("Done: ", "Done: x "))
        )
        self.expect(
            "An agent's edit of the Done line is refused by the rule that the guard applies",
            step_record.agent_change(before, forged, self.root) is not None,
        )

        made = self.run("new", "2", "compare", "--from-plan")
        explore = self.record("02-compare.md")
        checked = self.run("check")
        self.expect(
            "An exploratory row's record carries its kind, is locked, and passes check",
            made.returncode == 0
            and "Kind: exploratory" in explore.read_text()
            and checked.returncode == 0,
        )

        self.edit(explore, "Kind: exploratory", "Kind: setup")
        checked = self.run("check")
        self.expect(
            "Changing the kind of an approved record breaks its lock",
            checked.returncode == 1 and "registration differs" in checked.stderr,
        )
        self.edit(explore, "Kind: setup", "Kind: exploratory")

        plan_file = self.root / "docs" / "plan" / "PLAN.md"
        self.edit(plan_file, "| 1 | CI runs the CI-safe subset |", "| 1 | CI runs every test |")
        checked = self.run("check")
        self.expect(
            "Changing the setup row in the plan breaks the lock of its record",
            checked.returncode == 1 and "01-ci.md: it was locked by row 1" in checked.stderr,
        )
        self.edit(plan_file, "| 1 | CI runs every test |", "| 1 | CI runs the CI-safe subset |")
        self.edit(plan_file, "| open | — | — |", "| closed | — | — |")
        checked = self.run("check")
        self.expect("Changing the status of the setup row keeps the lock", checked.returncode == 0)

        self.edit(explore, "## Result\n", "## Result\n\nA: 0.8 K, B: 1.4 K.\n")
        import report as report_tool

        text = report_tool.RunReport(self.root).render()
        print("    " + "\n    ".join(text.split("## Assumptions")[0].strip().splitlines()))
        self.expect(
            "The report lists the setup row apart and counts only result rows",
            "1 setup row(s)" in text
            and "1 of them are done: step 01" in text
            and "The plan holds 2 result rows" in text
            and "### Step 01" not in text,
        )

        plan_file.write_text(plan(first_kind="chore"))
        import plan_steps

        table = plan_steps.StepsTable.load(self.root)
        self.expect(
            "A Kind cell outside the three kinds is a problem of the plan",
            any("the kind 'chore'" in p for p in table.problems),
        )

        old = self.root.parent / "old-plan"
        shutil.copytree(self.root / "tools", old / "tools")
        (old / "docs" / "plan").mkdir(parents=True)
        (old / "docs" / "plan" / "PLAN.md").write_text(plan(kind_column=False))
        self.root = old
        made = self.run("new", "2", "compare", "--from-plan")
        text = self.record("02-compare.md").read_text()
        self.expect(
            "A plan without the Kind column creates the same record as before, with no Kind line",
            made.returncode == 0 and "Kind:" not in text and self.run("check").returncode == 0,
        )

        print(f"{len(self.failures)} case(s) did not hold.")
        for case in self.failures:
            print(f"  - {case}")
        return 1 if self.failures else 0


def main() -> int:
    keep = "--keep" in sys.argv
    folder = Path(tempfile.mkdtemp(prefix="step-kinds-"))
    try:
        return Scenario.create(folder / "project").play()
    finally:
        if keep:
            print(f"kept {folder}")
        else:
            shutil.rmtree(folder)


if __name__ == "__main__":
    raise SystemExit(main())
