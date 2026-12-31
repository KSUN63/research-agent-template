#!/usr/bin/env python3
"""Show how plan_steps.py reads malformed Steps tables.

Usage: python3 malformed.py <project>

For each case it prints the rows that the pages would show, the rows that the report counts,
the rows marked faulty, the ready rows, and every problem that the reader names.
"""

from __future__ import annotations

import sys
from pathlib import Path

project = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(project / "tools"))
import plan_steps  # noqa: E402

HEAD = "| # | Step | Done when | Kind | Status | Touches | Blocked by |\n| --- | --- | --- | --- | --- | --- | --- |\n"


def table(*lines: str, head: str = HEAD) -> str:
    return "# Global plan\n\nStatus: draft\n\n## Steps\n\n" + head + "\n".join(lines) + "\n"


CASES = {
    "good": table(
        "| 1 | A | `x` | setup | open | `a` | — |",
        "| 2 | B | `x` | setup | open | `b` | 1 |",
    ),
    "missing Blocked by column": table(
        "| 1 | A | `x` | setup | open | `a` |",
        "| 2 | B | `x` | setup | open | `b` |",
        head="| # | Step | Done when | Kind | Status | Touches |\n| --- | --- | --- | --- | --- | --- |\n",
    ),
    "missing Status column": table(
        "| 1 | A | `x` | setup | `a` | — |",
        head="| # | Step | Done when | Kind | Touches | Blocked by |\n| --- | --- | --- | --- | --- | --- |\n",
    ),
    "duplicated row id": table(
        "| 1 | A | `x` | setup | closed | `a` | — |",
        "| 1 | A again | `x` | setup | open | `b` | — |",
        "| 2 | B | `x` | setup | open | `c` | 1 |",
    ),
    "duplicated row id written 01": table(
        "| 1 | A | `x` | setup | closed | `a` | — |",
        "| 01 | A again | `x` | setup | open | `b` | — |",
    ),
    "unescaped pipe in a cell": table(
        "| 1 | A | `grep a | wc -l` prints 3 | setup | open | `a` | — |",
        "| 2 | B | `x` | setup | open | `b` | 1 |",
    ),
    "unescaped pipe, and the last cell left out (same cell count)": table(
        "| 1 | A | `grep a | wc -l` prints 3 | setup | open | `a` |",
        "| 2 | B | `x` | setup | open | `b` | — |",
    ),
    "escaped pipe in a cell": table(
        "| 1 | A | `grep a \\| wc -l` prints 3 | setup | open | `a` | — |",
    ),
    "dependency that does not exist": table(
        "| 1 | A | `x` | setup | open | `a` | 7 |",
        "| 2 | B | `x` | setup | open | `b` | — |",
    ),
    "cycle of two rows": table(
        "| 1 | A | `x` | setup | open | `a` | 2 |",
        "| 2 | B | `x` | setup | open | `b` | 1 |",
        "| 3 | C | `x` | setup | open | `c` | 2 |",
    ),
    "row that waits for itself": table(
        "| 1 | A | `x` | setup | open | `a` | 1 |",
    ),
    "status in other words": table(
        "| 1 | A | `x` | setup | done | `a` | — |",
        "| 2 | B | `x` | setup | In Progress | `b` | — |",
    ),
    "a column 'Status of the review' before Status": table(
        "| 1 | A | `x` | setup | passed | closed | `a` | — |",
        head="| # | Step | Done when | Kind | Status of the review | Status | Touches | Blocked by |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- |\n",
    ),
    "a column 'Step owner' before Step": table(
        "| 1 | agent-7 | Build the table | `x` | setup | open | `a` | — |",
        head="| # | Step owner | Step | Done when | Kind | Status | Touches | Blocked by |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- |\n",
    ),
    "row number 0 and a blank step": table(
        "| 0 |  | `x` | setup | open | `a` | — |",
    ),
    "no separator line": "# Global plan\n\n## Steps\n\n| # | Step | Done when | Kind | Status | Touches | Blocked by |\n| 1 | A | `x` | setup | open | `a` | — |\n",
    "blocked by written as words": table(
        "| 1 | A | `x` | setup | open | `a` | — |",
        "| 2 | B | `x` | setup | open | `b` | row 1 |",
    ),
}

for name, text in CASES.items():
    print(f"=== {name}")
    try:
        steps = plan_steps.StepsTable(text, goal="g")
    except Exception as exc:  # the reader is meant never to raise
        print(f"  RAISED {type(exc).__name__}: {exc}")
        continue
    shown = {n: (r.step, r.status, r.blocked_by) for n, r in sorted(steps.rows.items())}
    print(f"  rows on the pages : {shown}")
    print(f"  rows the report counts: {sorted(steps.counted)}  faulty: {sorted(steps.faulty)}"
          f"  unreadable: {sorted(steps.unreadable)}")
    print(f"  ready rows        : {[r.number for r in steps.ready_rows()]}")
    for problem in steps.problems:
        print(f"  PAGE PROBLEM  : {problem}")
    for problem in steps.report_problems:
        if problem not in steps.problems:
            print(f"  REPORT PROBLEM: {problem}")
    if not steps.problems and not steps.report_problems:
        print("  no problem named")
