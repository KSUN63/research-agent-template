"""Compare the plan page, the report and the research map of two versions of the tools.

Usage: ``python3 diagnostics/steps-reader-review/compare.py <old tools> <new tools> [count]``.
The old folder holds the tools of an earlier commit, for example 80f9a33, extracted with
``git archive``; the new one is ``template/tools``. The script runs ``plan_map.py check``,
``plan_map.py build``, ``report.py check`` and ``notebook.py check`` of each version on the
cases that the review named and on *count* plans made by random changes to one plan, and
prints every case in which the two versions differ.

Messages are compared after the rewording of this change is undone, so that a difference
means a different decision, not different words.
"""

from __future__ import annotations

import random
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

HEAD = (
    "| # | Step | Done when | Tier | Tests | Resource | Status | Branch / PR | Blocked by |\n"
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
)
ROWS = [
    "| 1 | Load | t | trivial | u | none | closed | — | — |\n",
    "| 2 | Score | t | standard | u | none | open | — | 1 |\n",
    "| 3 | Rank | t | standard | u | none | open | — | 1, 2 |\n",
]
OVERVIEW = (
    "## Overview\n\n| Part | What it settles | Rows |\n| --- | --- | --- |\n"
    "| P | s | 1, 2 |\n| Q | t | 3 |\n\n"
)
REWORDED = {
    "so its cells cannot be matched to the columns.": "so the map cannot tell which cell is which.",
    "so the row cannot be placed.": "so the row cannot be placed on the map.",
    "so its progress cannot be shown truthfully.": "so the map cannot colour it truthfully.",
    "so no row can be shown.": "so the map cannot be drawn.",
}


def without_last_column(text: str) -> str:
    """Return *text* with the last cell removed from every line of a nine-column table."""
    lines = []
    for line in text.split("\n"):
        if line.startswith("|") and line.replace("\\|", "").count("|") == 10:
            line = line[: line.rstrip().rstrip("|").rstrip().rfind("|") + 1]
        lines.append(line)
    return "\n".join(lines)


def plan(steps: str, more: str = "") -> str:
    """Return a plan with two parts that hold rows 1 to 3."""
    return "# Plan\n\nStatus: draft\n\n" + OVERVIEW + "## Steps\n\n" + steps + more


NOTES = "\n### Notes\n\n| Note | Detail |\n| --- | --- |\n| a | b |\n\n"
UNCLOSED = "## Inventory\n\n```\nnever closed\n\n## Steps\n"
RISKS = "\n## Risks\n\n| # | Risk | Status |\n| --- | --- | --- |\n| 1 | Late data | open |\n"

REVIEW_CASES = {
    "blocked by '1 (CI)'": plan(
        HEAD + ROWS[0] + ROWS[1].replace("| 1 |\n", "| 1 (CI) |\n") + ROWS[2]
    ),
    "blocked by 'row 1'": plan(
        HEAD + ROWS[0] + ROWS[1].replace("| 1 |\n", "| row 1 |\n") + ROWS[2]
    ),
    "blocked by 'after row 1'": plan(
        HEAD + ROWS[0] + ROWS[1].replace("| 1 |\n", "| after row 1 |\n") + ROWS[2]
    ),
    "blocked by a row it lacks": plan(
        HEAD + ROWS[0] + ROWS[1].replace("| 1 |\n", "| 9 |\n") + ROWS[2]
    ),
    "notes table inside Steps": plan(
        HEAD + "".join(ROWS), "\n### Notes\n\n| Note | Detail |\n| --- | --- |\n| a | b |\n"
    ),
    "registration table inside Steps": plan(
        HEAD + "".join(ROWS),
        "\n### Row 3 — Rank\n\n#### What each outcome will mean\n\n"
        "| Outcome | What it means | Consequence |\n| --- | --- | --- |\n| ok | fine | go |\n",
    ),
    "no Done when column": plan(
        (HEAD + "".join(ROWS))
        .replace(" Done when |", "")
        .replace(" t |", "")
        .replace("--- | ---", "---", 1)
    ),
    "no Blocked by column": plan(without_last_column(HEAD + "".join(ROWS))),
    "Steps heading in a code fence": plan(
        HEAD + "".join(ROWS), "\n## Notes\n\n```\n## Steps\n```\n"
    ),
    "empty second Steps heading": plan(HEAD + "".join(ROWS), "\n## Steps\n\n"),
    "row in a comment": plan(
        HEAD + "".join(ROWS), "<!--\n| 4 | Hidden | t | standard | u | none | open | — | — |\n-->\n"
    ),
    "row in a code fence": plan(
        HEAD + "".join(ROWS), "```\n| 4 | Hidden | t | standard | u | none | open | — | — |\n```\n"
    ),
    "row without leading pipe": plan(
        HEAD + "".join(ROWS), "4 | Late | t | standard | u | none | open | — | — |\n"
    ),
    "Steps renamed": plan(HEAD + "".join(ROWS)).replace("## Steps\n", "## Steps (revised)\n"),
    "empty Steps table": plan(HEAD),
    "row after a notes table": plan(HEAD + ROWS[0] + ROWS[1] + NOTES + ROWS[2]),
    "unclosed fence before Steps": plan(HEAD + "".join(ROWS)).replace("## Steps\n", UNCLOSED),
    "fence closed by a shorter one": plan(HEAD + "".join(ROWS)).replace(
        "## Steps\n", "## Inventory\n\n~~~~\ncode\n~~~\n\n## Steps\n"
    ),
    "backticks in an info string": plan(
        "```python3 tools/x.py``` runs it.\n\n" + HEAD + "".join(ROWS)
    ),
    "comment opener in a code span": plan(
        "Never use `<!--` in a cell.\n\n" + HEAD + "".join(ROWS), "\n<!-- a comment -->\n"
    ),
    "numbered risks table": plan(HEAD + "".join(ROWS), RISKS),
}

