"""Check that a plan row numbered 0 works with the tools on main.

The script generates a project from a clone of the template, adds a row 0 to its plan, and
runs the step record tool, the research map and the session start hook against it. It runs
under the system Python and needs `uvx` for Copier.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROW_ZERO = (
    "| 0 | Retire superseded documents and remove tracked files that nothing reads "
    "| `git grep` finds no reference to a removed path | standard | none | none | open | — | — |\n"
)
ANSWERS = {
    "project_name": "Verify Me",
    "end_goal": "State X is reached at a cost below Y on system Z.",
    "author_name": "A. Author",
    "author_email": "a@example.org",
}


class RowZeroCheck:
    """Generate a project, add row 0 to its plan, and run each tool on it."""

    def __init__(self, template: Path, work: Path) -> None:
        self.template = template
        self.project = work / "project"

    def run(
        self, *args: str, cwd: Path | None = None, stdin: str = ""
    ) -> subprocess.CompletedProcess[str]:
        """Run one command in the project and print its exit code and output."""
        result = subprocess.run(
            args, cwd=cwd or self.project, input=stdin, capture_output=True, text=True
        )
        print(f"$ {' '.join(args)}\nexit {result.returncode}\n{result.stdout}{result.stderr}")
        return result

    def generate(self) -> None:
        """Generate a project with the default answers from the template's HEAD."""
        answers = [item for key, value in ANSWERS.items() for item in ("-d", f"{key}={value}")]
        self.run(
            "uvx",
            "copier",
            "copy",
            "--defaults",
            "--vcs-ref",
            "HEAD",
            *answers,
            str(self.template),
            str(self.project),
            cwd=self.template,
        )
        self.run("git", "init", "-q")

    def add_row_zero(self) -> None:
        """Insert row 0 above row 1 of the plan's Steps table."""
        plan = self.project / "docs" / "plan" / "PLAN.md"
        lines = plan.read_text().splitlines(keepends=True)
        first = next(i for i, line in enumerate(lines) if line.startswith("| 1 |"))
        lines.insert(first, ROW_ZERO)
        plan.write_text("".join(lines))

    def check(self) -> list[str]:
        """Run the tools and return the failures."""
        failures = []
        new = self.run(
            sys.executable,
            "tools/step_record.py",
            "new",
            "0",
            "reorganise",
            "--title",
            "Retire superseded documents",
        )
        record = self.project / "docs" / "plan" / "steps" / "00-reorganise.md"
        if new.returncode != 0 or not record.exists():
            failures.append("step_record.py new 0 did not write 00-reorganise.md")
        if "0" not in self.run(sys.executable, "tools/step_record.py", "status").stdout:
            failures.append("step_record.py status does not list row 0")
        self.run(sys.executable, "tools/step_record.py", "check")
        self.run(sys.executable, "tools/notebook.py", "build")
        page = (self.project / "docs" / "notebook" / "index.html").read_text()
        if '"step-0"' not in page:
            failures.append("the research map has no node for row 0")
        start = self.run(sys.executable, ".claude/hooks/session_start.py", stdin="{}")
        if start.returncode != 0:
            failures.append("the session start hook failed")
        return failures


def main() -> int:
    """Run the check on the template and the work folder given as arguments."""
    template, work = Path(sys.argv[1]), Path(sys.argv[2])
    check = RowZeroCheck(template, work)
    check.generate()
    check.add_row_zero()
    failures = check.check()
    print("FAILURES:" if failures else "ALL PASSED", *failures, sep="\n")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
