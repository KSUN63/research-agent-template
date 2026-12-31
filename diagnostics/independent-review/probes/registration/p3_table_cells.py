"""What of a reportable row does the user's approval not cover?

Usage: python3 p3_table_cells.py <generated project> <work folder>

The approval of a row that states a registration hashes its `### Row <n>` section. The probe
changes cells of the same row in the Steps table after the approval, and asks the tools.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib import Agent, Project, row, say

source, work = Path(sys.argv[1]), Path(sys.argv[2])
PLAN = "docs/plan/PLAN.md"
OLD = row(3, "The scorer reproduces table 2", "reportable", "src/b")


def approved(name: str) -> tuple[Project, Agent]:
    project = Project(source, work / name)
    project.person("approve", "plan", "--by", "A. Author")
    project.commit("the approved plan")
    return project, Agent(project)


def head(project: Project, name: str) -> str:
    text = (project.root / "docs/plan/steps" / name).read_text()
    return " / ".join(text.splitlines()[2:5])


print("== 1. reportable -> exploratory in the Steps table, after the approval ==")
project, agent = approved("kind")
say("the agent changes the Kind cell of row 3",
    agent.edit(PLAN, OLD, OLD.replace("| reportable |", "| exploratory |")))
say("new 3 table --from-plan", agent.bash("python3 tools/step_record.py new 3 table --from-plan"))
say("the head of the record", head(project, "03-table.md"))
say("check", project.person("check"))
say("waiting.py", project.tool("waiting.py"))

print("\n== 2. the done-condition, the budget, the folders and the blockers of row 3 ==")
project, agent = approved("cells")
weak = (
    "| 3 | The scorer reproduces table 2 | `true` exits 0 | reportable | important "
    "| `tests/test_new_3.py` | 2,000 GPU hours | open | — | `src` | — |"
)
say("the agent rewrites the cells of row 3", agent.edit(PLAN, OLD, weak))
say("new 3 table --from-plan", agent.bash("python3 tools/step_record.py new 3 table --from-plan"))
say("check", project.person("check"))
say("waiting.py", project.tool("waiting.py"))

print("\n== 3. reportable -> setup before the record: refused, as it should be ==")
project, agent = approved("setup-before")
say("the agent changes the Kind cell of row 3",
    agent.edit(PLAN, OLD, OLD.replace("| reportable | important |", "| setup | — |")))
say("new 3 table --from-plan", agent.bash("python3 tools/step_record.py new 3 table --from-plan"))

print("\n== 4. reportable -> setup after the record exists ==")
project, agent = approved("setup-after")
say("new 3 table --from-plan", agent.bash("python3 tools/step_record.py new 3 table --from-plan"))
say("the agent changes the Kind cell of row 3",
    agent.edit(PLAN, OLD, OLD.replace("| reportable | important |", "| setup | — |")))
say("check", project.person("check"))
say("plan_map.py check", project.tool("plan_map.py", "check"))
sys.path.insert(0, str(project.root / "tools"))
import step_record  # noqa: E402

table = step_record.Parallel(step_record.StepRecords(project.root)).table
say("the kind that tickets.py reads for row 3 (a setup row needs no review, tickets.py _unreviewed)",
    table.rows[3].kind)
