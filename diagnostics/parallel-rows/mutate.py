#!/usr/bin/env python3
"""Show that each failure-path test of parallel rows fails when its check is removed.

For each mutation, the script copies ``template/`` into a scratch folder, removes one check
from the copy, and runs the tests that should catch the change. A mutation that no test
catches would mean that a check has no test that can fail.

Usage: ``uvx --with pytest python diagnostics/parallel-rows/mutate.py template <scratch>``
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Mutation:
    """One check removed from one file, and the tests that must then fail."""

    name: str
    path: str
    old: str
    new: str
    tests: str

    def run(self, template: Path, scratch: Path) -> tuple[int, list[str]]:
        """Return the exit code of the selected tests on a mutated copy, and those that failed."""
        copy = scratch / self.name.replace(" ", "-")
        if copy.exists():
            shutil.rmtree(copy)
        shutil.copytree(template, copy, ignore=shutil.ignore_patterns("__pycache__"))
        target = copy / self.path
        text = target.read_text()
        if text.count(self.old) != 1:
            raise ValueError(f"{self.name}: the text to remove is not found once in {self.path}")
        target.write_text(text.replace(self.old, self.new))
        done = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-W",
                "ignore",
                "-p",
                "no:cacheprovider",
                str(copy / "tests" / "test_tools.py"),
                str(copy / "tests" / "test_hooks.py"),
                "-k",
                self.tests,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        failed = [
            line.split("::")[1].split(" ")[0]
            for line in done.stdout.splitlines()
            if line.startswith("FAILED")
        ]
        return done.returncode, failed


RECORD = "tools/step_record.py"
MUTATIONS = (
    Mutation(
        "no readiness",
        RECORD,
        "for blocker in row.waits_for(rows):",
        "for blocker in []:",
        "not_ready or contradicted_result",
    ),
    Mutation(
        "no overlap",
        RECORD,
        '            if shared:\n                found.append(\n                    f"row {number}',
        '            if False:\n                found.append(\n                    f"row {number}',
        "overlap_a_row_in_work or another_worktree",
    ),
    Mutation("no cap", RECORD, "if len(others) >= self.cap:", "if False:", "past_the_cap"),
    Mutation(
        "check ignores parallel limits",
        RECORD,
        "        running = [r for r, _ in self.records.running()]\n",
        "        running = []\n",
        "check_refuses_rows or two_rows_in_work",
    ),
    Mutation(
        "column ignored",
        RECORD,
        "return self.table is not None and self.table.touches_column",
        "return self.table is not None",
        "without_touches",
    ),
    Mutation(
        "worktrees ignored",
        RECORD,
        "places += [(str(path), StepRecords(path).all()) for path in self.worktrees()]",
        "pass",
        "another_worktree",
    ),
    Mutation(
        "waiting verdict settles",
        "tools/plan_steps.py",
        'return record.state == "awaiting acceptance" and record.verdict == "confirmed"',
        'return record.state == "awaiting acceptance"',
        "contradicted_result",
    ),
)


def main() -> int:
    template, scratch = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    uncaught = []
    for mutation in MUTATIONS:
        code, failed = mutation.run(template, scratch)
        print(f"{mutation.name}: exit {code}, {len(failed)} test(s) failed")
        for test in failed:
            print(f"    fails: {test}")
        if not failed:
            uncaught.append(mutation.name)
    print(f"{len(MUTATIONS) - len(uncaught)} of {len(MUTATIONS)} mutations were caught.")
    return 1 if uncaught else 0


if __name__ == "__main__":
    raise SystemExit(main())
