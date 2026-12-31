"""Walk through one plan with two tasks, from the user's approval to the acceptance of a task.

Usage: python3 task_walk.py <generated project> <work folder>

The script shows what the user is asked and what an agent decides alone inside a task that
the user approved. The agent acts only through calls that the project's own hooks let pass,
and the user's answer in the question prompt is the function ``click`` of ``replay.py``.
Each step prints the command and what came back. Run it with Python 3.10 or later, on a
project that was generated from the code after the change of item L39.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import replay  # noqa: E402  (it puts the folder of the helper `lib` on the path)
import lib  # noqa: E402, I001
from replay import FROZEN, PLAN, README, SOURCE, WORK, Agent, click, row, show  # noqa: E402

TASKS = """\
| 1 | The scorer is measured on the fixture | A table with the error of each of the 12 systems | `src/a`, `src/b`, `tests`, `.github` | 2 hours on this machine | — | `docs/plan/frozen/example.yaml` |
| 2 | The scorer is applied to the new set | One figure that ranks the systems of the new set | `src/c` | 1 hour on this machine | — | — |"""
ROWS = [
    row(1, "CI exists", "setup", ".github", done="`true` exits 0") + " 1 |",
    row(2, "The scorer is tried", "exploratory", "src/a") + " 1 |",
    row(3, "The scorer reproduces table 2", "reportable", "src/b", blocked="2") + " 1 |",
    row(4, "The scorer is applied to the new set", "exploratory", "src/c", blocked="2, 3") + " 2 |",
]
ROW5 = row(5, "A second reference is compared", "exploratory", "src/a", blocked="2") + " 1 |"
STEP = "docs/plan/steps/{n:02d}-{name}.md"
SECOND = "docs/plan/frozen/second.yaml"


class Walk:
    """One project with two tasks, and the agent that works in it."""

    def __init__(self) -> None:
        self.project = lib.Project(SOURCE, WORK / "walk", rows=ROWS)
        self._write_tasks()
        frozen = self.project.root / FROZEN
        frozen.write_text(frozen.read_text().replace("tolerance: TODO", "tolerance: 0.5"))
        (self.project.root / SECOND).write_text("threshold: 0.2\n")
        self.project.commit("a plan with two tasks, a pinned tolerance and a pinned threshold")
        self.agent = Agent(self.project)

    def _write_tasks(self) -> None:
        """Put the two tasks and a registration for rows 4 and 5 into the plan."""
        plan = self.project.plan
        lines = plan.read_text().splitlines()
        start = next(i for i, text in enumerate(lines) if text.startswith("| # | Task |"))
        end = next(i for i in range(start, len(lines)) if not lines[i].startswith("|"))
        lines[start + 2 : end] = TASKS.splitlines()
        text = "\n".join(lines) + "\n"
        text = text.replace("| 1, 2, 3 |", "| 1, 2, 3, 4 |")
        for number, title in (
            (4, "The scorer is applied to the new set"),
            (5, "A second reference"),
        ):
            expect = "At least 6 of 12 systems are within 0.5."
            text += "\n" + lib.REG.format(n=number, title=title, m=number + 1, expect=expect)
        plan.write_text(text)

    def bash(self, label: str, command: str) -> str:
        """Let the agent run one command, and print it with its result."""
        return show(label, self.agent.bash(command))

    def conclude(self, number: int, name: str, result: str, verdict: str) -> None:
        """Let the agent write a result, a verdict and a consequence into one record."""
        path = STEP.format(n=number, name=name)
        self.agent.edit(path, "## Result\n", f"## Result\n\n{result}\n")
        self.agent.edit(path, "Verdict: —", f"Verdict: {verdict}")
        self.agent.edit(path, "Reaches the end goal: —", "Reaches the end goal: yes")
        self.agent.edit(
            path, "## Consequence for the plan\n", "## Consequence for the plan\n\nNone.\n"
        )

    def commit(self, message: str) -> None:
        """Commit as the pre-commit hook would let it: after the check of the records."""
        self.project.git("add", "-A")
        show(
            "step_record.py check --staged",
            self.project.tool("step_record.py", "check", "--staged"),
        )
        self.project.commit(message)

    def decision(self, what: str, why: str) -> None:
        """Let the agent write one row of the decision log."""
        lines = (self.project.root / README).read_text().splitlines()
        header = next(ln for ln in lines if ln.startswith("| Date | Decision | Reason |"))
        rule = lines[lines.index(header) + 1]
        self.agent.edit(
            README, f"{header}\n{rule}", f"{header}\n{rule}\n| 2026-12-30 | {what} | {why} |"
        )

    def frozen_check(self, label: str) -> None:
        """Stage everything and print what the check of the frozen values says."""
        self.project.git("add", "-A")
        show(
            f"check_frozen.py --staged, {label}", self.project.tool("check_frozen.py", "--staged")
        )

    def run(self) -> None:
        """Walk through the two tasks."""
        print("== 1. The user approves the tasks, with one answer ==")
        self.bash(
            "the agent starts row 2 before any approval",
            "python3 tools/step_record.py new 2 tried --from-plan",
        )
        show("the user reads what waits and answers `Approve`", click(self.project))
        self.project.commit("the user approved the plan and its two tasks")

        print("\n== 2. Inside task 1 the agent starts rows and goes on after a result ==")
        self.bash("the agent starts row 2", "python3 tools/step_record.py new 2 tried --from-plan")
        self.conclude(2, "tried", "4 of 12 systems within 0.5 (runs/a.txt).", "contradicted")
        self.commit("row 2 has a contradicted result")
        self.bash(
            "the agent starts row 3, which waits for row 2",
            "python3 tools/step_record.py new 3 table --from-plan",
        )

        print("\n== 3. The agent adds a row to the task, and drops it later with a reason ==")
        text = self.project.plan.read_text()
        self.agent.edit(PLAN, ROWS[3], f"{ROWS[3]}\n{ROW5}")
        glance = next(ln for ln in text.splitlines() if ln.startswith("| 3 | Build the smallest"))
        self.agent.edit(PLAN, glance, glance + "\n" + glance.replace("| 3 |", "| 5 |", 1))
        self.agent.edit(PLAN, "| 1, 2, 3, 4 |", "| 1, 2, 3, 4, 5 |")
        self.bash(
            "the agent starts the row that it added",
            "python3 tools/step_record.py new 5 second --from-plan",
        )
        self.bash(
            "the agent drops row 5 without a reason, by a command", "python3 tools/tasks.py drop 5"
        )
        self.bash(
            "the agent drops row 5 with a reason",
            "python3 tools/tasks.py drop 5 --reason 'The second reference has no values for 7 of the 12 systems'",
        )

        print("\n== 4. The agent changes a frozen value that task 1 names, and records why ==")
        self.agent.write(
            ".scratchpad/pin.py",
            "from pathlib import Path\n"
            "p = Path('docs') / 'plan' / 'frozen' / 'example.yaml'\n"
            "p.write_text(p.read_text().replace('tolerance: 0.5', 'tolerance: 1.0'))\n",
        )
        self.bash("the agent changes the tolerance", "python3 .scratchpad/pin.py")
        self.decision("The tolerance is 1.0", "The reference values carry an error of 0.8")
        self.frozen_check("before the record")
        self.bash(
            "the agent records the change",
            f"python3 tools/tasks.py note {FROZEN} --row 3 --reason 'The reference values carry an error of 0.8'",
        )
        self.frozen_check("after the record")
        self.commit("row 5 was added and dropped, and the tolerance changed")

        print("\n== 5. A frozen value that task 1 does not name waits for the user ==")
        show(
            "the agent edits the threshold, which task 1 does not name",
            self.agent.edit(SECOND, "threshold: 0.2", "threshold: 0.4"),
        )
        self.agent.write(
            ".scratchpad/pin2.py",
            "from pathlib import Path\n"
            "p = Path('docs') / 'plan' / 'frozen' / 'second.yaml'\n"
            "p.write_text('threshold: 0.4\\n')\n",
        )
        self.bash("the agent changes the threshold with a script", "python3 .scratchpad/pin2.py")
        self.decision("The threshold is 0.4", "Two systems lie between 0.2 and 0.4")
        self.bash(
            "the agent records the change",
            f"python3 tools/tasks.py note {SECOND} --row 3 --reason 'Two systems lie between 0.2 and 0.4'",
        )
        self.frozen_check("after the record")
        show("the user reads what waits and answers `Approve`", click(self.project))
        self.frozen_check("after the user's answer")
        self.commit("the user allowed the changed threshold")

        print("\n== 6. A row of task 2 waits for the user after a contradicted result of task 1 ==")
        self.conclude(3, "table", "11 of 12 systems within 1.0 (runs/b.txt).", "confirmed")
        self.commit("row 3 has a confirmed result")
        self.bash(
            "the agent starts row 4 of task 2, which waits for rows 2 and 3",
            "python3 tools/step_record.py new 4 applied --from-plan",
        )

        print("\n== 7. The agent ends task 1, and the user accepts it once ==")
        self.bash("the agent ends task 1 while row 1 has no record", "python3 tools/tasks.py end 1")
        self.bash(
            "the agent starts the setup row", "python3 tools/step_record.py new 1 ci --from-plan"
        )
        self.agent.edit(
            STEP.format(n=1, name="ci"),
            "## Result\n",
            "## Result\n\n```text\n$ true; echo $?\n0\n```\n",
        )
        self.bash("the agent closes the setup row", "python3 tools/step_record.py done 1")
        self.bash("the agent ends task 1", "python3 tools/tasks.py end 1")
        self.commit("task 1 is at its endpoint")
        print(self.project.tool("tasks.py", "report", "1").replace(str(WORK), "<work>"))
        show("the user reads the report and answers `Approve`", click(self.project))
        self.project.commit("the user accepted task 1")
        self.bash(
            "the agent starts row 4 of task 2",
            "python3 tools/step_record.py new 4 applied --from-plan",
        )

        print("\n== 8. The agent stops task 2, and the user is asked ==")
        self.bash(
            "the agent stops task 2",
            "python3 tools/tasks.py stop 2 --because budget --reason 'The new set needs 6 hours, and the task allows 1'",
        )
        self.commit("task 2 is stopped")
        show("what waits for the user", self.project.tool("approve.py"))

        print("\n== 9. The log of the task cannot lose a line ==")
        log = self.project.root / "docs" / "plan" / "task-log.jsonl"
        kept = log.read_text().splitlines()
        log.write_text("\n".join(line for line in kept if '"drop"' not in line) + "\n")
        self.project.git("add", "-A")
        said = self.project.tool("step_record.py", "check", "--staged").splitlines()
        named = dict.fromkeys(line.strip() for line in said[1:] if "task-log.jsonl" in line)
        label = "step_record.py check --staged, after the entry of the dropped row was removed"
        print(f"- {label}\n    -> {said[0].split(':')[0]}; the lines that name the log:")
        for line in named:
            print(f"       {line}")


def main() -> int:
    if not replay.NEW:
        print("The project has no tools/approve.py: it was generated before the change.")
        return 1
    Walk().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
