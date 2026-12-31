"""Tests of tasks: the user approves a task, and an agent decides inside it and records it.

A plan may hold a table ``## Tasks``. The user approves each task with its endpoint, and
accepts it when it has reached that endpoint (``tools/tasks.py``, sequencing.md 5.8). Inside
an approved task an agent registers, rewords and drops rows, and changes a frozen value, a
committed check or a file outside the folders of the task, without the user. Each of these
decisions leaves an entry in ``docs/plan/task-log.jsonl``, and the acceptance of the task
shows the entries to the user.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import filing
from approving import USER, as_user, sign_all
from tools_python import PYTHON

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import approvals  # noqa: E402
import approve  # noqa: E402
import check_locks  # noqa: E402
import step_record  # noqa: E402
import tasks  # noqa: E402

PLAN = Path("docs") / "plan" / "PLAN.md"
README = Path("docs") / "plan" / "README.md"
STEPS = Path("docs") / "plan" / "steps"
FROZEN = "docs/plan/frozen/x.yaml"
OTHER_FROZEN = "docs/plan/frozen/y.yaml"
CHECK = "tests/test_scorer.py"
NAMED_CHECK = "tests/test_table.py"
NO_TERMINAL = "runs in a terminal of the user"

TASKS = """\
## Tasks

| # | Task | Endpoint | Folders | Budget | Checks | Frozen |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | The scorer is measured | A table with the error of each of the 12 systems \
| `src/scorer`, `tests` | 2 hours on this machine | `tests/test_table.py` \
| `docs/plan/frozen/x.yaml` |
| 2 | Two methods are compared | One figure that ranks method A and method B \
| `src/compare` | 1 hour on this machine | — | — |

"""
HEADER = (
    "| # | Step | Done when | Kind | Importance | Status | Touches | Blocked by | Task |\n"
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
)
ROW = "| {n} | Step {n} | `true` | {kind} | important | open | `{touches}` | {by} | {task} |\n"
ROWS = (
    (3, "exploratory", "src/scorer/a", "—", 1),
    (4, "exploratory", "src/scorer/b", "3", 1),
    (5, "reportable", "src/compare", "3", 2),
)
REGISTRATION = """\
### Row {n} — Step {n}

#### Investigation

Run the scorer on the 12 systems of the fixture.

#### Assumptions

A1. The reference values are in kcal/mol (P3). False when the header states another unit.

#### Expected outcome

At least 10 of the 12 systems fall within 0.5 kcal/mol.

#### What each outcome will mean

| Outcome | What it means | Consequence for the plan |
| --- | --- | --- |
| As expected | The scorer is usable | The next row starts |
| Contrary to the expectation | The scorer disagrees with the table | The next row waits |
| Undecided | The run did not finish | The step is repeated |

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | 30 minutes on this machine, no job | The bound is reached |
| Which system runs first | Any order of the 12 | A system outside the fixture is needed |

"""


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def commit(repo: Path, message: str = "work") -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message, "--allow-empty")


def plan_text(rows: tuple[tuple[int, str, str, str, int], ...] = ROWS) -> str:
    table = "".join(
        ROW.format(n=n, kind=k, touches=t, by=by, task=task) for n, k, t, by, task in rows
    )
    registrations = "".join(REGISTRATION.format(n=row[0]) for row in rows)
    return (
        "# Global plan\n\nStatus: draft\nApproved by: —\n\n"
        f"{TASKS}## Steps\n\n{HEADER}{table}\n## Registrations\n\n{registrations}"
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A project whose plan states two tasks and three rows, and that nobody approved yet."""
    git(tmp_path, "init", "-q", "-b", "main")
    for folder in ("docs/plan/frozen", "docs/plan/steps", "src/scorer", "src/other", "tests"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / README).write_text(
        "# Plan\n\nRows in work at once: 3\n\n## Decision log\n\n| Date | Decision | Why |\n"
        "| --- | --- | --- |\n"
    )
    (tmp_path / FROZEN).write_text("cutoff: 1\n")
    (tmp_path / OTHER_FROZEN).write_text("cutoff: 9\n")
    (tmp_path / CHECK).write_text("def test_scorer():\n    assert True\n")
    (tmp_path / NAMED_CHECK).write_text("def test_table():\n    assert True\n")
    (tmp_path / "src" / "other" / "a.py").write_text("x = 1\n")
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "p"\n')
    (tmp_path / ".gitattributes").write_text(
        f"{approvals.FILE} merge=union\n{approvals.LOG} merge=union\n"
    )
    (tmp_path / PLAN).write_text(plan_text())
    git(tmp_path, "config", "user.name", USER)
    commit(tmp_path, "init")
    return tmp_path


