"""Build the research map for sample projects with runs, and check what it shows.

Writes each sample repository to out/<name> (untracked) and prints, for each one, the exit
code of every command, the nodes of the page and whether the page script parses under node.
The samples are invented: no number in them was measured.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent.parent / "template" / "tools"
OUT = HERE / "out"
HEAD = (
    "# Global plan\n\nStatus: draft\n\n## Steps\n\n"
    "| # | Step | Done when | Tier | Tests | Resource | Status | Branch / PR | Blocked by |\n"
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
)
SMALL_STEPS = (
    ("Make the automatic checks catch a broken change", "closed", "—"),
    ("Build the smallest working version", "in progress", "1"),
    ("Compare the method with the baseline on every size", "open", "2"),
)
PURPOSES = (
    "Time the baseline on three sizes",
    "Repeat the timing with a second random seed",
    "Process the raw input into the common format",
)


class Sample:
    """One sample repository, with the commands that fill its record of runs."""

    def __init__(self, name: str, steps: tuple[tuple[str, str, str], ...]) -> None:
        self.root = OUT / name
        shutil.rmtree(self.root, ignore_errors=True)
        (self.root / "docs" / "plan" / "steps").mkdir(parents=True)
        (self.root / "memory").mkdir()
        (self.root / "CLAUDE.md").write_text(
            "## The end goal\n\n> The new method gives the same answer as the baseline in less time.\n"
        )
        rows = "".join(
            f"| {i} | {step} | `pytest` passes | standard | unit | none | {status} | — | {after} |\n"
            for i, (step, status, after) in enumerate(steps, start=1)
        )
        (self.root / "docs" / "plan" / "PLAN.md").write_text(HEAD + rows)

    def tool(self, name: str, *args: str) -> subprocess.CompletedProcess[str]:
        """Run one tool of the template in this repository."""
        command = [sys.executable, str(TOOLS / name), "--root", str(self.root), *args]
        return subprocess.run(command, capture_output=True, text=True, check=False)

    def runs(self, *args: str) -> None:
        """Change the record of runs, and stop when the tool refuses."""
        done = self.tool("runs.py", *args)
        if done.returncode:
            raise SystemExit(f"runs.py {' '.join(args)} failed: {done.stderr}")

    def report(self) -> None:
        """Build the map and print what it holds."""
        built = self.tool("notebook.py", "build")
        print(f"{self.root.name}: build exit {built.returncode}; {self._short(built.stdout)}")
        print(f"  {self.tool('runs.py', 'list').stdout.splitlines()[-1]}")
        print(f"  map check exit {self.tool('notebook.py', 'check').returncode}")
        page = (self.root / "docs" / "notebook" / "index.html").read_text()
        data = re.findall(r'<script id="data" type="application/json">(.*?)</script>', page)[0]
        kinds = [node["kind"] for node in json.loads(data).values()]
        print("  nodes: " + ", ".join(f"{kinds.count(k)} {k}" for k in sorted(set(kinds))))
        size = re.search(r'width="(\d+)" height="(\d+)" role="img"', page)
        print(f"  map size: {size.group(1)} by {size.group(2)} pixels" if size else "  no map")
        print(f"  page script: {self._script(page)}")

    def _short(self, text: str) -> str:
        return text.strip().replace(str(OUT), "out")

    def _script(self, page: str) -> str:
        if shutil.which("node") is None:
            return "not-verified (no node)"
        path = self.root / "page.js"
        path.write_text(re.findall(r"<script>(.*?)</script>", page, flags=re.DOTALL)[-1])
        done = subprocess.run(["node", "--check", str(path)], capture_output=True, check=False)
        return "parses" if done.returncode == 0 else "FAILS"


def small() -> None:
    """Three steps with one run in each state."""
    sample = Sample("small", SMALL_STEPS)
    here = ("--where", "this computer")
    sample.runs("plan", PURPOSES[2], "--step", "2", *here, "--cost", "20-30 minutes")
    sample.runs("plan", PURPOSES[0], "--step", "2", *here, "--cost", "1 hour")
    sample.runs("plan", PURPOSES[1], "--step", "2", *here, "--cost", "1 hour")
    sample.runs("plan", "Check one very large input", "--step", "2", *here, "--cost", "2 hours")
    sample.runs(
        "plan", "Run the method on every size", "--step", "3",
        "--where", "the cluster", "--cost", "4-6 GPU-hours",
    )  # fmt: skip
    finish = ("--evidence", "not-verified", "--cost")
    sample.runs("start", "R1")
    sample.runs("finish", "R1", "--outcome", "done", *finish, "25 minutes", "--result", "All 40 files were read.")
    sample.runs("start", "R2")
    sample.runs("finish", "R2", "--outcome", "failed", *finish, "10 minutes", "--result", "It ran out of memory on the largest size.")
    sample.runs("start", "R3", "--by", "a second agent")
    sample.runs("drop", "R4", "--reason", "The failure of R2 already answers it.")
    sample.report()


def large() -> None:
    """Twelve steps in two lines of work, with thirty runs."""
    steps = [("Make the automatic checks catch a broken change", "closed", "—")]
    for number in range(2, 12):
        after = "1" if number in (2, 3) else str(number - 2)
        status = "closed" if number < 5 else "in progress" if number == 5 else "open"
        steps.append((f"Step {number} of one of the two lines of work", status, after))
    steps.append(("Bring the two lines together and compare them", "open", "10, 11"))
    sample = Sample("large", tuple(steps))
    for index in range(30):
        step = 2 + index % 11
        purpose = f"{PURPOSES[index % 3]}, part {index // 3 + 1}"
        sample.runs("plan", purpose, "--step", str(step), "--where", "the cluster", "--cost", "2-3 hours")
        if step < 5:
            sample.runs("start", f"R{index + 1}", "--by", "a job")
            sample.runs("finish", f"R{index + 1}", "--outcome", "done", "--cost", "2 hours",
                        "--result", "The run finished.", "--evidence", "not-verified")  # fmt: skip
        elif step == 5:
            sample.runs("start", f"R{index + 1}", "--by", "a job")
    sample.report()


def main() -> int:
    """Build every sample."""
    OUT.mkdir(exist_ok=True)
    small()
    large()
    quiet = Sample("no-runs", SMALL_STEPS)
    quiet.report()
    return 0


if __name__ == "__main__":
    sys.exit(main())
