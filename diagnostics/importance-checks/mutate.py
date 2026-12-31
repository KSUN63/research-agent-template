"""Take the change back one part at a time in a copy of the template, and see a test fail (4.6).

Usage: ``uv run --no-project --with pytest python diagnostics/importance-checks/mutate.py``
"""

import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2] / "template"
TOOL = "tools/tickets.py"
MUTATIONS = (
    ("end runs no check", "missing += self._unverified(ticket)", "pass"),
    ("end always runs the fast form", "form = self._form(ticket)", 'form = ["--fast"]'),
    ("end always runs the full form", "form = self._form(ticket)", "form = []"),
    ("the lead's plan is not read", "for root in (self.root, ticket.folder):", "for root in (ticket.folder,):"),
    ("the worktree's plan is not read", "for root in (self.root, ticket.folder):", "for root in (self.root,):"),
    ("the exit code is ignored", "if done.returncode != 0:\n        return f\"it fails", "if False:\n        return f\"it fails"),
    ("the RESULT line is not needed", 'if not last.startswith("RESULT  PASS"):', "if False:"),
    ("a change during the check is not seen", "if not before or clean_commit(folder) != before:", "if False:"),
    ("no time limit", "timeout=VERIFY_TIMEOUT,", "timeout=None,"),
    ("end saves the ticket that it read first", "ticket = self.find(row, WORKING, WAITING)\n        ticket.state = ENDED", "ticket.state = ENDED"),
    ("the run is done without the full form", "now.agent += self._unproven()", "pass"),
    ("a stale pass counts", "if judged != commit:", "if False:"),
    ("a dirty tree counts", "clean = head.returncode == 0 and status.returncode == 0 and not status.stdout.strip()", "clean = head.returncode == 0"),
    ("a failure counts", "if passed is not True:", "if False:"),
    ("any true value counts as a pass", "if passed is not True:", "if not passed:"),
    ("a record that cannot be read stops the tool", "except (OSError, ValueError, KeyError, TypeError) as exc:\n            return [f\"{settled} has no", "except RecursionError as exc:\n            return [f\"{settled} has no"),
    ("a run that is cut off keeps the earlier pass", 'write_json(self.root / PROOF, {**proof, "said": "it was started and has not ended"})', "pass"),
)


def tried(mutation: tuple[str, str, str]) -> tuple[str, list[str]]:
    """Return the tests that fail once one passage is replaced."""
    name, old, new = mutation
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "template"
        shutil.copytree(TEMPLATE, copy, ignore=shutil.ignore_patterns("__pycache__", ".*_cache"))
        path = copy / TOOL
        text = path.read_text()
        assert text.count(old) == 1, f"{name}: the text to change stands {text.count(old)} times"
        path.write_text(text.replace(old, new))
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-W", "ignore", "-p", "no:cacheprovider",
             "tests/test_tickets.py"], cwd=copy, capture_output=True, text=True, check=False)
        assert done.returncode in (0, 1), done.stdout + done.stderr
        return name, re.findall(r"^FAILED \S+::(\w+)", done.stdout, re.MULTILINE)


def main() -> int:
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(tried, MUTATIONS))
    for name, failed in results:
        print(f"{'caught' if failed else 'MISSED'}  {name}")
        for test in dict.fromkeys(failed):
            print(f"          {test}: {failed.count(test)} failed")
    print(f"{sum(bool(failed) for _, failed in results)} of {len(results)} mutations caught")
    return 0 if all(failed for _, failed in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