CHANGES = {
    "notes table then a row": lambda t: t.replace("| 3 | Rank", NOTES + "| 3 | Rank", 1),
    "unclosed fence": lambda t: t.replace("## Steps\n", UNCLOSED, 1),
    "numbered risks table": lambda t: t + RISKS,
    "bad status": lambda t: t.replace("| closed |", "| done |", 1),
    "blocked by 'row 1'": lambda t: t.replace("| — | 1 |", "| — | row 1 |", 1),
    "blocked by '1 (CI)'": lambda t: t.replace("| — | 1, 2 |", "| — | 1 (CI) |", 1),
    "blocked by unknown row": lambda t: t.replace("| — | 1, 2 |", "| — | 7 |", 1),
    "duplicate row": lambda t: t.replace("| 2 | Score", "| 1 | Score", 1),
    "row number '3a'": lambda t: t.replace("| 3 | Rank", "| 3a | Rank", 1),
    "short row": lambda t: t.replace(" | u | none | open | — | 1 |", " | open | — | 1 |", 1),
    "notes table in Steps": lambda t: (
        t + "\n### Notes\n\n| Note | Detail |\n| --- | --- |\n| a | b |\n"
    ),
    "fenced Steps heading": lambda t: t + "\n## Notes\n\n```\n## Steps\n```\n",
    "empty second Steps": lambda t: t + "\n## Steps\n\n",
    "row in a comment": lambda t: (
        t + "<!--\n| 4 | Hidden | t | standard | u | none | open | — | — |\n-->\n"
    ),
    "row without pipe": lambda t: t + "4 | Late | t | standard | u | none | open | — | — |\n",
    "row in no part": lambda t: t.replace("| P | s | 1, 2 |", "| P | s | 1 |", 1),
    "Steps renamed": lambda t: t.replace("## Steps\n", "## The steps\n", 1),
    "escaped pipe": lambda t: t.replace("Score", "Score a \\| b", 1),
    "indented row": lambda t: t.replace("| 2 | Score", "  | 2 | Score", 1),
    "second Steps with rows": lambda t: (
        t + "\n## Steps\n\n" + HEAD + "| 5 | Extra | t | standard | u | none | open | — | — |\n"
    ),
    "no Blocked by column": lambda t: without_last_column(t),
}


@dataclass
class Outcome:
    """What one version of the tools printed and wrote for one plan."""

    plan_check: tuple[int, str]
    plan_page: str
    report_check: int
    report_headline: str
    map_check: int


