#!/usr/bin/env python3
"""Show that the plan map tests fail when a protection of ``plan_map.py`` is removed.

Each mutation copies ``template/tools`` and ``template/tests/test_tools.py`` into a scratch
folder, removes one protection from the copy of ``plan_map.py``, and runs the plan map tests
there. A mutation that leaves every test passing would mean that the tests cannot see that
defect (``working-method.md`` 4.6).

Usage: ``python3 diagnostics/plan-map/mutations.py | tee diagnostics/plan-map/mutations.txt``
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent.parent / "template"


@dataclass
class Mutation:
    """One protection removed from a copy of the tool."""

    name: str
    old: str
    new: str

    def run(self) -> bool:
        """Apply the mutation in a scratch copy and return whether a test caught it."""
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            shutil.copytree(TEMPLATE / "tools", root / "tools")
            (root / "tests").mkdir()
            shutil.copy(TEMPLATE / "tests" / "test_tools.py", root / "tests")
            tool = root / "tools" / "plan_map.py"
            text = tool.read_text()
            if self.old not in text:
                print(f"{self.name}: the text to mutate was not found")
                return False
            tool.write_text(text.replace(self.old, self.new, 1))
            done = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-W", "ignore",
                 "-k", "plan_map", str(root / "tests" / "test_tools.py")],
                capture_output=True,
                text=True,
                check=False,
                cwd=root,
            )
            summary = done.stdout.strip().splitlines()[-1] if done.stdout.strip() else done.stderr
            print(f"{self.name}: {summary}")
            return done.returncode != 0


MUTATIONS = [
    Mutation(
        "a row in no part is left out silently",
        "        for number in sorted(set(self.rows) - set(owner)):",
        "        for number in []:",
    ),
    Mutation(
        "a row with the wrong number of cells is skipped silently",
        "                problems.append(\n                    f\"{PLAN} line {number}: a row of",
        "                (lambda *_: None)(\n                    f\"{PLAN} line {number}: a row of",
    ),
    Mutation(
        "an unknown status is shown as it is",
        "            if status not in STATUSES:",
        "            if False:",
    ),
    Mutation(
        "an earlier page is kept when the plan cannot be drawn",
        "            out.unlink()",
        "            pass",
    ),
]


def main() -> int:
    """Run every mutation and print how many the tests caught."""
    caught = sum(m.run() for m in MUTATIONS)
    print(f"\nThe tests caught {caught} of {len(MUTATIONS)} mutations.")
    return 0 if caught == len(MUTATIONS) else 1


if __name__ == "__main__":
    sys.exit(main())
