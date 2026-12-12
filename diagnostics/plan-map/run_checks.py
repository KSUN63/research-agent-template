#!/usr/bin/env python3
"""Exercise ``template/tools/plan_map.py`` on sample plans before it is relied on.

Each case writes a small repository into ``out/<case>/``, runs the tool on it and records
the exit code and the reasons. The ``sample`` case is a twelve-row plan in four parts whose
page is kept for a look in a browser. The script of each built page is parsed with
``node --check`` when ``node`` is on PATH.

Usage: ``python3 diagnostics/plan-map/run_checks.py | tee diagnostics/plan-map/output.txt``
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent.parent / "template" / "tools"
OUT = HERE / "out"
HEADER = (
    "| # | Step | Done when | Tier | Tests | Resource | Status | Branch / PR | Blocked by |\n"
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
)
GOAL = "## The end goal\n\n> Rank the candidates of set A by a method that beats the baseline.\n"


def row(number: str, step: str, status: str = "open", blocked: str = "—") -> str:
    """Return one row of the Steps table."""
    return f"| {number} | {step} | `pytest` passes | standard | unit | none | {status} | — | {blocked} |\n"


def plan(steps: str, overview: str, decisions: str = "") -> str:
    """Return a plan with the given Steps rows and Overview rows."""
    return (
        "# Global plan\n\nStatus: draft\nApproved by: —\n\n## Overview\n\n"
        "| Part | What it settles | Rows |\n| --- | --- | --- |\n"
        f"{overview}\n## End goal and its test\n\nRows 3 and 4 decide the goal.\n\n"
        f"## Steps\n\n{HEADER}{steps}\n## Open decisions\n\n"
        "| Decision | Blocks step | Needed by | Answer |\n| --- | --- | --- | --- |\n"
        f"{decisions}\n## Registrations\n\n### Row 1 — tests\n\n#### Investigation\n\nx\n"
    )


GOOD_STEPS = row("1", "CI fails on a broken commit", "closed") + row("2", "One unit runs", "in progress", "1")
GOOD_OVERVIEW = "| Skeleton | CI and one unit | 1, 2 |\n"

SAMPLE_STEPS = "".join(
    row(str(n), step, status, blocked)
    for n, step, status, blocked in [
        ("1", "CI runs the CI-safe subset and fails on a broken commit", "closed", "—"),
        ("2", "One input runs from the loader to a ledger row, the rest stubbed", "closed", "1"),
        ("3", "The loader reads every input format of set A and refuses a malformed file", "in progress", "2"),
        ("4", "The baseline method scores set A and its numbers match the published table", "open", "3"),
        ("5", "The new method scores set A with the same inputs and outputs as the baseline", "open", "3"),
        ("6", "The two methods are compared on the held-out split with an interval", "open", "4, 5"),
        ("7", "A sensitivity check repeats the comparison under three seeds", "open", "6"),
        ("8", "The candidates of set A are ranked by the better method", "open", "6"),
        ("9", "The ranking is checked against the cases that experts labelled", "open", "8"),
        ("10", "An exploratory second representation of the inputs", "dropped", "2"),
        ("11", "The report states the comparison and the ranking with their denominators", "open", "7, 9"),
        ("12", "The pipeline runs end to end on a clean clone", "open", "11"),
    ]
)
SAMPLE_OVERVIEW = (
    "| Working skeleton | A broken commit fails CI, and one input runs to a ledger row | 1, 2, 10 |\n"
    "| A trustworthy baseline | The baseline reproduces its published numbers on set A | 3, 4 |\n"
    "| The method beats the baseline | The new method's advantage holds on held-out data and across seeds | 5-7 |\n"
    "| A ranking the user can act on | The ranking agrees with expert labels and is reported with its limits | 8, 9, 11, 12 |\n"
)
SAMPLE_DECISIONS = (
    "| Which held-out split is used | 6 | before row 6 | — |\n"
    "| Whether expert labels may be shared outside the group | 9 | before row 9 | — |\n"
    "| Which baseline is used | 4 | before row 4 | the published one |\n"
)
RECORD = """# Step 1: CI

Status: approved 2026-12-01
Approved by: t
Registered: abc
Plan reviewed by: —

## Registration

### Expected outcome

CI goes red then green.

## Result

Red, then green.

## Analysis

Verdict: {verdict}

As expected.

## Consequence for the plan

None.

