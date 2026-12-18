#!/usr/bin/env python3
"""Show that the new tests fail when one protection of the tree map is removed.

Each mutation copies ``template/tools`` and ``template/tests/test_tools.py`` into a scratch
folder, removes one protection from one tool, and runs the plan map and step record tests
there. A mutation that leaves every test passing would mean that the tests cannot see that
defect (``working-method.md`` 4.6).

Usage, from the root of the repository, with pytest available::

    uvx --with pytest python diagnostics/plan-map-tree/mutations.py \\
        | tee diagnostics/plan-map-tree/mutations.txt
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
    """One protection removed from a copy of one tool."""

    name: str
    file: str
    old: str
    new: str

    def run(self) -> bool:
        """Apply the mutation in a scratch copy and return whether a test caught it."""
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            shutil.copytree(TEMPLATE / "tools", root / "tools")
            (root / "tests").mkdir()
            shutil.copy(TEMPLATE / "tests" / "test_tools.py", root / "tests")
            tool = root / "tools" / self.file
            text = tool.read_text()
            if self.old not in text:
                print(f"{self.name}: the text to mutate was not found")
                return False
            tool.write_text(text.replace(self.old, self.new, 1))
            done = subprocess.run(
                [
                    sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-W",
                    "ignore", "-k", "plan_map or step_record or colour_a_row_alike",
                    str(root / "tests" / "test_tools.py"),
                ],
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
        "a large plan is not folded",
        "plan_map.py",
        "self.folded = len(overview.rows) > FOLD_ABOVE",
        "self.folded = False",
    ),
    Mutation(
        "a folded part drops its rows from the page",
        "plan_map.py",
        "            for number in sorted(part.rows):\n                row = plan.rows[number]",
        "            for number in sorted(part.rows)[: 0 if len(plan.rows) > FOLD_ABOVE else None]:"
        "\n                row = plan.rows[number]",
    ),
    Mutation(
        "the counts of a part miss a state",
        "plan_map.py",
        '    ("dropped", ("dropped",), "drop"),\n',
        "",
    ),
    Mutation(
        "an accepted 'no' does not make a dead end",
        "plan_steps.py",
        'if self.record.state == "closed" and self.record.reaches_goal == "no":',
        "if False:",
    ),
    Mutation(
        "a dead end is shown before the user accepts it",
        "plan_steps.py",
        'if self.record.state == "closed" and self.record.reaches_goal == "no":',
        'if self.record.reaches_goal == "no":',
    ),
    Mutation(
        "a later amendment does not change the answer",
        "step_record.py",
        "text = f\"{self.section('Analysis')}\\n{self.section('Amendments')}\"",
        "text = self.section('Analysis')",
    ),
    Mutation(
        "a restart of an open row is drawn",
        "plan_map.py",
        'elif self.rows[old].status not in ("closed", "dropped"):',
        "elif False:",
    ),
    Mutation(
        "a step that waits for a dead end is not named",
        "plan_map.py",
        'if self.rows[dead].state != "dead end":',
        "if True:",
    ),
    Mutation(
        "accept does not note a record without the end-goal line",
        "step_record.py",
        "    if not record.reaches_goal:\n        print(",
        "    if False:\n        print(",
    ),
]


if __name__ == "__main__":
    caught = sum(mutation.run() for mutation in MUTATIONS)
    print(f"{caught} of {len(MUTATIONS)} mutations caught")
    sys.exit(0 if caught == len(MUTATIONS) else 1)
