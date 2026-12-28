"""Remove one check at a time from a copy of the template, and see that a test fails (4.6).

Usage: ``uv run --with pytest python diagnostics/long-runs/mutate.py``
"""

import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2] / "template"
TOOL, HOOKS = "tools/tickets.py", ".claude/hooks"
MUTATIONS = (
    ("the cap", TOOL, "elif len(now.dispatch) >= free:", "elif False:"),
    ("the overlap inside one dispatch", TOOL, "clash := [n for n in now.dispatch if", "clash := [n for n in [] if"),
    ("the overlap with a reopened row", TOOL, "if (shared := self.shared(plan, row, other))", "if (shared := [])"),
    ("the committed plan at start", TOOL, "if dirty.returncode != 0 or dirty.stdout.strip():", "if False:"),
    ("the budget at start", TOOL, "if run is not None and run.spent():", "if False:"),
    ("the budget in the verdict", TOOL, "        if run.spent():\n            return", "        if False:\n            return"),
    ("the end of the loop when only the user can go on", TOOL, "if todo or now.agent:", "if True:"),
    ("the merge permission", TOOL, "return bool(MAY_MERGE.search(text)) and", "return True and"),
    ("the person who merges a load-bearing row", TOOL, ' and row.tier != "load-bearing"', ""),
    ("the merge of an ended row", TOOL, "elif not self.merged(ticket):", "elif False:"),
    ("a scheduler that does not answer", TOOL, '        return None, f"squeue did not answer', '        return True, f"squeue did not answer'),
    ("the wait at wake", TOOL, "            if not over:\n", "            if False:\n"),
    ("the handoff note", TOOL, "for gap in handoff_gaps(ticket.note)]", "for gap in []]"),
    ("the settled record at end", TOOL, 'if state not in ("closed", "awaiting acceptance"):', "if False:"),
    ("the commit at end", TOOL, "if status.returncode != 0 or status.stdout.strip():", "if False:"),
    ("a worktree in the frozen guard", f"{HOOKS}/guard_frozen.py", "        root = holding_checkout(root, target)\n", ""),
    ("a worktree in the record guard", f"{HOOKS}/guard_step_record.py", "    root = holding_checkout(root, target)\n", ""),
    ("a worktree in the phase gate", f"{HOOKS}/guard_phase.py", "    root = holding_checkout(root, target)\n", ""),
    ("the end of a reopened ticket", TOOL, "t.reopened and t.state != ENDED and", "t.reopened and"),
    ("the first reopening", TOOL, "t.reopened and t.state != ENDED and", "t.state != ENDED or"),
)


def caught(mutation: tuple[str, str, str, str]) -> tuple[str, bool]:
    name, file, old, new = mutation
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "template"
        shutil.copytree(TEMPLATE, copy, ignore=shutil.ignore_patterns("__pycache__", ".*_cache"))
        path = copy / file
        text = path.read_text()
        assert text.count(old) == 1, f"{name}: the text to change stands {text.count(old)} times"
        path.write_text(text.replace(old, new))
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-x", "-W", "ignore", "-p", "no:cacheprovider",
             "tests/test_tickets.py"], cwd=copy, capture_output=True, text=True, check=False)
        return name, done.returncode == 1


def main() -> int:
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(caught, MUTATIONS))
    for name, seen in results:
        print(f"{'caught' if seen else 'MISSED'}  {name}")
    print(f"{sum(seen for _, seen in results)} of {len(results)} mutations caught")
    return 0 if all(seen for _, seen in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
