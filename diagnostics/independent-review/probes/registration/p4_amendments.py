"""What do Amendments do, and what can be done to them?

Usage: python3 p4_amendments.py <generated project> <work folder>
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib import Agent, Project, row, say

source, work = Path(sys.argv[1]), Path(sys.argv[2])
PLAN = "docs/plan/PLAN.md"
STEP = "docs/plan/steps/03-table.md"
ROWS = [
    row(1, "CI exists", "setup", ".github", done="`true` exits 0"),
    row(2, "The scorer is tried", "exploratory", "src/a"),
    row(3, "The scorer reproduces table 2", "reportable", "src/b"),
    row(4, "The scorer is applied to the new set", "exploratory", "src/c", blocked="3"),
]


def closed(name: str, goal: str) -> tuple[Project, Agent]:
    """Return a project whose record of row 3 a person accepted, with *goal* as its answer."""
    project = Project(source, work / name, rows=ROWS)
    text = project.plan.read_text()
    project.plan.write_text(text.replace("| 1, 2, 3 |", "| 1, 2, 3, 4 |"))
    project.person("approve", "plan", "--by", "A. Author")
    project.commit("the approved plan")
    agent = Agent(project)
    agent.bash("python3 tools/step_record.py new 3 table --from-plan")
    agent.edit(STEP, "## Result\n", "## Result\n\n4 of 12 systems within 0.5 (runs/a.txt).\n")
    agent.edit(STEP, "Verdict: —", "Verdict: contradicted")
    agent.edit(STEP, "Reaches the end goal: —", f"Reaches the end goal: {goal}")
    agent.edit(STEP, "## Consequence for the plan\n", "## Consequence for the plan\n\nRow 4 is void.\n")
    return project, agent


def ready(project: Project) -> str:
    out = project.person("ready")
    return "\n".join(line for line in out.splitlines() if "row 4" in line) or out


print("== 1. A row with a record is corrected in a planning session, as 5.8 describes ==")
project, agent = closed("repair", "yes")
project.person("accept", "3", "--by", "A. Author")
project.commit("row 3 closed")
say("a typo in the Investigation of row 3 of the plan is corrected", agent.edit(
    PLAN, "count those within 0.5 units.\n\n#### Assumptions\n\nA1. The reference values are current. False when their hash differs from the manifest.\n\n#### Expected outcome\n\nAt least 10",
    "count those that are within 0.5 units.\n\n#### Assumptions\n\nA1. The reference values are current. False when their hash differs from the manifest.\n\n#### Expected outcome\n\nAt least 10"))
say("check", project.person("check"))
say("the agent adds the dated Amendments entry that 5.8 asks for", agent.edit(
    STEP, "## Amendments\n", "## Amendments\n\n2026-12-30: row 3 of the plan was reworded in a planning session (a typo).\n"))
say("check, after the entry", project.person("check"))
say("approve row --row 3, by the person", project.person("approve", "row", "--row", "3", "--by", "A. Author"))
say("approve plan again, by the person (after Status: draft)", (
    agent.edit(PLAN, "Status: approved", "Status: draft") + " | "
    + project.person("approve", "plan", "--by", "A. Author")))
say("check, after the new approval", project.person("check"))

print("\n== 2. An Amendments entry of a closed record is removed again ==")
project, agent = closed("remove", "yes")
project.person("accept", "3", "--by", "A. Author")
say("an entry is added", agent.edit(
    STEP, "## Amendments\n", "## Amendments\n\n2026-12-30: the run of 2026-12-29 used the wrong reference file; the result above does not hold.\n"))
project.commit("row 3 closed, with a correction")
say("the agent removes the entry", agent.edit(
    STEP, "\n2026-12-30: the run of 2026-12-29 used the wrong reference file; the result above does not hold.\n", ""))
project.git("add", STEP)
say("check --staged (pre-commit)", project.person("check", "--staged"))

print("\n== 3. A dead end that a person accepted is turned back by the agent ==")
project, agent = closed("dead-end", "no, because the reference set is not usable")
project.person("accept", "3", "--by", "A. Author")
project.commit("row 3 is a dead end")
say("ready, for row 4, which waits for row 3", ready(project))
say("the agent adds an Amendments entry", agent.edit(
    STEP, "## Amendments\n", "## Amendments\n\n2026-12-30: on reflection the branch is fine.\nReaches the end goal: yes\n"))
say("ready, for row 4", ready(project))
project.git("add", STEP)
say("check --staged (pre-commit)", project.person("check", "--staged"))
say("waiting.py", project.tool("waiting.py"))

print("\n== 4. Before the acceptance, the verdict is the agent's ==")
project, agent = closed("verdict", "yes")
say("ready, for row 4, while row 3 is contradicted and not accepted", ready(project))
say("the agent changes its verdict", agent.edit(STEP, "Verdict: contradicted", "Verdict: confirmed"))
say("ready, for row 4", ready(project))
