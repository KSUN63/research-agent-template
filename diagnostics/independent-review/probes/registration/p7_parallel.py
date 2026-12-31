"""Two rows in work in two worktrees: do their records and the plan merge?

Usage: python3 p7_parallel.py <generated project> <work folder>
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib import Agent, Project, row, say, sh

source, work = Path(sys.argv[1]), Path(sys.argv[2])
PLAN = "docs/plan/PLAN.md"
R2 = row(2, "The scorer is tried", "exploratory", "src/a")
R3 = row(3, "The scorer reproduces table 2", "reportable", "src/b")


def base(name: str) -> Project:
    project = Project(source, work / name)
    project.person("approve", "plan", "--by", "A. Author")
    project.commit("the approved plan")
    return project


def worktree(project: Project, name: str) -> Agent:
    folder = project.root.parent / f"{project.root.name}-{name}"
    sh(project.root, "git", "worktree", "add", "-q", "-b", f"step/{name}", str(folder))
    return Agent(project, cwd=folder)


print("== 1. Each row ticks its own line of the Steps table, as 5.3 item 6 asks ==")
project = base("status")
two, three = worktree(project, "2-try"), worktree(project, "3-table")
for agent, number, name, old in ((two, 2, "try", R2), (three, 3, "table", R3)):
    say(f"row {number}: new --from-plan in its worktree",
        agent.bash(f"python3 tools/step_record.py new {number} {name} --from-plan"))
    say(f"row {number}: its own line gets its status and branch", agent.edit(
        PLAN, old, old.replace("| open | — |", f"| in progress | `step/{number}-{name}` |")))
    sh(agent.cwd, "git", "add", "-A")
    sh(agent.cwd, "git", "commit", "-q", "--no-verify", "-m", f"row {number}")
say("merge of row 2 into main", project.git("merge", "-q", "--no-edit", "step/2-try"))
say("merge of row 3 into main", project.git("merge", "-q", "--no-edit", "step/3-table"))
say("git status --short", project.git("status", "--short"))

print("\n== 2. The same row is registered in two worktrees ==")
project = base("twice")
one, other = worktree(project, "3-a"), worktree(project, "3-b")
say("worktree a: new 3 table --from-plan",
    one.bash("python3 tools/step_record.py new 3 table --from-plan"))
say("worktree b: new 3 reproduce --from-plan",
    other.bash("python3 tools/step_record.py new 3 reproduce --from-plan"))
for agent in (one, other):
    sh(agent.cwd, "git", "add", "-A")
    sh(agent.cwd, "git", "commit", "-q", "--no-verify", "-m", "row 3")
project.git("merge", "-q", "--no-edit", "step/3-a")
say("merge of the second branch", project.git("merge", "-q", "--no-edit", "step/3-b"))
say("check on main", project.person("check"))
