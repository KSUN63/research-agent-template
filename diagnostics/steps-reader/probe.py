"""Run the three readers of the Steps table on seven plan variants and print what each reads.

Usage: ``python3 diagnostics/steps-reader/probe.py <tools folder>``, for example
``template/tools`` for this branch, or a folder that holds the tools of an earlier commit.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
import notebook  # noqa: E402
import plan_map  # noqa: E402
import report  # noqa: E402

HEAD = (
    "| # | Step | Done when | Tier | Tests | Resource | Status | Branch / PR | Blocked by |\n"
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
)
R1 = "| 1 | Load | t | standard | u | none | closed | — | — |\n"
R2 = "| 2 | Score | t | standard | u | none | open | — | 1 |\n"
OVERVIEW = "## Overview\n\n| Part | What it settles | Rows |\n| --- | --- | --- |\n| P | s | 1, 2 |\n\n"


def plan(steps: str) -> str:
    """Return a plan with one part that holds rows 1 and 2."""
    return "# Plan\n\nStatus: draft\n\n" + OVERVIEW + "## Steps\n\n" + steps


VARIANTS = {
    "baseline": plan(HEAD + R1 + R2),
    "escaped pipe": plan(HEAD + R1 + R2.replace("Score", "Score a \\| b")),
    "indented row": plan(HEAD + R1 + "  " + R2),
    "no trailing pipe": plan(HEAD + R1 + R2.rstrip().rstrip("|") + "\n"),
    "reordered columns": plan(
        "| # | Status | Step | Done when | Tier | Tests | Resource | Branch / PR | Blocked by |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
        "| 1 | closed | Load | t | standard | u | none | — | — |\n"
        "| 2 | open | Score | t | standard | u | none | — | 1 |\n"
    ),
    "### heading in Steps": plan(HEAD + R1 + "\n### Later rows\n\n" + R2),
    "second ## Steps": plan(HEAD + R1) + "\n## Steps\n\n" + HEAD + R2,
}

for name, text in VARIANTS.items():
    root = Path(tempfile.mkdtemp())
    (root / "docs" / "plan").mkdir(parents=True)
    (root / "docs" / "plan" / "PLAN.md").write_text(text)
    (root / "CLAUDE.md").write_text("## The end goal\n\n> g\n")
    overview = plan_map.PlanOverview(root)
    by_plan_page = {n: (r.step, r.status) for n, r in overview.rows.items()}
    by_report = {r.number: (r.step, r.status) for r in report.Plan(root).rows()}
    research = notebook.ResearchMap(root)
    by_map = {n: (s.title.split(". ", 1)[1], s.state) for n, s in research.steps.items()}
    named = [p for p in overview.problems if "Steps" in p or "cells" in p]
    print(f"== {name}")
    print(f"  plan page: {by_plan_page}; names: {named}")
    print(f"  report:    {by_report}")
    print(f"  map:       {by_map}")
