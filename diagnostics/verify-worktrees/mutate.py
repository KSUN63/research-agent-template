"""Take the change back one part at a time in a copy of the template, and see a test fail (4.6).

Usage: ``uv run --no-project --with pytest python diagnostics/verify-worktrees/mutate.py``
"""

import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2] / "template"
GUARD = ".claude/hooks/guard_checks.py"
GATE = ".claude/hooks/verify_gate.py"
TOOL = "tools/tickets.py"
HELD = 'holding_checkout(project, target / "x" if target.is_dir() else target)'
MUTATIONS = (
    ("the checkout that holds the file", GUARD, HELD, "project"),
    ("the root of a worktree", GUARD, HELD, "holding_checkout(project, target)"),
    ("the cd of a command", GUARD, "here = to if to.is_dir() else here", "here = here"),
    ("a cd into a folder that is not there", GUARD, "to if to.is_dir() else here", "to"),
    ("a cd that may not reach the next part", GUARD, "[folder, start] if", "[folder] if"),
    ("git -C", GUARD, "folder = here / words[2]", "folder = here"),
    ("the lock of a reopened ticket", GUARD, "if not (follow_up or locks", "if not (locks"),
    ("the agreement of a reopened ticket", GUARD, "record.name == follow_up", "False"),
    ("the checkout of the session at the gate", GATE, 'holding_checkout(root, Path(event.get("cwd") or root) / "x")', "root"),
    ("the worktree of a ticket at the gate", GATE, "folder != root and has_ticket(folder)", "False"),
    ("the fast form at end", TOOL, "missing += self._unverified(ticket)", "pass"),
    ("the worktree in which the fast form runs", TOOL, "command, cwd=ticket.folder, capture_output=True, text=True, check=False\n        )\n        if done.returncode == 0", "command, cwd=self_root, capture_output=True, text=True, check=False\n        )\n        if done.returncode == 0"),
)


def tried(mutation: tuple[str, str, str, str]) -> tuple[str, list[str]]:
    """Return the tests that fail once one passage is replaced."""
    name, file, old, new = mutation
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "template"
        shutil.copytree(TEMPLATE, copy, ignore=shutil.ignore_patterns("__pycache__", ".*_cache"))
        path = copy / file
        text = path.read_text()
        assert text.count(old) == 1, f"{name}: the text to change stands {text.count(old)} times"
        # The lead's checkout, seen from a worktree in .claude/worktrees/.
        path.write_text(text.replace(old, new.replace("self_root", "ticket.folder.parents[2]")))
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-W", "ignore", "-p", "no:cacheprovider",
             "tests/test_tickets.py"], cwd=copy, capture_output=True, text=True, check=False)
        assert done.returncode in (0, 1), done.stdout + done.stderr
        return name, re.findall(r"^FAILED \S+::(\w+)", done.stdout, re.MULTILINE)


def main() -> int:
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(tried, MUTATIONS))
    for name, failed in results:
        print(f"{'caught' if failed else 'MISSED'}  {name}")
        for test in dict.fromkeys(failed):
            print(f"          {test}: {failed.count(test)} failed")
    print(f"{sum(bool(failed) for _, failed in results)} of {len(results)} mutations caught")
    return 0 if all(failed for _, failed in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
