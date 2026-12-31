"""Take the check of the chain back one part at a time, and see a test fail (rule 4.6).

Usage: ``uv run --no-project --with pytest python diagnostics/goal-chain/mutate.py``
"""

import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2] / "template"
STEPS, TOOL, MAP = "tools/plan_steps.py", "tools/tickets.py", "tools/plan_map.py"
MUTATIONS = (
    ("no chain is checked", STEPS, "            self._chains()\n", ""),
    ("a marginal ticket needs a chain", STEPS, "if ticket.importance != MARGINAL:", "if True:"),
    ("no user is needed", STEPS, "if not ticket.users and not reasons:", "if False:"),
    ("no loss is needed", STEPS, "if not ticket.lost:", "if False:"),
    ("a placeholder counts as a loss", STEPS, 'lost.strip("`* ").lower() in NO_LINK', "not lost"),
    ("'nothing' counts as a loss", STEPS, 'NO_LINK = (*UNSTATED, "none", "nothing")', "NO_LINK = UNSTATED"),
    ("an unknown user passes", STEPS, "                unknown.append(name)", "                pass"),
    ("a marginal ticket may name an unknown user", STEPS, "for name in unknown[id(ticket)]\n", "for name in unknown[id(ticket)] if ticket.importance != MARGINAL\n"),
    ("the way to the goal is not followed", STEPS, "elif not reasons and (stop := self.path(ticket.id)[1]):", "elif (stop := \"\"):"),
    ("a dropped row leads to the goal", STEPS, 'dropped = self.rows[int(row)].status == "dropped"', "dropped = False"),
    ("a row in no part leads to the goal", STEPS, "[name] if name else []", "[name]"),
    ("the user's words are not needed", STEPS, "if ends and self.goal.lower() not in UNSTATED:", "if ends:"),
    ("a placeholder counts as the goal", STEPS, "if ends and self.goal.lower() not in UNSTATED:", "if ends and self.goal:"),
    # The bound stands in for a circle that would never end.
    ("a user is visited again", STEPS, "                if user not in seen:\n                    seen.add(user)", "                if len(ways) < 99:"),
    ("only the first user is followed", STEPS, "for user in onward:", "for user in onward[:1]:"),
    ("a comma always splits the name of a part", STEPS, "[piece] if plain(piece).lower() in parts else piece.split(\",\")", "piece.split(\",\")"),
    ("the case of a part's name matters", STEPS, "elif name.lower() in parts:", "elif name in parts:"),
    ("an earlier table is refused", STEPS, "if not self.chained and sorted(names) != sorted(OLDER_TICKET_COLUMNS):", "if not self.chained:"),
    ("one chain column is enough", STEPS, "sorted(names) != sorted(OLDER_TICKET_COLUMNS):", "not set(OLDER_TICKET_COLUMNS) <= set(names):"),
    ("the tools do not read the goal", STEPS, "return cls(text, required, end_goal(root))", "return cls(text, required)"),
    ("the map does not read the goal", MAP, "StepsTable(self.text, goal=self.goal)", "StepsTable(self.text)"),
    ("the map does not show the chain", MAP, 'waits += f" Used by {ticket.users}." if ticket.users else ""', "pass"),
    ("a broken chain is printed", TOOL, "if gaps := plan.ticket_gaps(line.number):\n            raise TicketError(\n                f\"the chain", "if gaps := []:\n            raise TicketError(\n                f\"the chain"),
    ("a chain that stops is printed", TOOL, "        if stop:\n", "        if False:\n"),
    ("a ticket without a user is not followed through its row", TOOL, "not line.users\n", "False\n"),
)


def tried(mutation: tuple[str, str, str, str]) -> tuple[str, list[str]]:
    """Return the tests that fail once one passage is replaced."""
    name, tool, old, new = mutation
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "template"
        shutil.copytree(TEMPLATE, copy, ignore=shutil.ignore_patterns("__pycache__", ".*_cache"))
        path = copy / tool
        text = path.read_text()
        assert text.count(old) == 1, f"{name}: the text to change stands {text.count(old)} times"
        path.write_text(text.replace(old, new))
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-W", "ignore", "-p", "no:cacheprovider",
             "tests/test_tickets.py", "tests/test_tools.py", "-k",
             "chain or user or marginal_ticket or whole_row or tickets_of_a_row"],
            cwd=copy, capture_output=True, text=True, check=False)
        assert done.returncode in (0, 1), done.stdout + done.stderr
        return name, re.findall(r"^FAILED \S+::(\w+)", done.stdout, re.MULTILINE)


def main() -> int:
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(tried, MUTATIONS))
    for name, failed in results:
        print(f"{'caught' if failed else 'MISSED'}  {name}")
        for test in dict.fromkeys(failed):
            print(f"          {test}: {failed.count(test)} failed")
    print(f"{sum(bool(failed) for _, failed in results)} of {len(results)} mutations caught")
    return 0 if all(failed for _, failed in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