class Comparison:
    """Runs two versions of the tools on the same plans and lists where they differ."""

    def __init__(self, old: Path, new: Path) -> None:
        self.old, self.new = old.resolve(), new.resolve()

    @staticmethod
    def _run(tools: Path, name: str, root: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(tools / name), "--root", str(root), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def _headline(self, tools: Path, root: Path) -> str:
        """Return the first line of the report that *tools* write, or ``""`` when refused."""
        self._run(tools, "report.py", root, "write")
        written = sorted((root / "docs" / "reports").glob("*-run.md"))
        return written[0].read_text().split("\n", 1)[0] if written else ""

    def outcome(self, tools: Path, text: str) -> Outcome:
        """Return what *tools* do with the plan *text*."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "docs" / "plan").mkdir(parents=True)
            (root / "docs" / "plan" / "PLAN.md").write_text(text)
            (root / "CLAUDE.md").write_text("## The end goal\n\n> The goal.\n")
            checked = self._run(tools, "plan_map.py", root, "check")
            messages = checked.stdout + checked.stderr
            for new, old in REWORDED.items():
                messages = messages.replace(new, old)
            self._run(tools, "plan_map.py", root, "build")
            page = root / "docs" / "notebook" / "plan.html"
            return Outcome(
                (checked.returncode, messages),
                page.read_text() if page.is_file() else "",
                self._run(tools, "report.py", root, "check").returncode,
                self._headline(tools, root),
                self._run(tools, "notebook.py", root, "check").returncode,
            )

    def differences(self, text: str) -> list[str]:
        """Return how the two versions differ on one plan."""
        old, new = self.outcome(self.old, text), self.outcome(self.new, text)
        found = []
        if old.plan_check != new.plan_check:
            found.append(f"plan page check: exit {old.plan_check[0]} -> {new.plan_check[0]}")
        if old.plan_page != new.plan_page:
            found.append("plan page: the written page differs")
        if old.report_check != new.report_check:
            found.append(f"report check: exit {old.report_check} -> {new.report_check}")
        elif old.report_headline != new.report_headline:
            found.append(f"report: '{old.report_headline}' -> '{new.report_headline}'")
        if old.map_check != new.map_check:
            found.append(f"research map check: exit {old.map_check} -> {new.map_check}")
        return found


# The changes whose effect on each tool is intended. The plan page now ignores a row in a
# comment and names a row without its pipe, a second Steps section with rows, a table of
# steps under another heading and a fence that is never closed. The report refuses each of
# those and a row it cannot read, and it counts a row after another table inside Steps.
PLAN_PAGE_CHANGES = {
    "row in a comment",
    "row without pipe",
    "second Steps with rows",
    "Steps renamed",
    "unclosed fence",
}
# An indented row is the earlier fix of 44452f3: the report of 80f9a33 skipped it.
REPORT_CHANGES = PLAN_PAGE_CHANGES | {
    "bad status",
    "duplicate row",
    "row number '3a'",
    "short row",
    "indented row",
    "notes table then a row",
}


def explained(line: str, picked: list[str]) -> bool:
    """Return whether one of the intended changes accounts for a difference."""
    if line.startswith("research map"):
        return True
    wanted = PLAN_PAGE_CHANGES if line.startswith("plan page") else REPORT_CHANGES
    return bool(wanted & set(picked))


def main() -> int:
    """Print the differences on the review's cases and on the fuzzed plans."""
    comparison = Comparison(Path(sys.argv[1]), Path(sys.argv[2]))
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 200
    print("== The cases that the review named")
    for name, text in REVIEW_CASES.items():
        print(f"{name}: {'; '.join(comparison.differences(text)) or 'same'}")
    print(f"\n== {count} plans, each made by one to three random changes")
    chance = random.Random(20261212)
    tally: dict[str, int] = {}
    unexplained: list[str] = []
    base = plan(HEAD + "".join(ROWS))
    for _ in range(count):
        text, picked = base, sorted(chance.sample(sorted(CHANGES), chance.randint(1, 3)))
        for name in picked:
            text = CHANGES[name](text)
        found = comparison.differences(text)
        for line in found:
            tool = line.split(":", 1)[0]
            tally[tool] = tally.get(tool, 0) + 1
            if not explained(line, picked):
                unexplained.append(f"{line}  [{', '.join(picked)}]")
        tally["plans with no difference"] = tally.get("plans with no difference", 0) + (not found)
    for line, number in sorted(tally.items()):
        print(f"{number:4d}  {line}")
    print(f"\n== Differences that no intended change explains: {len(unexplained)}")
    for line in unexplained:
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
