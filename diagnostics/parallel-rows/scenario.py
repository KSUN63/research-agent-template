#!/usr/bin/env python3
"""Drive the step tools of the template through rows that run in parallel, without an agent.

The scenario copies ``template/tools/`` into a temporary git repository and writes an
approved plan of seven rows: two setup rows, three exploratory rows, one reportable row
that compares two of them, and one exploratory row whose folder lies inside another's. It
then runs the commands that a lead session and a person would run, with each parallel row
in a worktree of its own. Each case states what it expects, and the script prints every
command with its output and whether the case held. It exits with 1 when a case did not hold.

Usage: ``python3 diagnostics/parallel-rows/scenario.py [--keep]``
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2] / "template"
STEPS = Path("docs/plan/steps")

REGISTRATION = """
#### Investigation

The estimate runs on the fixed table of ten molecules.

#### Assumptions

- The table holds ten molecules with measured values; false if fewer than ten load.

#### Expected outcome

The mean absolute error is below 5 kelvin.

#### What each outcome will mean

| Outcome | What it means | Consequence for the plan |
| --- | --- | --- |
| As expected | The estimate is usable | Row 5 compares it |
| Contrary to the expectation | The estimate is not usable | Row 5 waits |
| Undecided | The difference is within noise | Row 5 compares both |

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | 10 minutes of processor time | The bound is reached |
"""

ROWS = (
    # number, step, kind, touches, blocked by
    (1, "CI runs the CI-safe subset", "setup", "`.github`", "—"),
    (2, "The table of ten molecules is imported", "setup", "`data/molecules`", "—"),
    (3, "Estimate A is measured on the table", "exploratory", "`src/estimate_a`", "1, 2"),
    (4, "Estimate B is measured on the table", "exploratory", "`src/estimate_b`", "1, 2"),
    (5, "The two estimates are compared", "reportable", "`src/compare`", "3, 4"),
    (6, "Estimate A gets a tuned setting", "exploratory", "`src/estimate_a/tuning`", "1, 2"),
    (7, "Estimate C is measured on the table", "exploratory", "`src/estimate_c`", "1, 2"),
)


def plan(touches: bool = True) -> str:
    """Return an approved plan of seven rows, with or without the Touches column."""
    head = "| # | Step | Done when | Kind | Tier | Resource | Status | Branch / PR | "
    head += "Touches | Blocked by |" if touches else "Blocked by |"
    lines = [head, "|" + " --- |" * head.count(" | ")]
    for number, step, kind, folders, blocked in ROWS:
        tier = "—" if kind == "setup" else "standard"
        cell = f"{folders} | " if touches else ""
        lines.append(
            f"| {number} | {step} | `python3 -m pytest` passes | {kind} | {tier} | 10 minutes "
            f"| open | — | {cell}{blocked} |"
        )
    registrations = "".join(
        f"\n### Row {number} — {step}\n{REGISTRATION}"
        for number, step, kind, _, _ in ROWS
        if kind != "setup"
    )
    return (
        "# Global plan\n\nStatus: approved\nApproved by: A. Person, 2026-12-21\n\n## Steps\n\n"
        + "\n".join(lines)
        + "\n\n## Registrations\n"
        + registrations
    )


@dataclass
class Scenario:
    """A temporary repository, the commands run in it, and the cases that held or did not."""

    root: Path
    failures: list[str] = field(default_factory=list)

    @classmethod
    def create(cls, folder: Path) -> Scenario:
        """Copy the tools into a new repository in *folder*, and write the plan and the cap."""
        shutil.copytree(TEMPLATE / "tools", folder / "tools")
        (folder / STEPS).mkdir(parents=True)
        (folder / "docs" / "plan" / "PLAN.md").write_text(plan())
        (folder / "docs" / "plan" / "README.md").write_text(
            "# Plan\n\n## Budget\n\nLimit: 2 hours of processor time\n\nRows in work at once: 2\n"
        )
        scenario = cls(folder)
        scenario.git("init", "-q", "-b", "main")
        return scenario

    def git(self, *args: str, where: Path | None = None) -> None:
        """Run git in *where*, or in the main checkout."""
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
            cwd=where or self.root,
            check=True,
            capture_output=True,
        )

    def run(self, *args: str, where: Path | None = None) -> subprocess.CompletedProcess[str]:
        """Run ``tools/step_record.py`` or another tool, and print the command and output."""
        tool = args[0] if args[0].endswith(".py") else "step_record.py"
        rest = args[1:] if args[0].endswith(".py") else args
        place = where or self.root
        done = subprocess.run(
            [sys.executable, f"tools/{tool}", *rest],
            cwd=place,
            capture_output=True,
            text=True,
            check=False,
        )
        label = "" if place == self.root else f"[{place.name}] "
        print(f"{label}$ python3 tools/{tool} {' '.join(rest)}  -> exit {done.returncode}")
        for line in (done.stdout + done.stderr).strip().splitlines():
            line = line.replace(str(self.root.parent.resolve()), "<tmp>")
            print(f"    {line.replace(str(self.root.parent), '<tmp>')}")
        return done

    def expect(self, case: str, held: bool) -> None:
        """Print whether *case* held, and remember it when it did not."""
        print(f"{'HELD' if held else 'FAILED'}: {case}\n")
        if not held:
            self.failures.append(case)

    def conclude(self, where: Path, name: str, verdict: str) -> None:
        """Write a result, a verdict and a consequence into one record, as /reevaluate does."""
        path = where / STEPS / name
        text = path.read_text()
        text = text.replace("## Result\n", "## Result\n\nMean absolute error 4.1 K.\n", 1)
        text = text.replace("Verdict: —", f"Verdict: {verdict}", 1)
        text = text.replace(
            "## Consequence for the plan\n", "## Consequence for the plan\n\nNone.\n", 1
        )
        path.write_text(text)

    def close_setup(self, number: int, name: str) -> bool:
        """Start a setup row, put its output in the Result, and close it with ``done``."""
        made = self.run("new", str(number), name, "--from-plan")
        path = self.root / STEPS / f"{number:02d}-{name}.md"
        if made.returncode != 0:
            return False
        output = "## Result\n\n```\n$ python3 -m pytest\n3 passed\n```\n"
        path.write_text(path.read_text().replace("## Result\n", output, 1))
        return self.run("done", str(number)).returncode == 0

    def worktree(self, number: int, name: str) -> Path:
        """Create the worktree and branch of a parallel row, as the lead does."""
        path = self.root.parent / f"row{number}"
        self.git("worktree", "add", "-q", "-b", f"step/{number}-{name}", str(path))
        print(f"$ git worktree add -b step/{number}-{name} <tmp>/row{number}")
        return path

    def play(self) -> int:
        """Run every case and return the exit code."""
        early = self.run("new", "3", "estimate-a", "--from-plan")
        self.expect(
            "An exploratory row does not start while the setup rows it waits for are open",
            early.returncode == 1 and "row 3 waits for row 1" in early.stdout,
        )

        first = self.run("new", "1", "ci", "--from-plan")
        second = self.run("new", "2", "data", "--from-plan")
        self.expect(
            "The two setup rows change different folders, so both are in work at once",
            first.returncode == 0 and second.returncode == 0,
        )
        for number, name in ((1, "ci"), (2, "data")):
            path = self.root / STEPS / f"{number:02d}-{name}.md"
            output = "## Result\n\n```\n$ python3 -m pytest\n3 passed\n```\n"
            path.write_text(path.read_text().replace("## Result\n", output, 1))
        done = [self.run("done", str(n)).returncode for n in (1, 2)]
        self.expect("Each setup row closes with `done`, and no person is asked", done == [0, 0])

        listed = self.run("ready")
        self.expect(
            "`ready` lists rows 3, 4, 6 and 7 as ready, and row 5 as not ready",
            all(f"row {n} (" in listed.stdout for n in (3, 4, 6, 7))
            and "row 5 (" not in listed.stdout,
        )

        self.git("add", "--", "tools", "docs")
        self.git("commit", "-qm", "the approved plan and the closed setup rows")
        row3 = self.worktree(3, "estimate-a")
        a = self.run("new", "3", "estimate-a", "--from-plan", where=row3)
        overlap = self.run("new", "6", "tuning", "--from-plan")
        self.expect(
            "Row 6 is refused from the main checkout, because its folder lies inside row 3's "
            "and row 3 is in work in another worktree",
            a.returncode == 0
            and overlap.returncode == 1
            and "both change src/estimate_a" in overlap.stdout
            and "in the worktree" in overlap.stdout
            and "allows" not in overlap.stdout,
        )
        row4 = self.worktree(4, "estimate-b")
        b = self.run("new", "4", "estimate-b", "--from-plan", where=row4)
        self.expect(
            "The lead starts row 4 in a second worktree beside row 3, because their folders differ",
            b.returncode == 0,
        )
        capped = self.run("new", "7", "estimate-c", "--from-plan")
        self.expect(
            "Row 7 is refused past the cap of two rows in work",
            capped.returncode == 1 and "allows 2 at once" in capped.stdout,
        )
        checks = [self.run("check", where=w).returncode for w in (row3, row4, self.root)]
        self.expect("`check` passes in each worktree and in the main checkout", checks == [0] * 3)

        self.conclude(row3, "03-estimate-a.md", "contradicted")
        self.conclude(row4, "04-estimate-b.md", "confirmed")
        for where, name in ((row3, "03-estimate-a.md"), (row4, "04-estimate-b.md")):
            shutil.copy(where / STEPS / name, self.root / STEPS / name)
        print("(the branches of rows 3 and 4 are merged into the main checkout)\n")

        held = self.run("new", "5", "compare", "--from-plan")
        self.expect(
            "Row 5 waits for row 3's contradicted result, and not for row 4's confirmed one",
            held.returncode == 1
            and "row 5 waits for row 3" in held.stdout
            and "row 5 waits for row 4" not in held.stdout,
        )
        other = self.run("new", "7", "estimate-c", "--from-plan")
        self.expect(
            "Row 7, which does not wait for row 3, starts while row 3 waits to be read",
            other.returncode == 0,
        )

        text = self.run("report.py", "check")
        written = self.run("report.py", "write")
        report = next((self.root / "docs" / "reports").glob("*-run.md")).read_text()
        print("    " + "\n    ".join(report.split("## Assumptions")[0].strip().splitlines()))
        self.expect(
            "The report lists the setup rows apart and names the row that waits for row 3",
            text.returncode == 0
            and written.returncode == 0
            and "2 setup row(s)" in report
            and "Step 03 is contradicted. Row 5 waits until you have read it" in report,
        )

        (self.root / "docs" / "plan" / "PLAN.md").write_text(plan(touches=False))
        (self.root / STEPS / "07-estimate-c.md").unlink()
        old = self.run("new", "6", "tuning", "--from-plan")
        self.expect(
            "The same plan without the Touches column keeps one row at a time",
            old.returncode == 1 and "one step runs at a time" in old.stdout.lower(),
        )

        print(f"{len(self.failures)} case(s) did not hold.")
        for case in self.failures:
            print(f"  - {case}")
        return 1 if self.failures else 0


def main() -> int:
    keep = "--keep" in sys.argv
    folder = Path(tempfile.mkdtemp(prefix="parallel-rows-"))
    try:
        return Scenario.create(folder / "project").play()
    finally:
        if keep:
            print(f"kept {folder}")
        else:
            shutil.rmtree(folder)


if __name__ == "__main__":
    raise SystemExit(main())