## Amendments
"""


@dataclass
class Case:
    """One sample repository and the outcome that the tool must give on it."""

    name: str
    plan: str
    expect_ok: bool
    expect_text: str = ""
    goal: str = GOAL
    records: tuple[tuple[str, str], ...] = ()

    def write(self) -> Path:
        """Write the repository and return its folder."""
        root = OUT / self.name
        shutil.rmtree(root, ignore_errors=True)
        (root / "docs" / "plan" / "steps").mkdir(parents=True)
        (root / "CLAUDE.md").write_text(self.goal)
        (root / "docs" / "plan" / "PLAN.md").write_text(self.plan)
        for file_name, verdict in self.records:
            (root / "docs" / "plan" / "steps" / file_name).write_text(RECORD.format(verdict=verdict))
        return root


CASES = [
    Case("good", plan(GOOD_STEPS, GOOD_OVERVIEW), True),
    Case(
        "sample",
        plan(SAMPLE_STEPS, SAMPLE_OVERVIEW, SAMPLE_DECISIONS),
        True,
        records=(("01-ci.md", "confirmed"), ("02-one-unit.md", "contradicted")),
    ),
    Case(
        "row-in-no-part",
        plan(GOOD_STEPS + row("3", "A third step"), GOOD_OVERVIEW),
        False,
        "row 3 is in no part",
    ),
    Case(
        "row-in-two-parts",
        plan(GOOD_STEPS, GOOD_OVERVIEW + "| Other | x | 2 |\n"),
        False,
        "row 2 is in both",
    ),
    Case("part-names-missing-row", plan(GOOD_STEPS, "| Skeleton | x | 1, 2, 7 |\n"), False, "names row 7"),
    Case("bad-row-list", plan(GOOD_STEPS, "| Skeleton | x | one and two |\n"), False, "list of"),
    Case("short-row", plan(GOOD_STEPS + "| 3 | Too few cells | x |\n", GOOD_OVERVIEW), False, "3 cells"),
    Case("letter-row", plan(GOOD_STEPS + row("3a", "A sub-step"), GOOD_OVERVIEW), False, "'3a'"),
    Case("duplicate-row", plan(GOOD_STEPS + row("2", "Again"), GOOD_OVERVIEW), False, "more than once"),
    Case("unknown-status", plan(row("1", "a", "done") + row("2", "b"), GOOD_OVERVIEW), False, "'done'"),
    Case("missing-blocker", plan(row("1", "a") + row("2", "b", blocked="9"), GOOD_OVERVIEW), False, "row 9"),
    Case(
        "blank-line-in-table",
        plan(GOOD_STEPS + "\n" + row("3", "After a blank line"), GOOD_OVERVIEW),
        False,
        "row 3 is in no part",
    ),
    Case("no-overview", plan(GOOD_STEPS, "").replace("## Overview", "## Summary"), False, "no '## Overview'"),
    Case("no-goal", plan(GOOD_STEPS, GOOD_OVERVIEW), False, "no end goal", goal="# Project\n"),
    Case(
        "two-records",
        plan(GOOD_STEPS, GOOD_OVERVIEW),
        False,
        "two step records",
        records=(("01-ci.md", "confirmed"), ("01-ci-again.md", "contradicted")),
    ),
    Case(
        "record-without-row",
        plan(GOOD_STEPS, GOOD_OVERVIEW),
        False,
        "which Steps does not have",
        records=(("05-old.md", "confirmed"),),
    ),
]


def run_case(case: Case) -> bool:
    """Run ``check`` and ``build`` on *case*, print what they said, and return whether both met the expectation."""
    root = case.write()
    page = root / "docs" / "notebook" / "plan.html"
    page.parent.mkdir(parents=True)
    page.write_text("stale page")
    results = []
    for command in ("check", "build"):
        done = subprocess.run(
            [sys.executable, str(TOOLS / "plan_map.py"), "--root", str(root), command],
            capture_output=True,
            text=True,
            check=False,
        )
        ok = (done.returncode == 0) == case.expect_ok and case.expect_text in done.stderr
        results.append(ok)
        print(f"$ plan_map.py {command}  [{case.name}]  exit {done.returncode}  {'as expected' if ok else 'UNEXPECTED'}")
        for line in (done.stdout + done.stderr).strip().splitlines():
            print(f"    {line}")
    if case.expect_ok:
        results.append(_page_ok(page))
    else:
        gone = not page.exists()
        print(f"    stale page deleted: {gone}")
        results.append(gone)
    return all(results)


def _page_ok(page: Path) -> bool:
    text = page.read_text()
    rows = len(re.findall(r'data-id="row-\d+"', text))
    print(f"    page: {len(text)} bytes, {rows} row nodes")
    if shutil.which("node") is None:
        print("    node --check: not run, node is not on PATH")
        return True
    script = text.rsplit("<script>", 1)[1].split("</script>", 1)[0]
    tmp = page.with_suffix(".js")
    tmp.write_text(script)
    done = subprocess.run(["node", "--check", str(tmp)], capture_output=True, text=True, check=False)
    print(f"    node --check: exit {done.returncode} {done.stderr.strip()}")
    return done.returncode == 0


def main() -> int:
    """Run every case and print a summary line."""
    OUT.mkdir(exist_ok=True)
    passed = sum(run_case(case) for case in CASES)
    print(f"\n{passed} of {len(CASES)} cases behaved as expected.")
    return 0 if passed == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