@pytest.fixture
def approved(repo: Path) -> Path:
    """The same project once the user has approved its plan, and with it the two tasks."""
    sign_all(repo)
    commit(repo, "the user approved the plan")
    return repo


def tool(name: str, repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run a tool as an agent does: with no terminal."""
    command = [PYTHON, str(ROOT / "tools" / name), "--root", str(repo), *args]
    return subprocess.run(
        command, cwd=repo, capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL
    )


def ok(name: str, repo: Path, *args: str) -> str:
    done = tool(name, repo, *args)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def refused(name: str, repo: Path, *args: str) -> str:
    done = tool(name, repo, *args)
    assert done.returncode == 1, done.stdout + done.stderr
    return done.stdout + done.stderr


def start(repo: Path, number: int) -> subprocess.CompletedProcess[str]:
    """Start row *number* from the plan, as `/work` does."""
    return tool("step_record.py", repo, "new", str(number), f"row{number}", "--from-plan")


def record_of(repo: Path, number: int) -> step_record.StepRecord:
    return step_record.StepRecords(repo).find(number)


def conclude(
    repo: Path,
    number: int,
    verdict: str = "confirmed",
    analysis: str = "",
    reported: str = "Reported values: none\n",
) -> None:
    """Write a result, a verdict and a consequence into the record of row *number*."""
    path = repo / STEPS / f"{number:02d}-row{number}.md"
    text = path.read_text()
    for old, new in (
        ("## Result\n", f"## Result\n\n10 of 12 within 0.5.\n\n{reported}"),
        ("Verdict: —", f"Verdict: {verdict}\n\n{analysis}".rstrip()),
        ("## Consequence for the plan\n", "## Consequence for the plan\n\nNone.\n"),
    ):
        assert old in text, old
        text = text.replace(old, new)
    path.write_text(text)
    assert record_of(repo, number).state == "awaiting acceptance"


def states(repo: Path) -> dict[int, str]:
    held = tasks.Tasks(repo)
    return {number: held.state(number) for number in held.table}


def logged(repo: Path, what: str) -> list[approvals.Item]:
    found = approvals.Entries(repo, approvals.LOG).find(what)
    return [item for _, item in found][::-1]


def waiting(repo: Path) -> str:
    return tool("approve.py", repo).stdout


# -- what the user approves --------------------------------------------------------------


def test_the_user_approves_the_tasks_of_a_plan_and_no_row_of_them(repo: Path) -> None:
    """One approval covers the plan and each task with its endpoint, folders and budget."""
    assert states(repo) == {1: "not approved", 2: "not approved"}
    refusal = start(repo, 3)
    assert refusal.returncode == 1 and not (repo / STEPS / "03-row3.md").exists()
    listed = sign_all(repo)
    assert "with 2 task(s), 0 row(s) outside the tasks" in listed
    assert "task 1: new, never approved before" in listed
    held = approvals.of(repo)
    assert sorted(item["task"] for _, item in held.find("task")) == [1, 2]
    assert held.latest("row") is None and held.latest("record") is None
    item = held.latest("task", task=1) or {}
    assert item["cells"]["endpoint"].startswith("A table with the error")
    assert sorted(item["rows"]) == ["3", "4"], "the entry holds the rows as the user read them"
    assert states(repo) == {1: "in work", 2: "in work"}
    assert "Nothing waits for the user's approval" in waiting(repo)


@pytest.mark.adversarial
def test_an_agent_cannot_approve_a_task_with_a_command_or_a_line(repo: Path) -> None:
    for args in (("step_record.py", "approve", "plan"), ("approve.py", "sign", "all")):
        assert NO_TERMINAL in refused(args[0], repo, *args[1:])
    plan = repo / PLAN
    plan.write_text(plan.read_text().replace("Status: draft\nApproved by: —", "Status: approved"))
    assert states(repo) == {1: "not approved", 2: "not approved"}
    said = refused("step_record.py", repo, "new", "3", "row3", "--from-plan")
    assert "task 1 is not approved as it now reads" in said


def test_a_changed_task_waits_for_the_user_and_a_changed_row_does_not(approved: Path) -> None:
    """The text of a task is what the user approved; its rows are the agent's to change."""
    plan = approved / PLAN
    text = plan.read_text()
    plan.write_text(text.replace("At least 10 of the 12", "At least 9 of the 12"))
    assert states(approved)[1] == "in work", "a reworded row leaves the task approved"
    assert start(approved, 3).returncode == 0

    plan.write_text(plan.read_text().replace("2 hours on this machine", "2 days on the cluster"))
    assert states(approved) == {1: "not approved", 2: "in work"}
    assert "task 1 is not approved as it now reads" in refused(
        "tasks.py", approved, "drop", "4", "--reason", "x"
    )
    listed = waiting(approved)
    assert "Task 1 as it now reads" in listed
    assert "task 1: changed since its last approval (budget)" in listed
    sign_all(approved)
    assert states(approved)[1] == "in work"


# -- what an agent decides inside a task, and the entry that each decision leaves ------------


def test_the_tool_locks_the_registration_of_a_row_inside_an_approved_task(approved: Path) -> None:
    """No person approves the registration: the tool locks it before the work and logs it."""
    done = start(approved, 3)
    assert done.returncode == 0, done.stdout
    record = record_of(approved, 3)
    assert record.approved and record.state == "open" and record.task == 1
    assert "task 1 of the approved plan" in record.field("Approved by")
    locks = logged(approved, "register")
    assert [(item["task"], item["row"]) for item in locks] == [(1, 3)]
    assert locks[0]["registered"] == record.field("Registered") == record.registration_hash()
    assert tool("step_record.py", approved, "check").returncode == 0
    assert "Nothing waits for the user's approval" in waiting(approved)
    terminal = as_user(
        [PYTHON, str(ROOT / "tools" / "step_record.py"), "--root", str(approved), "approve", "3"],
        approved,
    )
    assert terminal.returncode == 1 and "the user approves the task" in terminal.stdout


@pytest.mark.adversarial
def test_a_registration_that_changes_after_its_lock_fails_the_check(approved: Path) -> None:
    """The expectation is fixed before the work, by the tool and not by a person."""
    assert start(approved, 3).returncode == 0
    commit(approved, "row 3 starts")
    path = approved / STEPS / "03-row3.md"
    path.write_text(path.read_text().replace("At least 10 of the 12", "At least 2 of the 12"))
    said = refused("step_record.py", approved, "check", "--staged")
    assert "03-row3.md" in said
    again = refused("step_record.py", approved, "register", "3")
    assert "not locked" in again, "a record that is approved is not locked a second time"


def test_a_row_that_an_agent_adds_to_an_approved_task_starts_without_the_user(
    approved: Path,
) -> None:
    plan = approved / PLAN
    text = plan.read_text()
    row = ROW.format(n=6, kind="exploratory", touches="src/scorer/c", by="—", task=1)
    plan.write_text(text.replace("\n## Registrations\n\n", f"{row}\n## Registrations\n\n"))
    plan.write_text(plan.read_text() + REGISTRATION.format(n=6))
    assert start(approved, 6).returncode == 0
    assert record_of(approved, 6).state == "open"
    assert "Nothing waits for the user's approval" in waiting(approved)
    assert "Rows added since your approval: row 6" in ok("tasks.py", approved, "report", "1")

    stray = ROW.format(n=7, kind="exploratory", touches="src/scorer/d", by="—", task=9)
    plan.write_text(plan.read_text().replace(row, row + stray))
    assert "names task 9" in refused("tasks.py", approved)


def test_a_row_starts_after_a_concluded_row_of_its_task_whatever_the_verdict(
    approved: Path,
) -> None:
    """Nobody accepts a row inside a task, so a result does not wait for a person."""
    assert start(approved, 3).returncode == 0
    waits = start(approved, 4)
    assert waits.returncode == 1 and "row 3" in waits.stdout
    conclude(approved, 3, "contradicted")
    assert start(approved, 4).returncode == 0
    other = start(approved, 5)
    assert other.returncode == 1, "a row of another task waits until task 1 is accepted"


@pytest.mark.adversarial
def test_a_dead_end_inside_a_task_starts_no_row_that_waits_for_it(approved: Path) -> None:
    assert start(approved, 3).returncode == 0
    conclude(approved, 3, "contradicted", "Reaches the end goal: no, the signal is absent.")
    assert start(approved, 4).returncode == 1


def test_an_agent_drops_a_row_with_a_reason_that_the_user_reads_at_the_acceptance(
    approved: Path,
) -> None:
    assert "--reason states why" in refused("tasks.py", approved, "drop", "4")
    ok("tasks.py", approved, "drop", "4", "--reason", "The fixture has no second set")
    assert (
        "| 4 | Step 4 | `true` | exploratory | important | dropped |"
        in (approved / PLAN).read_text()
    )
    assert [(item["row"], item["reason"]) for item in logged(approved, "drop")] == [
        (4, "The fixture has no second set")
    ]
    assert tool("step_record.py", approved, "check").returncode == 0
    report = ok("tasks.py", approved, "report", "1")
    assert "row 4, dropped: Step 4" in report and "reason: The fixture has no second set" in report
    assert "is dropped already" in refused("tasks.py", approved, "drop", "4", "--reason", "x")


@pytest.mark.adversarial
def test_a_row_that_is_dropped_by_an_edit_of_the_plan_fails_the_check(approved: Path) -> None:
    """The reason is the record, so a row that vanishes without one does not pass."""
    plan = approved / PLAN
    plan.write_text(
        plan.read_text().replace("| open | `src/scorer/b` |", "| dropped | `src/scorer/b` |")
    )
    said = refused("step_record.py", approved, "check")
    assert "row 4 of task 1 is dropped" in said and "tasks.py drop" in said


def in_work(approved: Path) -> None:
    """Start row 3 on a branch of its own, as a row in work is."""
    assert start(approved, 3).returncode == 0
    commit(approved, "row 3 starts")
    git(approved, "switch", "-qc", "step/3")


def test_a_frozen_value_changes_inside_a_task_once_the_reason_is_recorded(approved: Path) -> None:
    """The task names the file, so the agent decides, and the entry holds what it did."""
    in_work(approved)
    (approved / FROZEN).write_text("cutoff: 2\n")
    readme = approved / README
    readme.write_text(readme.read_text() + "| 2026-01-02 | cutoff: 1 to 2 | measured again |\n")
    git(approved, "add", "-A")
    assert "tasks.py note" in refused("check_frozen.py", approved, "--staged")

    ok("tasks.py", approved, "note", FROZEN, "--row", "3", "--reason", "The cutoff was measured")
    assert tool("check_frozen.py", approved, "--staged").returncode == 1, "the log is not staged"
    git(approved, "add", "-A")
    assert tool("check_frozen.py", approved, "--staged").returncode == 0
    item = logged(approved, "change")[0]
    assert (item["task"], item["row"], item["path"]) == (1, 3, FROZEN)
    assert item["before"] != item["after"] and item["reason"] == "The cutoff was measured"
    assert "Nothing waits for the user's approval" in waiting(approved)

    (approved / FROZEN).write_text("cutoff: 3\n")
    git(approved, "add", "-A")
    assert tool("check_frozen.py", approved, "--staged").returncode == 1, "the entry names 2"
    commit(approved, "cutoff 3, not recorded")
    assert tool("check_frozen.py", approved, "--base", "main").returncode == 1
    report = ok("tasks.py", approved, "report", "1")
    assert f"{FROZEN} (" in report and "row 3): The cutoff was measured" in report


def test_a_task_names_files_and_folders_and_nothing_else() -> None:
    cells = {
        "checks": "`.github/workflows/`, `tests/test_table.py`",
        "frozen": "`docs/plan/frozen/x.yaml`",
    }
    task = tasks.Task(1, cells)
    for own in (".github/workflows/ci.yml", NAMED_CHECK, FROZEN):
        assert task.names(own), own
    for other in (CHECK, OTHER_FROZEN, ".github/dependabot.yml"):
        assert not task.names(other), other
    assert any(check_locks.covers(one, ".github/workflows/ci.yml") for one in task.checks)
    assert not tasks.Task(2, {"checks": "`.`", "frozen": "—"}).names(NAMED_CHECK)


def other_cutoff(approved: Path) -> None:
    """Change the frozen file that task 1 does not name, with its row of the decision log."""
    (approved / OTHER_FROZEN).write_text("cutoff: 8\n")
    readme = approved / README
    readme.write_text(readme.read_text() + "| 2026-01-02 | cutoff: 9 to 8 | measured again |\n")


@pytest.mark.adversarial
def test_a_frozen_value_that_the_task_does_not_name_waits_for_the_user(approved: Path) -> None:
    """Inside a task the agent decides on the frozen files that the task names, and on no other."""
    in_work(approved)
    other_cutoff(approved)
    why = "The second cutoff was measured"
    said = ok("tasks.py", approved, "note", OTHER_FROZEN, "--row", "3", "--reason", why)
    assert f"Task 1 does not name {OTHER_FROZEN}" in said and "approve.py" in said
    git(approved, "add", "-A")
    assert tool("check_frozen.py", approved, "--staged").returncode == 1
    item = logged(approved, "change")[0]
    assert (item["task"], item["asked_in"], item["path"]) == (0, 1, OTHER_FROZEN)
    assert f"A change of {OTHER_FROZEN}" in waiting(approved)
    assert f"{OTHER_FROZEN} (it waits for you): {why}" in ok("tasks.py", approved, "report", "1")

    sign_all(approved)
    git(approved, "add", "-A")
    assert tool("check_frozen.py", approved, "--staged").returncode == 0
    assert f"{OTHER_FROZEN} (you allowed it): {why}" in ok("tasks.py", approved, "report", "1")


@pytest.mark.adversarial
def test_an_entry_that_claims_the_task_for_a_file_it_does_not_name_allows_nothing(
    approved: Path,
) -> None:
    """The check reads what the approved task names, and not what an entry says of itself."""
    in_work(approved)
    other_cutoff(approved)
    held = tasks.Tasks(approved)
    item = {
        "what": tasks.CHANGE,
        "task": 1,
        "hash": held.table[1].hash,
        "row": 3,
        "path": OTHER_FROZEN,
        "before": tasks.content_hash(b"cutoff: 9\n"),
        "after": tasks.content_hash(b"cutoff: 8\n"),
        "reason": "The second cutoff was measured",
    }
    held.log.append([item], approvals.TOOL)
    git(approved, "add", "-A")
    assert tool("check_frozen.py", approved, "--staged").returncode == 1
    assert "Nothing waits for the user's approval" in waiting(approved)


def test_a_check_that_the_task_names_changes_and_any_other_waits_for_the_user(
    approved: Path,
) -> None:
    """The user approved the task with the checks that it names, and with no other check."""
    in_work(approved)
    (approved / NAMED_CHECK).write_text("def test_table():\n    assert 1\n")
    git(approved, "add", "-A")
    assert tool("check_locks.py", approved, "--staged").returncode == 0, "the task names it"

    (approved / CHECK).write_text("def test_scorer():\n    assert 1\n")
    git(approved, "add", "-A")
    assert "tasks.py note" in refused("check_locks.py", approved, "--staged")
    said = ok("tasks.py", approved, "note", CHECK, "--reason", "The assertion was wrong")
    assert f"Task 1 does not name {CHECK}" in said
    git(approved, "add", "-A")
    assert tool("check_locks.py", approved, "--staged").returncode == 1, (
        "the user has not allowed it"
    )
    sign_all(approved)
    git(approved, "add", "-A")
    assert tool("check_locks.py", approved, "--staged").returncode == 0


def test_a_looser_setting_of_the_checks_inside_a_task_waits_for_the_user(approved: Path) -> None:
    """``pyproject.toml`` is a committed check only where it sets how strict the checks are."""
    in_work(approved)
    pyproject = approved / "pyproject.toml"
    pyproject.write_text(pyproject.read_text() + "\n[tool.other]\nx = 1\n")
    said = ok("tasks.py", approved, "note", "pyproject.toml", "--reason", "Another tool is set up")
    assert "does not name" not in said and "belongs to task 1" in said
    pyproject.write_text(pyproject.read_text() + "\n[tool.mypy]\nstrict = false\n")
    said = ok("tasks.py", approved, "note", "pyproject.toml", "--reason", "mypy is too strict")
    assert "Task 1 does not name pyproject.toml" in said


def test_a_file_outside_the_folders_of_the_task_needs_a_recorded_reason(approved: Path) -> None:
    in_work(approved)
    (approved / "src" / "scorer" / "a.py").write_text("x = 1\n")
    commit(approved, "inside the folders")
    assert tool("step_record.py", approved, "check", "--base", "main").returncode == 0
    (approved / "src" / "other" / "a.py").write_text("x = 2\n")
    git(approved, "add", "-A")
    said = refused("step_record.py", approved, "check", "--staged")
    assert "src/other/a.py changed" in said and "tasks.py note" in said
    ok("tasks.py", approved, "note", "src/other/a.py", "--reason", "The scorer imports it")
    git(approved, "add", "-A")
    assert tool("step_record.py", approved, "check", "--staged").returncode == 0
    commit(approved, "outside, recorded")
    assert tool("step_record.py", approved, "check", "--base", "main").returncode == 0
    assert "src/other/a.py" in ok("tasks.py", approved, "report", "1")


@pytest.mark.adversarial
def test_outside_every_task_a_recorded_change_waits_for_the_user(approved: Path) -> None:
    """No task is in work, so the agent's own record is a request and allows nothing."""
    (approved / FROZEN).write_text("cutoff: 2\n")
    readme = approved / README
    readme.write_text(readme.read_text() + "| 2026-01-02 | cutoff: 1 to 2 | measured again |\n")
    said = ok("tasks.py", approved, "note", FROZEN, "--reason", "The cutoff was measured")
    assert "No task is in work" in said
    git(approved, "add", "-A")
    assert tool("check_frozen.py", approved, "--staged").returncode == 1
    assert f"A change of {FROZEN}" in waiting(approved)
    sign_all(approved)
    git(approved, "add", "-A")
    assert tool("check_frozen.py", approved, "--staged").returncode == 0


def test_a_task_that_an_agent_stops_waits_for_the_user(approved: Path) -> None:
    """A used-up budget and an endpoint that cannot be reached are the user's to decide."""
    assert start(approved, 3).returncode == 0
    assert "--because is `budget` or `endpoint`" in refused("tasks.py", approved, "stop", "1")
    why = ("--because", "budget", "--reason", "Row 3 used the 2 hours and has no result")
    ok("tasks.py", approved, "stop", "1", *why)
    assert states(approved) == {1: "stopped", 2: "in work"}
    assert "task 1 was stopped" in refused("tasks.py", approved, "drop", "4", "--reason", "x")
    listed = waiting(approved)
    assert "Task 1 was stopped, because its budget is used up: Row 3 used the 2 hours" in listed
    sign_all(approved)
    assert states(approved)[1] == "in work"
    assert "It was stopped once" in ok("tasks.py", approved, "report", "1")


# -- the endpoint: what the user reads, and what the acceptance covers -------------------------


def at_endpoint(approved: Path) -> Path:
    """Bring task 1 to its endpoint: row 3 has a result, and row 4 is dropped."""
    assert start(approved, 3).returncode == 0
    conclude(approved, 3, "contradicted")
    ok("tasks.py", approved, "drop", "4", "--reason", "The fixture has no second set")
    ok("tasks.py", approved, "end", "1")
    return approved


def test_a_task_ends_when_each_row_is_concluded_or_dropped(approved: Path) -> None:
    assert start(approved, 3).returncode == 0
    said = refused("tasks.py", approved, "end", "1")
    assert "03-row3.md is open" in said and "row 4 has no step record" in said
    conclude(approved, 3)
    ok("tasks.py", approved, "drop", "4", "--reason", "The fixture has no second set")
    ok("tasks.py", approved, "end", "1")
    assert states(approved) == {1: "at its endpoint", 2: "in work"}
    assert "is at its endpoint" in refused("step_record.py", approved, "register", "3")


ERROR_SCRIPT = "src/scorer/error.py"
ERROR_OUTPUT = "results/out.txt"


def reported(value: str) -> str:
    """Return the table of a record that reports one number, with the command that prints it."""
    return (
        "### Reported values\n\n| Name | What it is | Value | Command | Reads |\n"
        "| --- | --- | --- | --- | --- |\n"
        f"| error | The mean error | {value} | `python3 {ERROR_SCRIPT} {ERROR_OUTPUT}` "
        f"| `{ERROR_OUTPUT}` |\n"
    )


def measure(repo: Path) -> None:
    """Write the script and the recorded output from which the number of row 3 comes."""
    (repo / "results").mkdir(exist_ok=True)
    (repo / ERROR_OUTPUT).write_text("0.40 0.42\n")
    (repo / ERROR_SCRIPT).write_text(
        "import sys\n\nvalues = [float(word) for word in open(sys.argv[1]).read().split()]\n"
        'print(f"error = {sum(values) / len(values):.2f}")\n'
    )


def restate(repo: Path, old: str, new: str) -> None:
    """Change the number that the record of row 3 reports, as its author."""
    path = repo / STEPS / "03-row3.md"
    assert f"| {old} |" in path.read_text()
    path.write_text(path.read_text().replace(f"| {old} |", f"| {new} |"))


@pytest.mark.adversarial
def test_a_task_is_not_at_its_endpoint_while_a_reported_number_is_not_shown(
    approved: Path,
) -> None:
    """The user accepts a task as a whole, so its endpoint computes each number again (4.4)."""
    assert start(approved, 3).returncode == 0
    ok("tasks.py", approved, "drop", "4", "--reason", "The fixture has no second set")
    measure(approved)
    conclude(approved, 3, reported="")
    assert "holds no table under `### Reported values`" in refused("tasks.py", approved, "end", "1")
    record = approved / STEPS / "03-row3.md"
    record.write_text(
        record.read_text().replace("within 0.5.\n", f"within 0.5.\n\n{reported('0.14')}")
    )
    said = refused("tasks.py", approved, "end", "1")
    assert "the record reports 0.14, and its command prints 0.41" in said
    assert states(approved)[1] == "in work"
    restate(approved, "0.14", "0.41")
    ok("tasks.py", approved, "end", "1")
    assert states(approved)[1] == "at its endpoint"


@pytest.mark.adversarial
def test_the_user_is_offered_no_task_whose_number_changed_after_its_endpoint(
    approved: Path,
) -> None:
    """A number that is restated after ``end`` holds the task back, and the list says why."""
    assert start(approved, 3).returncode == 0
    ok("tasks.py", approved, "drop", "4", "--reason", "The fixture has no second set")
    measure(approved)
    conclude(approved, 3, reported=reported("0.41"))
    ok("tasks.py", approved, "end", "1")
    assert "Task 1 at its endpoint" in waiting(approved)

    restate(approved, "0.41", "0.14")
    listed = waiting(approved)
    assert "Task 1 at its endpoint" not in listed
    assert "NOTE task 1 is at its endpoint and is not offered for acceptance" in listed
    assert "the record reports 0.14, and its command prints 0.41" in listed
    assert "Task 1 at its endpoint" not in sign_all(approved)
    assert states(approved)[1] == "at its endpoint", "nothing was accepted"
    assert record_of(approved, 3).state == "awaiting acceptance"

    restate(approved, "0.14", "0.41")
    assert "Task 1 at its endpoint" in sign_all(approved)
    assert states(approved)[1] == "accepted" and record_of(approved, 3).state == "closed"


def test_the_hook_of_the_question_runs_no_command_of_a_record(approved: Path) -> None:
    """``ask`` computes the numbers. The hook has seconds, and it matches the hash of the record."""
    assert start(approved, 3).returncode == 0
    ok("tasks.py", approved, "drop", "4", "--reason", "The fixture has no second set")
    measure(approved)
    script = approved / ERROR_SCRIPT
    script.write_text(script.read_text() + 'open("results/ran.txt", "a").write("ran\\n")\n')
    conclude(approved, 3, reported=reported("0.41"))
    ok("tasks.py", approved, "end", "1")

    def ran() -> int:
        return len((approved / "results" / "ran.txt").read_text().splitlines())

    before = ran()
    said = ok("approve.py", approved, "ask", "all")
    question = said[said.index("Do you approve") :].rstrip("\n")
    assert ran() == before + 1, "`ask` computed the number again"
    request = approve.Request.matching(approved, question)
    assert request is not None and "Task 1 at its endpoint" in request.chosen[0].label
    assert ran() == before + 1, "the hook ran the command of a record"

    restate(approved, "0.41", "0.14")
    assert approve.Request.matching(approved, question) is None, "the record changed"
    assert ran() == before + 1


@pytest.mark.adversarial
def test_a_reportable_row_of_a_task_needs_the_number_of_a_second_agent(approved: Path) -> None:
    """Inside a task no user reads a row, so the second computation is asked at the endpoint."""
    assert start(approved, 3).returncode == 0
    conclude(approved, 3)
    assert start(approved, 5).returncode == 0
    (approved / "src" / "compare").mkdir()
    measure(approved)
    path = approved / STEPS / "05-row5.md"
    conclude(approved, 5, reported=reported("0.41"))
    assert path.is_file()
    said = refused("tasks.py", approved, "end", "2")
    assert "no `result-verifier` has computed it from the present files" in said
    done = filing.file_numbers(approved, 5, {"error": "0.41"}, by="verifier-1")
    assert done.returncode == 0, done.stdout + done.stderr
    ok("tasks.py", approved, "end", "2")


def test_the_acceptance_of_a_task_shows_every_decision_and_closes_its_records(
    approved: Path,
) -> None:
    """One acceptance per task: the user reads the rows, the drops and the recorded changes."""
    at_endpoint(approved)
    assert record_of(approved, 3).state == "awaiting acceptance"
    listed = waiting(approved)
    assert "Task 1 at its endpoint: The scorer is measured. 2 row(s), of which 1 dropped" in listed
    assert "results: 1 contradicted" in listed
    assert "row 3, contradicted: Step 3 (03-row3.md)" in listed
    assert "expected: At least 10 of the 12 systems fall within 0.5 kcal/mol." in listed
    assert "row 4, dropped: Step 4" in listed and "The fixture has no second set" in listed
    assert NO_TERMINAL in refused("approve.py", approved, "sign", "all")

    sign_all(approved)
    assert states(approved) == {1: "accepted", 2: "in work"}
    record = record_of(approved, 3)
    assert record.state == "closed" and "with task 1" in record.field("Plan reviewed by")
    item = approvals.of(approved).latest("task-acceptance", task=1) or {}
    assert sorted(item["rows"]) == ["3"] and item["rows"]["3"]["verdict"] == "contradicted"
    kinds = {
        i["what"] for e in approvals.log(approved).entries if e.id in item["log"] for i in e.items
    }
    assert kinds == {"register", "drop", "end"}, "the acceptance names the entries that it covers"
    assert tool("step_record.py", approved, "check").returncode == 0
    assert start(approved, 5).returncode == 0, "a row of task 2 waited for the accepted row 3"


@pytest.mark.adversarial
def test_an_accepted_task_is_opened_again_only_by_the_user(approved: Path) -> None:
    at_endpoint(approved)
    sign_all(approved)
    plan = approved / PLAN
    row = ROW.format(n=6, kind="exploratory", touches="src/scorer/c", by="—", task=1)
    plan.write_text(
        plan.read_text().replace("\n## Registrations\n\n", f"{row}\n## Registrations\n\n")
    )
    plan.write_text(plan.read_text() + REGISTRATION.format(n=6))
    assert "task 1 is accepted" in refused(
        "step_record.py", approved, "new", "6", "row6", "--from-plan"
    )
    assert "Nothing waits for the user's approval" in waiting(approved)

    plan.write_text(plan.read_text().replace("each of the 12 systems", "each of the 24 systems"))
    assert "Task 1 was accepted, and its text has changed since" in waiting(approved)
    sign_all(approved)
    assert states(approved)[1] == "in work"
    assert start(approved, 6).returncode == 0


# -- the record cannot be taken back without it showing ---------------------------------------


@pytest.mark.adversarial
def test_an_entry_of_the_log_that_is_removed_or_changed_fails_the_check(approved: Path) -> None:
    assert start(approved, 3).returncode == 0
    ok("tasks.py", approved, "drop", "4", "--reason", "The fixture has no second set")
    commit(approved, "row 3 starts, row 4 is dropped")
    log = approved / approvals.LOG
    lines = log.read_text().splitlines()
    assert len(lines) == 2

    changed = json.loads(lines[1])
    changed["items"][0]["reason"] = "The user asked for it"
    for text in ("\n".join(lines[:1]) + "\n", "\n".join([lines[0], json.dumps(changed)]) + "\n"):
        log.write_text(text)
        assert record_of(approved, 3).state == "draft", "no entry counts while one is missing"
        git(approved, "add", "-A")
        said = refused("step_record.py", approved, "check", "--staged")
        assert approvals.LOG in said
    log.write_text("\n".join(lines) + "\n")
    git(approved, "add", "-A")
    assert tool("step_record.py", approved, "check", "--staged").returncode == 0
    assert record_of(approved, 3).state == "open"


@pytest.mark.adversarial
def test_an_agent_that_writes_the_lock_by_hand_registers_nothing(approved: Path) -> None:
    """A line of the record states the lock, and it counts only with the entry of the tool."""
    made = tool("step_record.py", approved, "new", "3", "row3", "--title", "Step 3")
    assert made.returncode == 0, made.stdout
    path = approved / STEPS / "03-row3.md"
    record = step_record.StepRecord.read(path).with_field("Status", "approved")
    record = record.with_field("Approved by", "task 1 of the approved plan, 2026-01-01")
    path.write_text(record.with_field("Registered", record.registration_hash()).text)
    read = record_of(approved, 3)
    assert read.states_approval and not read.approved and read.state == "draft"


# -- the two guards of files let an agent decide inside a task --------------------------------


def hook(repo: Path, name: str, path: str) -> dict[str, object]:
    event = {"tool_name": "Write", "tool_input": {"file_path": str(repo / path), "content": "x"}}
    env = {k: v for k, v in os.environ.items() if k not in ("UNFREEZE", "UNLOCK_CHECKS")}
    done = subprocess.run(
        [PYTHON, str(repo / ".claude" / "hooks" / name)],
        input=json.dumps({**event, "cwd": str(repo)}),
        cwd=repo,
        env={**env, "CLAUDE_PROJECT_DIR": str(repo)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout) if done.stdout else {}


def test_the_guards_let_an_agent_change_only_what_its_task_names(approved: Path) -> None:
    for folder in ("tools", ".claude/hooks"):
        shutil.copytree(ROOT / folder, approved / folder, ignore=shutil.ignore_patterns("*cache*"))
    commit(approved, "the tools")
    for name, path in (("guard_frozen.py", FROZEN), ("guard_checks.py", CHECK)):
        out = hook(approved, name, path)
        denied = '"deny"' in json.dumps(out)
        assert denied is (name == "guard_frozen.py"), (name, out)
    assert start(approved, 3).returncode == 0
    told = str(hook(approved, "guard_frozen.py", FROZEN).get("systemMessage"))
    assert "task 1" in told and "tasks.py note" in told, told
    assert hook(approved, "guard_checks.py", NAMED_CHECK) == {}, "the task names this check"
    for name, path in (("guard_frozen.py", OTHER_FROZEN), ("guard_checks.py", CHECK)):
        said = json.dumps(hook(approved, name, path))
        assert '"deny"' in said and "ask 1" in said and "does not name" in said, (name, said)


def test_a_plan_without_tasks_keeps_the_approval_of_each_row(repo: Path) -> None:
    plan = repo / PLAN
    text = plan.read_text().replace(TASKS, "")
    plan.write_text(
        "\n".join(
            line.rsplit("|", 2)[0] + "|" if line.startswith("|") else line
            for line in text.split("\n")
        )
    )
    assert "holds no table '## Tasks'" in ok("tasks.py", repo)
    assert "with 0 task(s), 3 row(s) outside the tasks" in sign_all(repo)
    assert start(repo, 3).returncode == 0
    assert record_of(repo, 3).task == 0
