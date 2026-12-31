#!/usr/bin/env python3
"""Write a complete plan of N rows and M tickets into a generated project.

Usage: python3 make_plan.py <project> [--rows 6] [--tickets 0] [--parts 3]

The plan holds At a glance, Overview, Steps, Tickets and Registrations, so that both pages
build. Rows 1 and 2 are setup rows, and every later row is exploratory and waits for them.
Tickets are spread over the rows from row 3 on. The plan is written as a draft.
"""

from __future__ import annotations

import argparse
from pathlib import Path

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
| As expected | The estimate is usable | The next row compares it |
| Contrary to the expectation | The estimate is not usable | The next row waits |
| Undecided | The difference is within noise | The next row compares both |

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | 10 minutes of processor time | The bound is reached |
"""


def plan(rows: int, tickets: int, parts: int) -> str:
    """Return the text of the plan."""
    glance = [
        "| Row | In plain words | Why it is needed | How it helps | Needed or optional |",
        "| --- | --- | --- | --- | --- |",
    ]
    steps = [
        "| # | Step | Done when | Kind | Importance | Tests | Resource | Status | Branch / PR "
        "| Touches | Blocked by |",
        "|" + " --- |" * 11,
    ]
    registrations = []
    for n in range(1, rows + 1):
        kind = "setup" if n <= 2 else "exploratory"
        weight = "—" if kind == "setup" else "important"
        blocked = "—" if n <= 2 else "1, 2"
        glance.append(
            f"| {n} | Measure estimate number {n} on the table of molecules | The comparison "
            f"needs it | It gives one of the numbers that the goal compares | needed |"
        )
        steps.append(
            f"| {n} | Estimate {n} is measured on the table | `python3 -m pytest` passes | {kind} "
            f"| {weight} | none | 10 minutes | open | — | `src/verify_me/m{n}` | {blocked} |"
        )
        if kind != "setup":
            registrations.append(f"\n### Row {n} — Estimate {n} is measured\n{REGISTRATION}")
    overview = ["| Part | What it settles | Rows |", "| --- | --- | --- |"]
    size = -(-rows // parts)
    for p in range(parts):
        first, last = p * size + 1, min((p + 1) * size, rows)
        if first <= last:
            overview.append(f"| Part {p + 1} of the comparison | Whether group {p + 1} holds | {first}-{last} |")
    lines = [
        "| # | Ticket | Done when | Importance | Touches | Waits for | Used by | Lost without it |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    work_rows = list(range(3, rows + 1))
    count = {n: 0 for n in work_rows}
    for i in range(tickets):
        n = work_rows[i % len(work_rows)]
        count[n] += 1
        k = count[n]
        lines.append(
            f"| {n}.{k} | Piece {k} of estimate {n} | `python3 -m pytest` passes | important "
            f"| `src/verify_me/m{n}/p{k}` | — | {n} | The estimate lacks piece {k} |"
        )
    return (
        "# Global plan\n\nStatus: draft\nApproved by: —\n\n## At a glance\n\n"
        "TL;DR: We measure each estimate and compare them.\n\n"
        + "\n".join(glance)
        + "\n\n## Overview\n\n"
        + "\n".join(overview)
        + "\n\n## End goal and its test\n\nThe comparison of the last row decides it.\n\n## Steps\n\n"
        + "\n".join(steps)
        + "\n\n## Tickets\n\n"
        + "\n".join(lines)
        + "\n\n## Proposed steps\n\n| Proposed | By | Reason |\n| --- | --- | --- |\n\n"
        "## Open decisions\n\n| Decision | Blocks step | Needed by | Answer |\n| --- | --- | --- | --- |\n\n"
        "## Registrations\n" + "".join(registrations)
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("--rows", type=int, default=6)
    parser.add_argument("--tickets", type=int, default=0)
    parser.add_argument("--parts", type=int, default=3)
    args = parser.parse_args()
    target = args.project / "docs" / "plan" / "PLAN.md"
    target.write_text(plan(args.rows, args.tickets, args.parts), encoding="utf-8")
    print(f"Wrote {target} with {args.rows} rows and {args.tickets} tickets.")


if __name__ == "__main__":
    main()
