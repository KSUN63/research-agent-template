"""Take the checks of task 3.4 back one part at a time, and see a test fail (rule 4.6).

Usage: ``uv run --no-project --with pytest python diagnostics/marginal-and-important/mutate.py``
"""

import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2] / "template"
TOOL, PLAN, RECORD = "tools/tickets.py", "tools/plan_steps.py", "tools/step_record.py"
GATE, GUARD = ".claude/hooks/stop_gate.py", ".claude/hooks/guard_step_record.py"
MUTATIONS = (
    # The approval of a breakdown
    ("a mark counts without an approval", TOOL, " and self.approved(plan, ticket.row)\n", "\n"),
    ("an approval counts whatever it approved", TOOL, "        return step_record.approved_breakdowns(self.root).get(row) == (\n            plan.table.breakdown_hash(row)\n        )\n", "        return row in step_record.approved_breakdowns(self.root)\n"),
    ("the ticket's own plan can hold the approval", TOOL, "step_record.approved_breakdowns(self.root)", "step_record.approved_breakdowns(plan.records.root)"),
    ("only the lead's plan is read", TOOL, "there = [ticket.folder] if ticket.folder.is_dir() else []", "there: list[Path] = []"),
    ("the approval does not cover the tickets", PLAN, "        for part in self.breakdown.of(number):\n            stated", "        for part in []:\n            stated"),
    ("the approval does not cover the folders", PLAN, "part.importance_label, part.touches]", "part.importance_label]"),
    ("the approval does not cover the sentence of a ticket", PLAN, "stated = [part.id, part.step, part.done_when,", "stated = [part.id, part.done_when,"),
    ("the approval does not cover the importance of a ticket", PLAN, "part.done_when, part.importance_label,", "part.done_when,"),
    ("the approval does not cover the row", PLAN, "[row.step, row.done_when, row.kind, row.importance_label, row.touches]", "[]"),
    ("the approval of the plan skips the breakdown", RECORD, "    for row in marked:\n        _write_breakdown(root, row, by)\n", ""),
    ("an earlier line stays after a new approval of the plan", RECORD, "            continue  # an earlier approval; this one covers the plan as it is now", "            pass"),
    ("a breakdown can be approved in a draft", RECORD, "    elif not plan_approved(root):\n        reason = f\"{PLAN_FILE} is not approved. `approve", "    elif False:\n        reason = f\"{PLAN_FILE} is not approved. `approve"),
    ("an agent may edit the line in", GUARD, "        if any(line not in held for line in BREAKDOWN_APPROVED.findall(after_plan)):", "        if False:"),
    ("an agent may write the line by shell", GUARD, 'if "Breakdown approved:" in command and shell_may_write(command, PLAN, GIT_ALLOWED):', "if False:"),
    ("next does not name the missing approval", TOOL, "            and not self.approved(plan, number)\n", "            and False\n"),
    ("the brief does not name the missing approval", TOOL, "        if self._weight(self.plan(), ticket) == plan_steps.MARGINAL:\n            return f\"{weight}, because", "        if False:\n            return f\"{weight}, because"),
    # The review
    ("end asks for no review", TOOL, "        missing += self._unreviewed(ticket, head)\n", ""),
    ("join does not ask again", TOOL, "if gaps := self._unreviewed(ticket, ticket.commit):", "if gaps := []:"),
    ("next does not ask again before a merge", TOOL, "if self.may_merge(row) and (gaps := self._unreviewed(ticket, ticket.branch)):", "if gaps := []:"),
    ("a marginal ticket needs a review", TOOL, "        if self.importance(ticket) == plan_steps.MARGINAL:\n            return []\n        try", "        try"),
    ("a setup row needs a review", TOOL, 'if all(row is not None and row.kind == "setup" for row in rows):', "if False:"),
    ("any record is enough", TOOL, "if state in REVIEWED.findall(text)]", "]"),
    ("the state may stand anywhere in the text", TOOL, "if state in REVIEWED.findall(text)]", "if state in text]"),
    ("the state does not hold the content", TOOL, 'held.append(f"{mode} {content} {path}")', "held.append(path)"),
    ("the state does not hold the ticket", TOOL, "held, files, reviews = [ticket.id], [], []", 'held, files, reviews = [""], [], []'),
    ("the records of closing count as work", TOOL, "if plain.startswith(RECORDS) and not plain.startswith(FROZEN):", "if False:"),
    ("a frozen value is no work", TOOL, "if plain.startswith(RECORDS) and not plain.startswith(FROZEN):", "if plain.startswith(RECORDS):"),
    ("the state is that of the last commit only", TOOL, 'base = git(self.root, "merge-base", target, commit)', 'base = git(self.root, "rev-parse", f"{commit}~1")'),
    ("nobody has to be named", TOOL, "others = {name for name in named if self._other(name, ticket.agent)}", 'others = {"x"}'),
    ("a placeholder is a reviewer", TOOL, 'if plain in plan_steps.UNSTATED or plain.startswith("<"):', "if not plain:"),
    ("the agent of the ticket may review it", TOOL, "return not agent or agent.lower() not in", "return True or agent.lower() not in"),
    ("one reviewer is enough for a load-bearing row", TOOL, "(2 if both else 1)", "1"),
    ("a follow-up without a change needs a review", TOOL, "        if arrived and not files:\n", "        if False:\n"),
    ("no work at all needs no review", TOOL, "        if arrived and not files:\n", "        if not files:\n"),
    ("the state is printed for work that is not committed", TOOL, "        if loose:\n", "        if False:\n"),
    ("the hash of nothing is printed", GATE, "        if not changed:\n            print(", "        if False:\n            print("),
    ("the hook does not know the ticket", GATE, "        if ticket is not None:\n", "        if False:\n"),
)
TESTS = ("tests/test_tickets.py", "tests/test_hooks.py", "tests/test_tools.py")
CHOSEN = "marginal or review or approv or setup_row or load_bearing or follow_up or stricter or breakdown"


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
             *TESTS, "-k", CHOSEN],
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
