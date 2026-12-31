"""Tests of tools/waiting.py: everything that waits on the user, in one list."""

import subprocess
import sys
from pathlib import Path

import pytest

from tools_python import PYTHON

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import step_record  # noqa: E402
import waiting  # noqa: E402

PLAN = Path("docs") / "plan" / "PLAN.md"
QUEUE = Path("docs") / "plan" / "queue.md"
TABLE = """\
## Steps

| # | Step | Done when | Kind | Importance | Status | Touches | Blocked by |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Set up the checks | `pytest -q` passes | setup | marginal | open | `tests/` | — |
| 2 | Rank the inputs | The ranking runs | exploratory | important | open | `src/rank` | 1 |
| 3 | Test the method | The table is written | reportable | important | open | `src/test` | 2 |

## Open decisions

| Decision | Blocks | Why it matters | Answer |
| --- | --- | --- | --- |
| Which baseline is used | 3 | The table compares against it | — |
| Which machine runs it | 2 | The budget depends on it | The laptop |
"""
REGISTRATION = """\
## Registrations

### Row 2 — The ranking separates the inputs

#### Investigation

Rank the 12 inputs with the current scorer.

#### Assumptions

A1. The inputs are the ones of the manifest. False when a hash differs.

#### Expected outcome

The top 3 of the ranking hold at least 2 of the 4 known inputs.

#### What each outcome will mean

| Outcome | What it means | Consequence for the plan |
| --- | --- | --- |
| As expected | The scorer separates them | Row 3 starts |
| Contrary to the expectation | The scorer does not | Row 3 waits |

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | 30 minutes on this machine | The bound is reached |
"""
QUEUE_TEXT = """\
# Task queue

| Id | Task | Found in | Blocks | Status |
| --- | --- | --- | --- | --- |
| Q1 | The loader drops a column | step/02 | row 3 | raised |
| Q2 | Rename the folder | step/02 | none | queued |
"""


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def tool(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PYTHON, str(ROOT / "tools" / "waiting.py"), "--root", str(repo), *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


def approve(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    done = subprocess.run(
        [PYTHON, str(ROOT / "tools" / "step_record.py"), "--root", str(repo), *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout
    return done


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A repository with a plan, a queue and one commit, so every line has a date."""
    git(tmp_path, "init", "-q")
    (tmp_path / "docs" / "plan" / "steps").mkdir(parents=True)
    head = "# Global plan\n\nStatus: draft\nApproved by: —\n\n"
    (tmp_path / PLAN).write_text(f"{head}{TABLE}\n{REGISTRATION}")
    (tmp_path / QUEUE).write_text(QUEUE_TEXT)
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "init")
    return tmp_path


def kinds(repo: Path) -> list[str]:
    """Return the kind of each item that waits, in the order that the tool prints them."""
    return [item.kind for item in waiting.Waiting(repo).items]


def test_an_unanswered_decision_waits_and_an_answered_one_does_not(project: Path) -> None:
    """A cell that states no answer is the only kind of decision that waits."""
    items = waiting.Waiting(project).items
    decisions = [item for item in items if item.kind == "A decision to take"]
    assert [item.what for item in decisions] == ["Which baseline is used"]
    assert decisions[0].blocks == "row 3, still open"
    assert decisions[0].age == "today"


def test_a_raised_queue_item_waits_and_a_queued_one_does_not(project: Path) -> None:
    """An agent raises an item when it blocks the work, and only the user may promote it."""
    items = [item for item in waiting.Waiting(project).items if "queue" in item.kind]
    assert [item.what for item in items] == ["Q1. The loader drops a column"]
    assert "planning session" in items[0].command


def test_marginal_work_waits_until_the_user_approves_its_breakdown(project: Path) -> None:
    """Until then the work counts as important, which costs it a review (change-scope.md 3.2)."""
    assert "Marginal work to approve" not in kinds(project)  # the plan is not approved yet
    approve(project, "approve", "plan", "--by", "A. Author")
    marked = [item for item in waiting.Waiting(project).items if item.kind.startswith("Marginal")]
    assert len(marked) == 0  # `approve plan` covers the marginal work that the plan holds

    text = (project / PLAN).read_text().replace("| 2 | Rank the inputs", "| 2 | Rank them")
    text = text.replace("exploratory | important", "exploratory | marginal")
    (project / PLAN).write_text(text)
    marked = [item for item in waiting.Waiting(project).items if item.kind.startswith("Marginal")]
    assert len(marked) == 1
    assert "approve breakdown --row 2" in marked[0].command


def test_a_row_waits_once_its_text_differs_from_the_text_the_user_approved(project: Path) -> None:
    """The row cannot lock a record until the user approves it again (sequencing.md 5.8)."""
    approve(project, "approve", "plan", "--by", "A. Author")
    assert "A row to approve" not in kinds(project)
    text = (project / PLAN).read_text().replace("at least 2 of the 4", "at least 1 of the 4")
    (project / PLAN).write_text(text)
    rows = [item for item in waiting.Waiting(project).items if item.kind == "A row to approve"]
    assert len(rows) == 1
    assert rows[0].blocks == "row 2, which cannot lock its record"

    approve(project, "approve", "row", "--row", "2", "--by", "A. Author")
    assert "A row to approve" not in kinds(project)


def test_a_record_that_awaits_acceptance_waits_and_names_what_it_frees(project: Path) -> None:
    """A record sits in that state until a person reads its analysis and accepts it (5.8)."""
    whole = (project / PLAN).read_text()
    closed = whole.replace("setup | marginal | open", "setup | marginal | closed")
    (project / PLAN).write_text(closed)
    approve(project, "approve", "plan", "--by", "A. Author")
    assert approve(project, "new", "2", "ranking", "--from-plan").returncode == 0
    record = project / step_record.FOLDER / "02-ranking.md"
    text = record.read_text().replace("## Result\n", "## Result\n\n```\n3 of 4 in the top 3\n```\n")
    text = text.replace("Verdict: —", "Verdict: confirmed")
    end = "## Consequence for the plan\n"
    record.write_text(text.replace(end, f"{end}\nRow 3 starts.\n"))
    waits = [item for item in waiting.Waiting(project).items if item.kind.startswith("A record")]
    assert len(waits) == 1
    assert waits[0].what == "02-ranking.md is confirmed"
    assert waits[0].blocks == "row 3"
    assert "accept 2" in waits[0].command
    assert waits[0].age == "not committed yet"


def test_the_oldest_item_comes_first_and_the_summary_names_it(project: Path) -> None:
    """A person who was away reads the list from the top (sequencing.md 5.8)."""
    old = subprocess.run(
        ["git", "log", "-1", "--format=%H"], cwd=project, capture_output=True, text=True
    )
    assert old.returncode == 0
    text = (project / PLAN).read_text().replace("| The laptop |", "| — |")
    (project / PLAN).write_text(text)
    git(project, "-c", "commit.gpgsign=false", "commit", "-aqm", "--date=2026-01-01T00:00:00")
    items = waiting.Waiting(project).items
    ages = [item.days for item in items]
    assert ages == sorted((day for day in ages if day is not None), reverse=True) + [
        day for day in ages if day is None
    ]
    assert "item(s) wait on the user" in waiting.Waiting(project).summary()


def test_a_project_with_nothing_waiting_says_so(tmp_path: Path) -> None:
    """A tool that prints a list of none says it in words, and exits 0."""
    git(tmp_path, "init", "-q")
    (tmp_path / "docs" / "plan").mkdir(parents=True)
    (tmp_path / PLAN).write_text("# Global plan\n\nStatus: draft\n")
    done = tool(tmp_path)
    assert done.returncode == 0
    assert done.stdout.strip() == "Nothing waits on the user."
    assert tool(tmp_path, "--summary").stdout.strip() == "Nothing waits on the user."


def test_the_tool_runs_on_a_folder_that_holds_no_plan(tmp_path: Path) -> None:
    """Every project reads the list, including one whose planning has not started."""
    done = tool(tmp_path)
    assert done.returncode == 0, done.stderr
    assert "Nothing waits" in done.stdout
