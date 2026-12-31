"""Tests of ``tools/tickets.py`` and of the guards in the worktrees that it makes.

Every command runs as a subprocess against a temporary repository, as an agent runs it.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest

import filing
from approving import adopt, as_user, typing_yes
from tools_python import PYTHON

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import approvals  # noqa: E402
import step_record  # noqa: E402
import tickets as module  # noqa: E402

REGISTRATION = """
#### Investigation

Run the method on the fixture.

#### Assumptions

A1. The fixture exists. False when it does not.

#### Expected outcome

The error is below 5.

#### What each outcome will mean

As expected: go on. Contrary: stop.

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | 10 minutes | The bound is reached |
"""
ROWS = (
    (1, "Method A is measured", "exploratory", "important", "`src/a`", "—"),
    (2, "Method B is measured", "exploratory", "important", "`src/b`", "—"),
    (3, "The methods are compared", "reportable", "important, load-bearing", "`src/c`", "1, 2"),
    (4, "Method A gets a setting", "exploratory", "important", "`src/a/x`", "—"),
    (5, "The data are imported", "setup", "—", "`data`", "—"),
)
NOTE = "docs/plan/handoffs"
CHECK = "tests/test_a.py"
# The real command needs uv and a whole project; tests/test_verify.py covers it. This one fails
# on the word "broken" in either form, and on the word "unfinished" in the full form only.
VERIFY = """import pathlib, sys
form = "fast" if sys.argv[1:] == ["--fast"] else "full"
assert form == "fast" or not sys.argv[1:]
if pathlib.Path(".local").is_dir():
    with open(".local/calls.txt", "a") as calls:
        calls.write(f"{form} {pathlib.Path.cwd().name}\\n")
words = ["broken"] if form == "fast" else ["broken", "unfinished"]
code = {str(p): p.read_text() for p in pathlib.Path("src").rglob("*.py")}
found = [name for name, text in code.items() if any(word in text for word in words)]
print("RESULT  FAIL: " + found[0] if found else "RESULT  PASS")
sys.exit(bool(found))
"""


def git(folder: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
        cwd=folder,
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout


def ticket(
    repo: Path, *args: str, path: str | None = None, where: Path | None = None
) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, **({"PATH": path} if path else {})}
    return subprocess.run(
        [PYTHON, str((where or repo) / "tools" / "tickets.py"), *args],
        cwd=where or repo,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def ok(repo: Path, *args: str) -> str:
    done = ticket(repo, *args)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def refused(repo: Path, *args: str) -> str:
    done = ticket(repo, *args)
    assert done.returncode == 1, done.stdout + done.stderr
    return done.stderr


@pytest.fixture(scope="session")
def approved_project(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A repository with the tools, the hooks and an approved plan of five rows.

    It is built once for each worker process, because building it takes longer than most of
    the commands under test. No test changes it: each works on the copy that ``repo`` makes.
    """
    root = tmp_path_factory.mktemp("approved") / "project"
    for folder in ("tools", ".claude/hooks"):
        shutil.copytree(
            ROOT / folder, root / folder, ignore=shutil.ignore_patterns("__pycache__", "*_cache")
        )
    for name in (".gitignore", ".gitattributes"):
        shutil.copy(ROOT / name, root / name)
    (root / "tools" / "verify.py").write_text(VERIFY)
    (root / "tests").mkdir()
    (root / CHECK).write_text("x = 1\n")
    lines = [
        "| # | Step | Done when | Kind | Importance | Resource | Status | Branch / PR | Touches "
        "| Blocked by |",
        "|" + " --- |" * 10,
    ]
    lines += [
        f"| {n} | {step} | `pytest` passes | {kind} | {weight} | 10 minutes | open | — | {touches} "
        f"| {blocked} |"
        for n, step, kind, weight, touches, blocked in ROWS
    ]
    plan = root / "docs" / "plan"
    (plan / "frozen").mkdir(parents=True)
    (plan / "frozen" / "x.yaml").write_text("a: 1\n")
    (plan / "README.md").write_text("# Plan\n\nRows in work at once: 3\n")
    (plan / "PLAN.md").write_text(
        "# Global plan\n\nStatus: approved\nApproved by: A. Person, 2026-12-21\n\n## Steps\n\n"
        + "\n".join(lines)
        + "\n\n## Open decisions\n\nEach is asked once.\n\n| Decision | Blocks step | Needed by "
        "| Answer |\n| --- | --- | --- | --- |\n\n## Registrations\n"
        + "".join(f"\n### Row {n} — {s}\n{REGISTRATION}" for n, s, k, *_ in ROWS if k != "setup")
    )
    (root / ".local").mkdir()
    environment = subprocess.run(
        [PYTHON, str(ROOT / "tools" / "environment.py"), "template"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    (root / ".local" / "environment.json").write_text(environment)
    git(root, "init", "-q")
    git(root, "config", "user.name", "t")
    git(root, "config", "user.email", "t@example.org")
    # After each commit git looks whether its store needs packing, which no test here needs.
    git(root, "config", "maintenance.auto", "false")
    adopt(root, "A. Person")  # the user signs the plan that the lines above state as approved
    git(root, "add", "--", ".gitignore", ".gitattributes", "docs", "tools", "tests", ".claude")
    git(root, "commit", "-qm", "init")
    git(root, "gc", "-q")  # one packed file is copied faster than a folder for each object
    return root


@pytest.fixture
def repo(approved_project: Path, tmp_path: Path) -> Path:
    """A copy of the approved project that belongs to one test."""
    root = tmp_path / "project"
    shutil.copytree(approved_project, root)
    return root


def state(repo: Path, row: int) -> module.Ticket:
    return module.Tickets(repo).find(row)


NO_VALUES = "Reported values: none\n"


def finish(
    repo: Path, row: int, verdict: str = "confirmed", reviewed: bool = True, values: str = NO_VALUES
) -> None:
    """Do the work of a row's agent: the result, the handoff note and the commit."""
    held = state(repo, row)
    record = held.folder / "docs" / "plan" / "steps" / held.stem
    text = record.read_text()
    for old, new in (
        ("## Result\n", f"## Result\n\nThe error is 4.1.\n\n{values}"),
        ("Verdict: —", f"Verdict: {verdict}"),
        ("## Consequence for the plan\n", "## Consequence for the plan\n\nNone.\n"),
    ):
        text = text.replace(old, new, 1)
    record.write_text(text)
    write_note(held)
    if reviewed:
        review(repo, held)


def review(repo: Path, held: module.Ticket, *by: str, marginal: bool = False) -> None:
    """File a review of the committed work as each reviewer, unless the ticket needs none."""
    tickets = module.Tickets(repo)
    if tickets.importance(held) == "marginal" and not marginal:
        return
    for name in by or ("reviewer-1", "reviewer-2"):
        done = filing.file_review(held.folder, by=name)
        assert done.returncode == 0, done.stdout + done.stderr
    git(held.folder, "add", "--", "docs/reviews")
    git(held.folder, "commit", "--allow-empty", "-qm", "review")


def approve(repo: Path, row: int) -> bool:
    """Approve what the plan marks marginal in a row, as the user does; the caller commits.

    The user signs the row too when its cells changed, because the approval of a row covers
    its importance, its folders and its other cells (sequencing.md 5.8).
    """
    with typing_yes():
        done = step_record.cmd_approve_breakdown(repo, row, "A. Person") == 0
        if step_record.row_approval_problem(repo, row, step_record.row_lock_text(repo, row) or ""):
            step_record.cmd_approve_row(repo, row, "A. Person")
    return done


def write_note(held: module.Ticket) -> None:
    held.note.write_text(held.note.read_text().replace("TODO", "Nothing failed."))
    git(held.folder, "add", "--", "docs")
    git(held.folder, "commit", "-qm", f"row {held.row}")


def allow_merge(repo: Path) -> None:
    path = repo / "docs" / "plan" / "README.md"
    path.write_text(
        path.read_text() + "\n| May the agent merge a finished row? | yes | A. Person |\n"
    )
    # The answer counts once the user approved it, as the approval of the plan does for the file.
    settings = step_record.unapproved_settings(repo)
    assert step_record.record_decision(repo, settings, "A. Person") is not None
    git(repo, "commit", "-qam", "answer")


def verdict(repo: Path) -> str:
    return ok(repo, "check").split(" (")[0]


def test_next_lists_together_the_rows_that_may_run_together(repo: Path) -> None:
    """Rows 1, 2 and 5 fill the cap; row 4 shares a folder and row 3 waits for 1 and 2."""
    text = ok(repo, "next")
    assert "Dispatch now, 3 subagent(s)" in text and "start 1 2 5" in text
    assert "Row 4" in text and "Row 3 waits for rows 1, 2" in text


@pytest.mark.adversarial
def test_the_cap_bounds_what_next_dispatches(repo: Path) -> None:
    readme = repo / "docs" / "plan" / "README.md"
    readme.write_text(readme.read_text().replace("at once: 3", "at once: 2"))
    git(repo, "commit", "-qam", "cap")
    assert "start 1 2`" in ok(repo, "next")
    ok(repo, "start", "1", "2")
    assert "Dispatch now" not in ok(repo, "next")
    assert "allows 2" in refused(repo, "start", "5")


def test_start_gives_each_row_a_worktree_a_branch_and_a_locked_record(repo: Path) -> None:
    text = ok(repo, "start", "1", "2")
    assert text.count("BRIEF of row") == 2
    one, two = state(repo, 1), state(repo, 2)
    assert one.folder != two.folder and one.branch == "step/1-method-a-is-measured"
    for held in (one, two):
        record = (held.folder / "docs" / "plan" / "steps" / held.stem).read_text()
        assert "Status: approved" in record and held.note.is_file()
        assert (held.folder / ".local" / "environment.json").is_file()
        assert ".local" not in git(held.folder, "status", "--porcelain")
    assert git(repo, "status", "--porcelain") == ""


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("row", "reason"),
    [("3", "waits for row 1"), ("4", "both change src/a"), ("1", "has a ticket"), ("9", "no row")],
)
def test_start_refuses_a_row_that_would_collide(repo: Path, row: str, reason: str) -> None:
    ok(repo, "start", "1")
    assert reason in refused(repo, "start", row)
    assert len(git(repo, "worktree", "list").splitlines()) == 2


def test_next_does_not_ask_git_for_the_worktrees_once_more_for_each_row(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``next`` reads the plan twice, and each reading needs the list once."""
    trace = tmp_path / "trace.txt"
    monkeypatch.setenv("GIT_TRACE", str(trace))
    ok(repo, "next")
    assert trace.read_text().count("git worktree list") == 2


def test_a_new_reading_of_the_plan_sees_a_row_that_has_started_since(repo: Path) -> None:
    """A reading keeps the list of worktrees, so the list must not outlive the reading."""
    assert module.Tickets(repo).plan().reasons(4) == []
    ok(repo, "start", "1")
    assert "both change src/a" in " ".join(module.Tickets(repo).plan().reasons(4))


@pytest.mark.adversarial
def test_start_refuses_while_the_plan_is_not_committed_or_not_approved(repo: Path) -> None:
    plan = repo / "docs" / "plan" / "PLAN.md"
    plan.write_text(plan.read_text().replace("Status: approved", "Status: draft"))
    assert "not committed" in refused(repo, "start", "1")
    git(repo, "commit", "-qam", "draft")
    assert "is not approved" in refused(repo, "goal", "Measure.")
    assert "no locked record" in refused(repo, "start", "1")
    assert len(git(repo, "worktree", "list").splitlines()) == 1
    assert "step/1" not in git(repo, "branch")
    plan.write_text(plan.read_text().replace("Status: draft", "Status: approved"))
    ok(repo, "goal", "Measure.")
    plan.write_text(plan.read_text().replace("Status: approved", "Status: draft"))
    assert verdict(repo) == "RUN WAITS", "a revision during a run"
    assert "is not approved" in refused(repo, "goal"), "the line of the open run, too"


def test_a_run_that_waits_names_the_confirmed_records_to_accept(repo: Path) -> None:
    """They hold up nothing, so the user hears of them and the verdict does not change."""
    ok(repo, "goal", "Measure it.", "--rows", "1")
    ok(repo, "start", "1")
    finish(repo, 1)
    ok(repo, "end", "1")
    said = ok(repo, "check")
    assert said.startswith("RUN WAITS") and "which the user merges" in said
    assert "accepts it after the merge; `python3 tools/approve.py` lists it" in said
    git(repo, "merge", "-q", "--no-edit", state(repo, 1).branch)
    said = ok(repo, "next")
    assert (
        "which hold up nothing" in said
        and "accepts it; `python3 tools/approve.py` lists it" in said
    )
    ok(repo, "verify")
    assert verdict(repo) == "RUN DONE", "an acceptance holds up nothing (5.8)"


def test_the_brief_names_the_queue_and_where_a_run_is_recorded(repo: Path) -> None:
    said = ok(repo, "start", "1")
    assert "new items in docs/plan/queue.md" in said
    assert "tools/runs.py` in memory/runs.jsonl" in said and "log below runs/" in said
    folder = state(repo, 1).folder
    (folder / "runs").mkdir()
    (folder / "runs" / "job-1.log").write_text("done\n")
    finish(repo, 1)
    ok(repo, "end", "1")


def test_the_goal_line_holds_the_rows_the_check_and_the_budget(repo: Path) -> None:
    line = ok(repo, "goal", "Compare the methods", "--rows", "3", "--turns", "7")
    assert line.startswith("/goal Compare the methods. ") and line.count("\n") == 1
    assert "rows 1, 2, 3 of" in line and "RUN DONE, RUN WAITS or RUN SPENT" in line
    assert "stop after 7 turns" in line and len(line) <= 4000
    ok(repo, "check")
    assert "stop after 6 turns" in ok(repo, "goal")


@pytest.mark.adversarial
def test_a_run_refuses_unknown_rows_no_budget_and_a_goal_that_is_too_long(repo: Path) -> None:
    assert "no run is open" in refused(repo, "check")
    assert "row 9" in refused(repo, "goal", "x", "--rows", "9")
    assert "not a list" in refused(repo, "goal", "x", "--rows", "all")
    assert "at least one turn" in refused(repo, "goal", "x", "--turns", "0")
    assert "too long" in refused(repo, "goal", "x" * 4000)


def test_the_loop_goes_on_until_every_row_is_settled_and_merged(repo: Path) -> None:
    ok(repo, "goal", "Measure both.", "--rows", "1,2")
    assert verdict(repo) == "RUN CONTINUES"
    ok(repo, "start", "1", "2")
    assert verdict(repo) == "RUN CONTINUES"
    for row in (1, 2):
        finish(repo, row)
        ok(repo, "end", str(row))
    assert verdict(repo) == "RUN WAITS"
    allow_merge(repo)
    assert verdict(repo) == "RUN CONTINUES"
    git(repo, "merge", "-q", "--no-edit", state(repo, 1).branch)
    assert verdict(repo) == "RUN CONTINUES"
    git(repo, "merge", "-q", "--no-edit", state(repo, 2).branch)
    assert verdict(repo) == "RUN CONTINUES", "nothing has shown that the rows work together"
    ok(repo, "verify")
    assert verdict(repo) == "RUN DONE"


@pytest.mark.adversarial
def test_a_load_bearing_row_is_never_the_leads_to_merge(repo: Path) -> None:
    """The user's yes covers only the rows that are not load-bearing (change-scope.md 3.2)."""
    plan = repo / "docs" / "plan" / "PLAN.md"
    text = plan.read_text()
    plan.write_text(
        text.replace(
            "exploratory | important | 10 minutes | open | — | `src/a` |",
            "exploratory | Load-bearing | 10 minutes | open | — | `src/a` |",
        )
    )
    git(repo, "commit", "-qam", "importance")
    allow_merge(repo)
    ok(repo, "goal", "Measure A.", "--rows", "1")
    ok(repo, "start", "1")
    finish(repo, 1)
    ok(repo, "end", "1")
    assert verdict(repo) == "RUN WAITS"


def set_importance(repo: Path, row: int, cell: str) -> None:
    """Write the Importance cell of one row and commit the plan."""
    plan = repo / "docs" / "plan" / "PLAN.md"
    lines = plan.read_text().split("\n")
    at = next(i for i, line in enumerate(lines) if line.startswith(f"| {row} |"))
    cells = lines[at].split("|")
    cells[5] = f" {cell} "
    lines[at] = "|".join(cells)
    plan.write_text("\n".join(lines))
    approve(repo, row)
    git(repo, "commit", "--allow-empty", "-qam", "importance")


def test_the_brief_states_the_importance_of_the_row(repo: Path) -> None:
    """The agent of a ticket learns from its prompt which stages its row needs (3.2)."""
    set_importance(repo, 1, "marginal")
    set_importance(repo, 2, "—")
    assert "Importance: marginal (" in ok(repo, "start", "1")
    assert "Importance: important (" in ok(repo, "start", "2")


@pytest.mark.adversarial
def test_a_ticket_whose_importance_cannot_hold_does_not_start(repo: Path) -> None:
    """A reportable row, a load-bearing one and a misspelling each stop before a worktree."""
    for row, cell, reason in (
        (3, "marginal", "it is a reportable row"),
        (1, "marginal, load-bearing", "it is marked load-bearing"),
        (2, "margnal", "has the importance 'margnal'"),
    ):
        set_importance(repo, row, cell)
        assert reason in refused(repo, "start", str(row))
    assert not (repo / ".claude" / "worktrees").exists()
    ok(repo, "goal", "Measure.", "--rows", "2")
    assert "has the importance 'margnal'" in ok(repo, "next")


@pytest.mark.adversarial
def test_a_spent_budget_ends_the_run_and_starts_nothing(repo: Path) -> None:
    ok(repo, "goal", "Measure.", "--turns", "2")
    assert verdict(repo) == "RUN CONTINUES"
    assert verdict(repo) == "RUN SPENT"
    assert "budget of the run is spent" in refused(repo, "start", "1")
    ok(repo, "goal", "Measure.", "--turns", "9", "--hours", "0.0000001")
    assert verdict(repo) == "RUN SPENT"


def test_a_wait_pauses_the_ticket_until_the_command_succeeds(repo: Path) -> None:
    ok(repo, "goal", "Measure A.", "--rows", "1")
    ok(repo, "start", "1")
    ok(repo, "agent", "1", "agent-7")
    ok(repo, "pause", "1", "--until", "test -f DONE")
    assert "do not poll" in ok(repo, "next")
    assert "still waits" in ok(repo, "watch", "--minutes", "0")
    assert "still waits" in refused(repo, "wake", "1")
    (state(repo, 1).folder / "DONE").write_text("")
    assert "Row 1: `test -f DONE` exits 0. Wake it." in ok(repo, "watch")
    message = ok(repo, "wake", "1")
    assert "agent-7" in message and "does not say that it succeeded" in message
    assert state(repo, 1).state == module.WORKING


@pytest.mark.adversarial
def test_a_scheduler_that_does_not_answer_is_not_a_finished_job(repo: Path, tmp_path: Path) -> None:
    """Only an empty queue or an unknown job ends the wait; a failed query does not."""
    ok(repo, "start", "1")
    assert "scheduler is not-verified" in refused(repo, "pause", "1", "--job", "12")
    record = repo / ".local" / "environment.json"
    values = json.loads(record.read_text())
    values["scheduler"]["kind"] = "slurm"
    record.write_text(json.dumps(values))
    squeue = tmp_path / "bin" / "squeue"
    squeue.parent.mkdir()

    def answers(script: str) -> None:
        squeue.write_text(f"#!/bin/sh\n{script}\n")
        squeue.chmod(0o755)

    path = f"{squeue.parent}:{os.environ['PATH']}"
    answers("echo down >&2; exit 1")
    assert "cannot be read" in ticket(repo, "pause", "1", "--job", "12", path=path).stderr
    answers("echo PENDING")
    assert "not a Slurm job id" in ticket(repo, "pause", "1", "--job", "x; y", path=path).stderr
    assert ticket(repo, "pause", "1", "--job", "12", path=path).returncode == 0
    answers("echo 'slurm_load_jobs error: Unable to contact controller' >&2; exit 1")
    assert "still waits" in ticket(repo, "watch", "--minutes", "0", path=path).stdout
    assert ticket(repo, "wake", "1", path=path).returncode == 1
    answers("echo 'slurm_load_jobs error: Invalid job id specified' >&2; exit 1")
    assert "Wake it" in ticket(repo, "watch", "--minutes", "0", path=path).stdout


def test_a_question_stands_in_the_plan_and_its_answer_wakes_the_same_agent(repo: Path) -> None:
    ok(repo, "goal", "Measure A.", "--rows", "1")
    ok(repo, "start", "1")
    ok(repo, "agent", "1", "agent-7")
    ok(repo, "ask", "1", "Use set A | or set B?")
    plan = state(repo, 1).folder / "docs" / "plan" / "PLAN.md"
    assert "| Use set A \\| or set B? | 1 | the row to go on |  |\n\n## Reg" in plan.read_text()
    assert verdict(repo) == "RUN WAITS"
    message = ok(repo, "answer", "1", "Set B")
    assert "agent-7" in message and 'The user answered: "Set B"' in message
    assert "| the row to go on | Set B (" in plan.read_text()
    assert verdict(repo) == "RUN CONTINUES"
    assert "not waiting for the user" in refused(repo, "answer", "1", "Set A")


def test_a_question_of_one_row_does_not_stop_the_others(repo: Path) -> None:
    ok(repo, "goal", "Measure both.", "--rows", "1,2")
    ok(repo, "start", "1")
    ok(repo, "ask", "1", "Which set?")
    assert verdict(repo) == "RUN CONTINUES"
    assert "start 2`" in ok(repo, "next")


@pytest.mark.adversarial
def test_end_refuses_without_the_result_the_note_and_the_commit(repo: Path) -> None:
    ok(repo, "start", "1")
    said = refused(repo, "end", "1")
    assert "is not settled (open)" in said and "'What failed' is not written" in said
    assert "not committed" in said
    finish(repo, 1)
    held = state(repo, 1)
    whole = held.note.read_text()
    held.note.write_text(whole.replace("## What failed", "## Other"))
    git(held.folder, "commit", "-qam", "drop a part")
    assert "no part 'What failed'" in refused(repo, "end", "1")
    held.note.write_text(whole)
    git(held.folder, "commit", "-qam", "restore")
    ok(repo, "end", "1")


def add_code(folder: Path, text: str) -> None:
    """Commit one module in the folder of row 1."""
    code = folder / "src" / "a" / "m.py"
    code.parent.mkdir(parents=True, exist_ok=True)
    code.write_text(text)
    git(folder, "add", "--", "src")
    git(folder, "commit", "-qm", "code")


def calls(repo: Path) -> list[str]:
    """Return each run of the verify command: its form and the checkout that it judged."""
    path = repo / ".local" / "calls.txt"
    return path.read_text().splitlines() if path.is_file() else []


@pytest.mark.adversarial
@pytest.mark.parametrize("cell", ["important", "important, load-bearing", "—"])
def test_a_ticket_that_is_not_marginal_ends_on_the_full_form(repo: Path, cell: str) -> None:
    """The check runs in the ticket's worktree: the lead's checkout passes all the while."""
    set_importance(repo, 1, cell)
    ok(repo, "start", "1")
    held = state(repo, 1)
    add_code(held.folder, "unfinished = 1\n")
    finish(repo, 1)
    said = refused(repo, "end", "1")
    assert "`python3 tools/verify.py` fails" in said and "RESULT  FAIL: src/a/m.py" in said
    assert state(repo, 1).state == module.WORKING
    add_code(held.folder, "whole = 1\n")
    review(repo, held)
    ok(repo, "end", "1")
    assert calls(repo) == [f"full {held.folder.name}"] * 2


@pytest.mark.adversarial
def test_a_marginal_ticket_ends_on_the_fast_form(repo: Path) -> None:
    set_importance(repo, 1, "marginal")
    ok(repo, "start", "1")
    held = state(repo, 1)
    add_code(held.folder, "broken = 1\n")
    finish(repo, 1)
    said = refused(repo, "end", "1")
    assert "verify.py --fast` fails" in said and "RESULT  FAIL: src/a/m.py" in said
    add_code(held.folder, "unfinished = 1\n")
    ok(repo, "end", "1")
    assert calls(repo) == [f"fast {held.folder.name}"] * 2


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("at_start", "changed_by_the_lead", "later"),
    [
        ("marginal", True, "important"),
        ("important", True, "marginal"),
        ("important", False, "marginal"),
    ],
)
def test_the_stricter_of_the_two_plans_decides_the_form(
    repo: Path, at_start: str, changed_by_the_lead: bool, later: str
) -> None:
    """The lead's plan and the worktree's plan may differ: one alone does not lower a row."""
    set_importance(repo, 1, at_start)
    ok(repo, "start", "1")
    folder = state(repo, 1).folder
    set_importance(repo if changed_by_the_lead else folder, 1, later)
    finish(repo, 1)
    ok(repo, "end", "1")
    assert calls(repo) == [f"full {folder.name}"]


@pytest.mark.adversarial
@pytest.mark.parametrize("cell", ["marginal", "important"])
def test_a_check_that_cannot_run_is_not_a_pass(repo: Path, cell: str) -> None:
    set_importance(repo, 1, cell)
    ok(repo, "start", "1")
    git(state(repo, 1).folder, "rm", "-q", "tools/verify.py")
    finish(repo, 1)
    assert "fails in the worktree" in refused(repo, "end", "1")


def replace_verify(folder: Path, script: str) -> None:
    (folder / "tools" / "verify.py").write_text(script)
    git(folder, "commit", "-qam", "another verify")


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("script", "reason"),
    [
        ("print('all is well')\n", "without the line RESULT  PASS"),
        ("", "it printed no result"),
        ("print('RESULT  PASS'); raise SystemExit(3)\n", "exit code 3"),
        ("open('left.txt', 'w'); print('RESULT  PASS')\n", "changed while it ran"),
    ],
)
def test_an_answer_that_shows_no_pass_ends_nothing(repo: Path, script: str, reason: str) -> None:
    ok(repo, "start", "1")
    replace_verify(state(repo, 1).folder, script)
    finish(repo, 1)
    assert reason in refused(repo, "end", "1")


@pytest.mark.adversarial
def test_a_verify_that_does_not_end_is_a_failure(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pass that is printed before the time is over does not count either."""
    slow = "import time\nprint('RESULT  PASS', flush=True)\ntime.sleep(60)\n"
    settle(repo)
    replace_verify(repo, slow)
    monkeypatch.setattr(module, "VERIFY_TIMEOUT", 0.6)
    tickets = module.Tickets(repo)
    with pytest.raises(module.TicketError, match=r"did not end within 0\.01 minutes"):
        tickets.verify()
    text = ok(repo, "check")
    assert text.startswith("RUN CONTINUES") and "did not end within" in text
    ok(repo, "start", "2")
    finish(repo, 2)
    with pytest.raises(module.TicketError, match="did not end within"):
        tickets.end(2)
    assert state(repo, 2).state == module.WORKING


def test_a_ticket_may_pause_while_its_check_runs_in_the_background(repo: Path) -> None:
    """The recipe of row-worker.md for a full form that takes longer than one command may."""
    ok(repo, "start", "1")
    folder = state(repo, 1).folder
    go, done = repo / ".local" / "go", ".scratchpad/end.done"
    wait = (
        f"import pathlib, time\npathlib.Path({str(repo / '.local' / 'on')!r}).touch()\n"
        f"while not pathlib.Path({str(go)!r}).exists(): time.sleep(0.05)\n"
    )
    replace_verify(folder, wait + "print('RESULT  PASS')\n")
    finish(repo, 1)
    (folder / ".scratchpad").mkdir()
    (folder / ".scratchpad" / "x").touch()
    command = f"{PYTHON} tools/tickets.py end 1 > .scratchpad/end.txt 2>&1; touch {done}"
    with subprocess.Popen(["sh", "-c", command], cwd=folder) as background:
        for _ in range(400):
            if (repo / ".local" / "on").exists():
                break
            time.sleep(0.05)
        ok(repo, "pause", "1", "--until", f"test -f {done}")
        ok(repo, "agent", "1", "agent-7")
        go.touch()
        background.wait(timeout=60)
    held = state(repo, 1)
    assert held.state == module.ENDED and held.agent == "agent-7"
    assert "No ticket waits" in ok(repo, "watch", "--minutes", "0")


def test_the_pause_may_be_recorded_before_its_end_starts(repo: Path) -> None:
    """The recipe starts `end` in the background, so nothing says which of the two is first."""
    ok(repo, "start", "1", "2")
    for row in (1, 2):
        finish(repo, row)
    ok(repo, "pause", "1", "--until", "test -f .scratchpad/end.done")
    ok(repo, "end", "1")
    assert state(repo, 1).state == module.ENDED
    ok(repo, "pause", "2", "--until", "test -f runs/job.done")
    assert "row 2 is waiting" in refused(repo, "end", "2"), "a job that still runs"
    recipe = (ROOT / ".claude" / "agents" / "row-worker.md").read_text()
    assert f'--until "{module.END_WAIT}"' in recipe


# -- the full form before a run is done --------------------------------------------------


def settle(repo: Path, text: str = "whole = 1\n") -> None:
    """Open a run on row 1, end its ticket on the fast form, and merge it."""
    set_importance(repo, 1, "marginal")
    allow_merge(repo)
    ok(repo, "goal", "Measure A.", "--rows", "1")
    ok(repo, "start", "1")
    add_code(state(repo, 1).folder, text)
    finish(repo, 1)
    ok(repo, "end", "1")
    git(repo, "merge", "-q", "--no-edit", state(repo, 1).branch)
    (repo / ".local" / "calls.txt").unlink()


@pytest.mark.adversarial
def test_a_failing_full_form_keeps_the_run_open(repo: Path) -> None:
    settle(repo, "unfinished = 1\n")
    text = ok(repo, "check")
    assert text.startswith("RUN CONTINUES") and "tickets.py verify" in text
    assert "RESULT  FAIL: src/a/m.py" in refused(repo, "verify")
    for _ in range(2):
        text = ok(repo, "check")
        assert text.startswith("RUN CONTINUES") and "RESULT  FAIL: src/a/m.py" in text
    assert "RESULT  FAIL: src/a/m.py" in ok(repo, "next")
    assert "RESULT  FAIL" in (repo / ".local" / "verified.txt").read_text()
    add_code(repo, "whole = 1\n")
    assert verdict(repo) == "RUN CONTINUES", "the correction itself is not judged yet"
    ok(repo, "verify")
    assert verdict(repo) == "RUN DONE"


def test_check_never_runs_the_full_form_itself(repo: Path) -> None:
    """It runs once per turn, and the full form may take an hour (5.12)."""
    settle(repo)
    assert verdict(repo) == verdict(repo) == "RUN CONTINUES"
    ok(repo, "next")
    assert calls(repo) == []
    ok(repo, "verify")
    assert verdict(repo) == verdict(repo) == "RUN DONE"
    assert calls(repo) == [f"full {repo.name}"]


@pytest.mark.adversarial
def test_only_a_pass_of_the_present_commit_ends_the_run(repo: Path) -> None:
    settle(repo)
    ok(repo, "verify")
    code = repo / "src" / "a" / "m.py"
    code.write_text("whole = 2\n")
    assert "not committed" in ok(repo, "check")
    assert "not committed" in refused(repo, "verify")
    git(repo, "commit", "-qam", "later")
    text = ok(repo, "check")
    assert text.startswith("RUN CONTINUES") and "not run on the present commit" in text
    ok(repo, "verify")
    (repo / "src" / "a" / "new.py").write_text("x = 1\n")
    assert verdict(repo) == "RUN CONTINUES", "a file that git does not know is not judged"
    (repo / "src" / "a" / "new.py").unlink()
    assert verdict(repo) == "RUN DONE"


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "damage",
    [
        lambda text: "",
        lambda text: text[:30],
        lambda text: "[]",
        lambda text: "null",
        lambda text: '{"passed": true}',
        lambda text: text.replace("true", '"no"'),
        lambda text: text.replace("true", "1"),
    ],
)
def test_a_record_that_cannot_be_read_is_not_a_pass(
    repo: Path, damage: Callable[[str], str]
) -> None:
    settle(repo)
    ok(repo, "verify")
    proof = repo / ".local" / "verified.json"
    proof.write_text(damage(proof.read_text()))
    assert verdict(repo) == "RUN CONTINUES"


@pytest.mark.adversarial
def test_a_full_form_that_is_cut_off_leaves_no_earlier_pass(repo: Path) -> None:
    settle(repo)
    replace_verify(
        repo,
        "import os, pathlib, signal\n"
        "if pathlib.Path('.local/cut').exists(): os.kill(os.getppid(), signal.SIGKILL)\n"
        "print('RESULT  PASS')\n",
    )
    ok(repo, "verify")
    assert verdict(repo) == "RUN DONE"
    (repo / ".local" / "cut").touch()
    assert ticket(repo, "verify").returncode < 0
    text = ok(repo, "check")
    assert text.startswith("RUN CONTINUES") and "has not ended" in text


@pytest.mark.adversarial
def test_a_spent_budget_does_not_turn_an_unproven_run_into_a_finished_one(repo: Path) -> None:
    settle(repo)
    ok(repo, "goal", "Measure A.", "--rows", "1", "--turns", "1")
    text = ok(repo, "check")
    assert text.startswith("RUN SPENT") and "tickets.py verify" in text


def test_a_follow_up_goes_to_the_agent_that_ended_the_row(repo: Path) -> None:
    ok(repo, "start", "1")
    ok(repo, "agent", "1", "agent-7")
    finish(repo, 1)
    assert "is working" in refused(repo, "reopen", "1", "--reason", "CI is red")
    ok(repo, "end", "1")
    message = ok(repo, "reopen", "1", "--reason", "CI is red")
    assert "Send this to agent-7" in message and "CI is red" in message
    held = state(repo, 1)
    assert held.agent == "agent-7" and held.reopened == 1
    assert "'Reopened" in refused(repo, "end", "1")
    assert "both change src/a" in refused(repo, "start", "4")
    write_note(held)
    ok(repo, "end", "1")


@pytest.mark.adversarial
def test_reopened_rows_count_against_the_cap_and_the_run_waits_for_them(repo: Path) -> None:
    allow_merge(repo)
    ok(repo, "goal", "Measure A.", "--rows", "1")
    ok(repo, "start", "1")
    finish(repo, 1)
    ok(repo, "end", "1")
    git(repo, "merge", "-q", "--squash", state(repo, 1).branch)
    git(repo, "commit", "-qm", "squashed")
    ok(repo, "verify")
    assert verdict(repo) == "RUN DONE"
    ok(repo, "reopen", "1", "--reason", "A reviewer asks for one more case")
    assert verdict(repo) == "RUN CONTINUES"
    write_note(state(repo, 1))
    ok(repo, "end", "1")
    assert "The user allowed the merge" in ok(repo, "next")


def test_the_agent_of_a_ticket_runs_the_tool_in_its_worktree(repo: Path) -> None:
    """Both checkouts share one state, so a pause made there is seen by the lead."""
    ok(repo, "start", "1")
    done = ticket(repo, "pause", "1", "--until", "test -f DONE", where=state(repo, 1).folder)
    assert done.returncode == 0, done.stderr
    assert state(repo, 1).state == module.WAITING


def test_a_command_in_a_worktree_reads_the_plan_of_the_lead(repo: Path) -> None:
    """The worktree holds the plan as it was when the row started, and the lead has changed it."""
    ok(repo, "start", "1")
    readme = repo / "docs" / "plan" / "README.md"
    readme.write_text(readme.read_text().replace("at once: 3", "at once: 2"))
    there = ticket(repo, "next", where=state(repo, 1).folder)
    assert "Rows in work: 1 of at most 2." in there.stdout, there.stdout + there.stderr


# -- the guards in a worktree ----------------------------------------------------------


def decision(repo: Path, hook: str, target: Path, **values: str) -> str:
    """Return the decision of a guard on an edit, in a session of the main checkout."""
    event = {
        "tool_name": "Edit" if values else "Write",
        "cwd": str(repo),
        "tool_input": {"file_path": str(target), **(values or {"content": "x"})},
    }
    return judge(repo, hook, event)


def judge(repo: Path, hook: str, event: Mapping[str, object]) -> str:
    """Return what a hook of the main checkout answers to *event*."""
    skip = ("UNFREEZE", "SKIP_PHASE_GATE", "SKIP_STEP_GATE", "UNLOCK_CHECKS")
    env = {k: v for k, v in os.environ.items() if k not in skip}
    done = subprocess.run(
        [PYTHON, str(repo / ".claude" / "hooks" / hook)],
        input=json.dumps(event),
        env={**env, "CLAUDE_PROJECT_DIR": str(repo)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    if not done.stdout:
        return "pass"
    answer = json.loads(done.stdout)
    return str(answer.get("decision") or answer["hookSpecificOutput"]["permissionDecision"])


@pytest.mark.adversarial
@pytest.mark.parametrize("inside", [True, False])
def test_the_guards_hold_in_a_worktree(repo: Path, tmp_path: Path, inside: bool) -> None:
    """A worktree is guarded inside the project folder and beside it."""
    if inside:
        ok(repo, "start", "1")
        folder = state(repo, 1).folder
        record = folder / "docs" / "plan" / "steps" / state(repo, 1).stem
        edit = {"old_string": "The error is below 5.", "new_string": "The error is below 9."}
        assert decision(repo, "guard_step_record.py", record, **edit) == "deny"
        assert decision(repo, "guard_phase.py", folder / "src" / "a" / "m.py") == "pass"
    else:
        folder = tmp_path / "beside"
        git(repo, "worktree", "add", "-q", str(folder))
        assert decision(repo, "guard_phase.py", folder / "src" / "a" / "m.py") == "deny"
    assert decision(repo, "guard_frozen.py", folder / "docs/plan/frozen/x.yaml") == "deny"
    assert decision(repo, "guard_phase.py", repo / "src" / "a" / "m.py") == "deny"


@pytest.mark.adversarial
def test_another_repository_is_not_this_projects_to_guard(repo: Path, tmp_path: Path) -> None:
    other = tmp_path / "other"
    (other / "docs" / "plan" / "frozen").mkdir(parents=True)
    git(other, "init", "-q")
    assert decision(repo, "guard_frozen.py", other / "docs/plan/frozen/x.yaml") == "pass"


def test_a_reopened_ticket_may_edit_its_code_and_an_ended_one_may_not(repo: Path) -> None:
    ok(repo, "start", "1")
    finish(repo, 1)
    code = state(repo, 1).folder / "src" / "a" / "m.py"
    ok(repo, "end", "1")
    assert decision(repo, "guard_phase.py", code) == "deny"
    ok(repo, "reopen", "1", "--reason", "CI is red")
    assert decision(repo, "guard_phase.py", code) == "pass"
    write_note(state(repo, 1))
    ok(repo, "end", "1")
    assert decision(repo, "guard_phase.py", code) == "deny"


def shell(repo: Path, command: str, cwd: Path | None = None) -> str:
    """Return the decision on a shell command, whose shell opens in the lead's checkout."""
    event = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd or repo)}
    return judge(repo, "guard_checks.py", event)


@pytest.mark.adversarial
def test_a_committed_check_is_locked_in_the_worktree_of_a_ticket(repo: Path) -> None:
    ok(repo, "start", "1")
    folder = state(repo, 1).folder
    for name in (CHECK, "tools/verify.py", ".claude/hooks/guard_checks.py"):
        assert decision(repo, "guard_checks.py", folder / name) == "deny", name
    assert decision(repo, "guard_checks.py", folder / "tests" / "test_new.py") == "pass"
    assert decision(repo, "guard_checks.py", folder / "src" / "a" / "m.py") == "pass"
    assert decision(repo, "guard_checks.py", repo / CHECK) == "pass", "no step is in work here"


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "command",
    [
        "cd {w} && sed -i s/1/2/ tests/test_a.py",
        "cd '{w}'; echo 'x = 2' > tests/test_a.py",
        "cd {w}/tests && rm test_a.py",
        "cd {w} && cd tests && rm test_a.py",
        "(cd {w} && rm tests/test_a.py)",
        "cd .claude && cd {w} && rm -r tests",
        "rm {w}/tests/test_a.py",
        "rm -r {w}",
        "git -C {w} rm tests/test_a.py",
        "cd {w} && cp src/a.py tests/test_a.py",
    ],
)
def test_a_shell_write_is_judged_where_its_cd_leads(repo: Path, command: str) -> None:
    ok(repo, "start", "1")
    assert shell(repo, command.format(w=state(repo, 1).folder)) == "deny"


def test_a_shell_command_that_leaves_the_checks_alone_passes(repo: Path) -> None:
    ok(repo, "start", "1")
    folder = state(repo, 1).folder
    assert shell(repo, f"cd {folder} && rm src/a.py && cat {CHECK} | tee out.txt") == "pass"
    assert shell(repo, f"cd {folder} && cat {CHECK}; cd {repo} && rm {CHECK}") == "pass"
    assert shell(repo, f"rm {CHECK}") == "pass", "the lead's checkout has no step in work"
    assert shell(repo, f"rm {CHECK}", cwd=folder) == "deny"


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "command",
    [
        "(cd {w} && ls); rm tests/test_a.py",
        "cat > n.txt <<'EOF'\ncd {w}\nEOF\nrm tests/test_a.py",
        "cd $PLACE && rm tests/test_a.py",
        "cd absent; rm tests/test_a.py",
    ],
)
def test_a_cd_that_does_not_move_the_shell_opens_nothing(
    repo: Path, tmp_path: Path, command: str
) -> None:
    """The step is in work in the folder where the shell stays."""
    ok(repo, "start", "1")
    text = command.format(w=tmp_path)
    assert shell(repo, text, cwd=state(repo, 1).folder) == "deny"


def test_each_worktree_opens_the_checks_that_its_own_registration_names(repo: Path) -> None:
    plan = repo / "docs" / "plan" / "PLAN.md"
    head, rest = plan.read_text().split("### Row 1 ")
    row = f"| Checks that change | `{CHECK}` | Another check |\n"
    plan.write_text(f"{head}### Row 1 {rest.replace('| Budget |', f'{row}| Budget |', 1)}")
    approve(repo, 1)
    git(repo, "commit", "-qam", "row 1 changes a check")
    ok(repo, "start", "1", "2")
    one, two = state(repo, 1).folder, state(repo, 2).folder
    assert decision(repo, "guard_checks.py", one / CHECK) == "pass"
    assert decision(repo, "guard_checks.py", two / CHECK) == "deny"


@pytest.mark.adversarial
def test_a_reopened_ticket_keeps_its_lock_after_its_record_is_closed(repo: Path) -> None:
    """A setup row closes without a person, so its follow-up works beside a closed record."""
    plan = repo / "docs" / "plan" / "PLAN.md"
    named = "| The data are imported | `pytest` passes"
    text = plan.read_text()
    assert named in text
    plan.write_text(text.replace(named, f"{named}. Checks that change: `tools/verify.py`"))
    approve(repo, 5)
    git(repo, "commit", "-qam", "row 5 changes a check")
    ok(repo, "start", "5")
    held = state(repo, 5)
    record = held.folder / "docs" / "plan" / "steps" / held.stem
    record.write_text(
        record.read_text().replace("## Result\n", "## Result\n\n```\n$ pytest\n1 passed\n```\n", 1)
    )
    step = [PYTHON, "tools/step_record.py", "done", "5"]
    done = subprocess.run(step, cwd=held.folder, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    write_note(held)
    ok(repo, "end", "5")
    assert decision(repo, "guard_checks.py", held.folder / CHECK) == "pass", "nothing is in work"
    ok(repo, "reopen", "5", "--reason", "CI is red")
    assert decision(repo, "guard_checks.py", held.folder / CHECK) == "deny"
    assert decision(repo, "guard_checks.py", held.folder / "tools" / "verify.py") == "pass"


@pytest.mark.adversarial
def test_the_turn_end_gate_judges_the_checkout_in_which_the_session_works(
    repo: Path, tmp_path: Path
) -> None:
    """A row worked by hand is judged in its worktree, and a ticket's work is its agent's."""
    by_hand = tmp_path / "beside"
    git(repo, "worktree", "add", "-q", str(by_hand))
    ok(repo, "start", "1")
    for folder in (by_hand, state(repo, 1).folder):
        (folder / "src").mkdir()
        (folder / "src" / "m.py").write_text("broken = 1\n")

    def gate(cwd: Path) -> str:
        return judge(repo, "verify_gate.py", {"hook_event_name": "Stop", "cwd": str(cwd)})

    assert gate(repo) == "pass"
    assert gate(state(repo, 1).folder) == "pass", "the lead only looked there"
    assert gate(by_hand / "src") == "block"
    (repo / "src").mkdir()
    (repo / "src" / "m.py").write_text("broken = 1\n")
    assert gate(state(repo, 1).folder) == "block", "the lead is judged on its own checkout"


def test_a_session_in_the_worktree_of_a_ticket_leaves_its_commits_to_end(repo: Path) -> None:
    """`end` has its own state of a review, so the gate asks for no second one."""
    ok(repo, "start", "1")
    folder = state(repo, 1).folder
    add_code(folder, "whole = 1\n")
    finish(repo, 1)
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(folder)}
    for hook in ("stop_gate.py", "verify_gate.py"):
        done = subprocess.run(
            [PYTHON, str(repo / ".claude" / "hooks" / hook)],
            input=json.dumps({"hook_event_name": "Stop", "cwd": str(folder)}),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert (done.returncode, done.stdout) == (0, ""), hook


def test_a_new_session_hears_of_an_open_run(repo: Path) -> None:
    assert module.Tickets(repo).summary() is None
    ok(repo, "goal", "Measure A.", "--rows", "1")
    ok(repo, "start", "1")
    text = module.Tickets(repo).summary()
    assert text is not None and "row 1 working" in text and "tickets.py next" in text


# -- a row that holds several tickets --------------------------------------------------

TICKETS = """## Tickets

| # | Ticket | Done when | Importance | Touches | Waits for |
| --- | --- | --- | --- | --- | --- |
{lines}
"""
TWO = (
    "| 1.1 | The input is read | `pytest` passes | marginal | `src/a/x` | — |",
    "| 1.2 | The output is written | `pytest` passes | — | `src/a/y` | — |",
)


def break_down(repo: Path, *lines: str, approved: bool = True) -> None:
    """Write the tickets of the plan and commit them; the user approves them unless told not to."""
    plan = repo / "docs" / "plan" / "PLAN.md"
    text = plan.read_text().split("## Tickets")[0].split("## Open decisions")
    rest = plan.read_text().split("## Open decisions")[1]
    section = TICKETS.format(lines="\n".join(lines))
    plan.write_text(f"{text[0]}{section}\n## Open decisions{rest}")
    if approved:
        approve(repo, 1)
    git(repo, "commit", "-qam", "tickets")


def held_ticket(repo: Path, ident: str) -> module.Ticket:
    return module.Tickets(repo).find(ident)


def do_part(repo: Path, ident: str, file: str, text: str = "x = 1\n") -> module.Ticket:
    """Do the work of a ticket's agent: one file, the handoff note and the commit."""
    held = held_ticket(repo, ident)
    path = held.folder / file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    git(held.folder, "add", "--", file)
    write_note(held)
    review(repo, held)
    return held


def test_two_tickets_of_one_row_run_at_once_and_the_row_stays_open(repo: Path) -> None:
    """The row closes after both have ended and joined it, on their joined work."""
    break_down(repo, *TWO)
    allow_merge(repo)
    ok(repo, "goal", "Measure A.", "--rows", "1")
    assert "start 1.1 1.2`" in ok(repo, "next")
    said = ok(repo, "start", "1.1", "1.2")
    assert "BRIEF of ticket 1.1: You own ticket 1.1: The input is read." in said
    one, two = held_ticket(repo, "1.1"), held_ticket(repo, "1.2")
    assert (one.state, two.state) == (module.WORKING, module.WORKING)
    assert one.folder != two.folder and one.branch == "step/1.1-the-input-is-read"
    assert one.note.name == "01.1-the-input-is-read.md"
    record = "docs/plan/steps/01-method-a-is-measured.md"
    assert (one.folder / record).read_text() == (two.folder / record).read_text()
    code = one.folder / "src" / "a" / "x" / "m.py"
    assert decision(repo, "guard_phase.py", code) == "pass", "the locked record is there"

    do_part(repo, "1.1", "src/a/x/m.py")
    ok(repo, "end", "1.1")
    assert "tickets.py join 1.1" in ok(repo, "next")
    ok(repo, "join", "1.1")
    assert "it closes after they have joined it: 1.2" in refused(repo, "start", "1")
    assert verdict(repo) == "RUN CONTINUES" and "Dispatch now" not in ok(repo, "next")

    do_part(repo, "1.2", "src/a/y/m.py")
    ok(repo, "end", "1.2")
    assert "closes after they have joined it: 1.2" in refused(repo, "start", "1")
    ok(repo, "join", "1.2")
    assert "start 1`" in ok(repo, "next") and verdict(repo) == "RUN CONTINUES"
    brief = ok(repo, "start", "1")
    assert "The tickets 1.1, 1.2 did the work" in brief and "01.2-the-output" in brief
    row = state(repo, 1)
    assert (row.folder / "src/a/x/m.py").is_file() and (row.folder / "src/a/y/m.py").is_file()
    assert "is not settled (open)" in refused(repo, "end", "1")
    finish(repo, 1)
    ok(repo, "end", "1")
    assert verdict(repo) == "RUN CONTINUES"
    git(repo, "merge", "-q", "--no-edit", row.branch)
    ok(repo, "verify")
    assert verdict(repo) == "RUN DONE"


def test_a_plan_without_tickets_keeps_its_state_files(repo: Path) -> None:
    ok(repo, "start", "1")
    folder = repo / ".local" / "tickets"
    assert [p.name for p in folder.iterdir()] == ["1.json"]
    assert set(json.loads((folder / "1.json").read_text())) == {
        *("row", "name", "branch", "worktree", "state", "agent", "job", "until", "question"),
        *("reopened", "last_job", "job_end"),
    }
    assert "ticket 1.1 cannot start now: '## Tickets'" in refused(repo, "start", "1.1")


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("| 1.1 | A | b | — | `src/a` |", "has 5 cells"),
        ("1.1 | A | b | — | `src/a` | —", "looks like a ticket"),
        ("<!-- | 1.1 | A | b | — | `src/a` | — | -->", "looks like a ticket"),
        ("| 1,1 | A | b | — | `src/a` | — |", "the ticket id '1,1' is not a row and a number"),
        ("| 1.0 | A | b | — | `src/a` | — |", "the ticket id '1.0' is not a row and a number"),
        ("| 9.1 | A | b | — | `src/a` | — |", "belongs to row 9, which the plan does not have"),
        ("| 1.1 | — | b | — | `src/a` | — |", "states no 'ticket'"),
        ("| 1.1 | A | not-verified | — | `src/a` | — |", "states no 'done when'"),
        ("| 1.1 | A | b | — | — | — |", "states no 'touches'"),
        ("| 1.1 | A | b | — | `src/b` | — |", "changes src/b, which the Touches cell of row 1"),
        ("| 1.1 | A | b | — | `src/a/../..` | — |", "changes the whole repository"),
        ("| 1.1 | A | b | margnal | `src/a` | — |", "has the importance 'margnal'"),
        ("| 1.1 | A | b | load-bearing | `src/a` | — |", "is load-bearing and row 1 is not"),
        ("| 1.1 | A | b | — | `src/a` | 1.7 |", "waits for ticket 1.7, which the plan does not"),
        ("| 1.1 | A | b | — | `src/a` | 2 |", "waits for '2', which is no ticket id of row 1"),
        ("| 1.1 | A | b | — | `src/a` | 2.1 |", "waits for '2.1', which is no ticket id of row 1"),
        ("| 1.1 | A | b | — | `src/a` | 1.1 |", "ticket(s) 1.1 form a circle"),
        (f"{TWO[0]}\n{TWO[0]}", "appears more than once"),
        (
            "| 1.1 | A | b | — | `src/a` | 1.2 |\n| 1.2 | B | b | — | `src/a` | 1.1 |",
            "ticket(s) 1.1, 1.2 form a circle",
        ),
    ],
)
def test_a_malformed_ticket_is_named_and_its_row_does_not_start(
    repo: Path, line: str, reason: str
) -> None:
    """Neither the ticket, the row as one ticket, nor the row by hand starts without it."""
    break_down(repo, line)
    ok(repo, "goal", "Measure A.", "--rows", "1")
    assert reason in ok(repo, "next") and "Dispatch now" not in ok(repo, "next")
    for ident in ("1.1", "1"):
        assert reason in refused(repo, "start", ident)
    by_hand = [PYTHON, "tools/step_record.py", "new", "1", "x", "--from-plan"]
    done = subprocess.run(by_hand, cwd=repo, capture_output=True, text=True, check=False)
    assert done.returncode == 1 and reason in done.stdout
    assert not (repo / ".claude" / "worktrees").exists()


@pytest.mark.adversarial
def test_a_table_of_tickets_that_no_tool_would_read_is_named(repo: Path) -> None:
    plan = repo / "docs" / "plan" / "PLAN.md"
    break_down(repo, *TWO)
    whole = plan.read_text()
    for old, new, reason in (
        ("## Tickets", "## Tickets of row 1", "outside the first '## Tickets'"),
        ("| Waits for |", "| Waits |", "exactly the columns"),
        ("| Importance |", "| Importence |", "exactly the columns"),
    ):
        plan.write_text(whole.replace(old, new))
        git(repo, "commit", "-qam", "break the table")
        assert reason in refused(repo, "start", "2"), "it could be a ticket of any row"


@pytest.mark.adversarial
def test_a_malformed_ticket_of_one_row_does_not_hold_another(repo: Path) -> None:
    break_down(repo, "| 1.1 | A | b | — | — | — |")
    ok(repo, "start", "2")


@pytest.mark.adversarial
def test_marginal_is_refused_for_a_ticket_as_for_a_row(repo: Path) -> None:
    """The kind and the load-bearing mark come from the row, and the paths from the ticket."""
    plan = repo / "docs" / "plan" / "PLAN.md"
    plan.write_text(plan.read_text().replace("| `src/a` |", "| `src/a`, `tools` |"))
    break_down(
        repo,
        "| 1.1 | A | b | marginal | `Tools/x.py`, `tools/x.py` | — |",
        "| 3.1 | C | b | marginal | `src/c` | — |",
    )
    said = refused(repo, "start", "1.1")
    assert "ticket 1.1 cannot be marginal: it changes" in said and "load-bearing files" in said
    ok(repo, "goal", "Compare.", "--rows", "3")
    pages = module.Tickets(repo).plan().ticket_gaps(3)
    assert "ticket 3.1 cannot be marginal: it is a reportable row" in pages[0]


def test_a_ticket_states_its_importance_in_one_place(repo: Path) -> None:
    break_down(repo, *TWO)
    set_importance(repo, 1, "marginal")
    set_importance(repo, 2, "marginal")
    ok(repo, "start", "1.1", "1.2", "2")
    tickets = module.Tickets(repo)
    found = [tickets.importance(held_ticket(repo, i)) for i in ("1.1", "1.2", "2")]
    assert found == ["marginal", "important", "marginal"], "unstated is important"
    row = module.Ticket(1, "x", "x", "x")
    assert tickets.importance(row) == "important", "the row closes on an important ticket's work"
    assert "Importance: important (" in tickets.brief(row)
    break_down(repo, TWO[0].replace("marginal", "margnal"))
    assert tickets.importance(held_ticket(repo, "1.1")) == "important"


@pytest.mark.adversarial
def test_tickets_that_share_a_folder_take_turns(repo: Path) -> None:
    """The second is cut after the first has joined, so it holds the first one's work."""
    break_down(repo, TWO[0], "| 1.2 | B | b | — | `src/a` | — |")
    assert "Ticket 1.2 shares a folder with ticket 1.1" in ok(repo, "next")
    ok(repo, "start", "1.1")
    assert "both change src/a" in refused(repo, "start", "1.2")
    assert "row 4 and row 1" in refused(repo, "start", "4"), "another row meets the whole row"
    do_part(repo, "1.1", "src/a/x/m.py")
    ok(repo, "end", "1.1")
    assert "both change src/a" in refused(repo, "start", "1.2")
    ok(repo, "join", "1.1")
    assert "row 4 and row 1" in refused(repo, "start", "4"), "the row is still open"
    ok(repo, "start", "1.2")
    assert (held_ticket(repo, "1.2").folder / "src/a/x/m.py").is_file()


@pytest.mark.adversarial
def test_the_cap_counts_tickets(repo: Path) -> None:
    break_down(repo, *TWO)
    assert "start 1.1 1.2 2`" in ok(repo, "next")
    ok(repo, "start", "1.1", "1.2", "2")
    assert "Rows and tickets in work: 3 of at most 3" in ok(repo, "next")
    assert "row(s) 1.1, 1.2, 2 are in work" in refused(repo, "start", "5")
    for ident in ("1.1", "1.2"):
        do_part(repo, ident, f"src/a/{'x' if ident == '1.1' else 'y'}/m.py")
        ok(repo, "end", ident)
        ok(repo, "join", ident)
    text = ok(repo, "next")
    assert "Rows in work: 2 of at most 3" in text, "the open row keeps one place"
    assert "start 1 5`" in text, "closing the row takes that place"


def test_a_ticket_waits_until_the_one_before_it_has_joined(repo: Path) -> None:
    break_down(
        repo, TWO[0], TWO[1].replace("| — |", "| 1.1 |").replace("| 1.1 | `src", "| — | `src")
    )
    text = ok(repo, "next")
    assert "Ticket 1.2 waits for ticket 1.1" in text and "start 1.1 2 5`" in text
    ok(repo, "start", "1.1")
    do_part(repo, "1.1", "src/a/x/m.py")
    ok(repo, "end", "1.1")
    assert "it waits for ticket 1.1" in refused(repo, "start", "1.2")
    ok(repo, "join", "1.1")
    assert "Read first: docs/plan/handoffs/01.1-the-input" in ok(repo, "start", "1.2")


@pytest.mark.adversarial
def test_a_ticket_does_not_write_the_record_of_its_row(repo: Path) -> None:
    break_down(repo, *TWO)
    ok(repo, "start", "1.1")
    held = held_ticket(repo, "1.1")
    record = held.folder / "docs" / "plan" / "steps" / held.record
    whole = record.read_text()
    record.write_text(whole.replace("## Result\n", "## Result\n\nDone.\n", 1))
    write_note(held)
    assert "only the agent that closes row 1 writes the record" in refused(repo, "end", "1.1")
    record.write_text(whole)
    git(held.folder, "commit", "-qam", "restore")
    ok(repo, "end", "1.1")


@pytest.mark.adversarial
def test_join_takes_only_what_end_has_checked(repo: Path) -> None:
    break_down(repo, *TWO)
    ok(repo, "start", "1.1", "2")
    assert "is working, not ended" in refused(repo, "join", "1.1")
    held = do_part(repo, "1.1", "src/a/x/m.py")
    ok(repo, "end", "1.1")
    (held.folder / "src/a/x/m.py").write_text("broken = 1\n")
    git(held.folder, "commit", "-qam", "after the end")
    home = held.folder.parent / "1-method-a-is-measured"
    (home / "stray").write_text("")
    assert "holds changes" in refused(repo, "join", "1.1")
    (home / "stray").unlink()
    ok(repo, "join", "1.1")
    assert (home / "src/a/x/m.py").read_text() == "x = 1\n"
    assert "already" in ok(repo, "join", "1.1")
    finish(repo, 2)
    ok(repo, "end", "2")
    assert "merged by its pull request" in refused(repo, "join", "2")


@pytest.mark.adversarial
def test_a_conflict_goes_back_to_the_agent_of_the_ticket(repo: Path) -> None:
    """The branch of the row stays as it was until the agent has settled the conflict."""
    break_down(repo, *TWO)
    ok(repo, "start", "1.1", "1.2")
    do_part(repo, "1.1", "shared.txt", "one\n")
    held = do_part(repo, "1.2", "shared.txt", "two\n")
    for ident in ("1.1", "1.2"):
        ok(repo, "end", ident)
    ok(repo, "join", "1.1")
    said = refused(repo, "join", "1.2")
    assert "does not join (shared.txt)" in said and "tickets.py reopen 1.2" in said
    home = held.folder.parent / "1-method-a-is-measured"
    assert git(home, "status", "--porcelain") == ""
    assert "Yours follows step/1-method-a" in ok(repo, "reopen", "1.2", "--reason", "Conflict")
    merge = ["git", "merge", "-q", "-X", "ours", "--no-edit", "step/1-method-a-is-measured"]
    subprocess.run(merge, cwd=held.folder, check=True, capture_output=True)
    write_note(held)
    ok(repo, "end", "1.2")
    ok(repo, "join", "1.2")
    assert (home / "shared.txt").read_text() == "two\n"


@pytest.mark.adversarial
def test_a_row_that_one_agent_has_takes_no_more_tickets(repo: Path) -> None:
    break_down(repo, *TWO)
    ok(repo, "start", "1.1")
    do_part(repo, "1.1", "src/a/x/m.py")
    ok(repo, "end", "1.1")
    ok(repo, "join", "1.1")
    break_down(repo, TWO[0])
    ok(repo, "start", "1")
    assert "is with one agent already" in refused(repo, "reopen", "1.1", "--reason", "CI is red")
    break_down(repo, *TWO)
    assert "The plan lists ticket 1.2" in ok(repo, "next")
    assert "is with one agent already" in refused(repo, "start", "1.2")
    finish(repo, 1)
    assert "ticket 1.2 of this row did not end" in refused(repo, "end", "1")


def test_a_ticket_inside_a_row_asks_pauses_and_wakes_by_its_id(repo: Path) -> None:
    break_down(repo, *TWO)
    ok(repo, "goal", "Measure A.", "--rows", "1")
    ok(repo, "start", "1.1", "1.2")
    ok(repo, "agent", "1.1", "agent-7")
    ok(repo, "ask", "1.1", "Which set?")
    ok(repo, "pause", "1.2", "--until", "test -f DONE")
    text = ok(repo, "next")
    assert "Ticket 1.1 asks: Which set?" in text and "Ticket 1.2 waits (" in text
    message = ok(repo, "answer", "1.1", "Set B")
    assert "agent-7" in message and "MESSAGE: Ticket 1.1. You asked" in message
    (held_ticket(repo, "1.2").folder / "DONE").write_text("")
    assert "Ticket 1.2: `test -f DONE` exits 0. Wake it." in ok(repo, "watch")
    assert "BRIEF: You own ticket 1.2" in ok(repo, "wake", "1.2")


def test_a_run_with_tickets_is_done_only_after_its_row_closed_and_the_full_form_passed(
    repo: Path,
) -> None:
    """The whole path: tickets, row, merge and the pass on the present commit."""
    break_down(repo, *TWO)
    allow_merge(repo)
    ok(repo, "goal", "Measure A.", "--rows", "1")
    ok(repo, "start", "1.1", "1.2")
    for ident, file in (("1.1", "src/a/x/m.py"), ("1.2", "src/a/y/m.py")):
        do_part(repo, ident, file)
        ok(repo, "end", ident)
        ok(repo, "join", ident)
    ok(repo, "verify")
    assert verdict(repo) == "RUN CONTINUES", "a pass before the row has closed is not the end"
    ok(repo, "start", "1")
    finish(repo, 1)
    ok(repo, "end", "1")
    assert verdict(repo) == "RUN CONTINUES", "the row is not merged"
    git(repo, "merge", "-q", "--no-edit", state(repo, 1).branch)
    text = ok(repo, "check")
    assert text.startswith("RUN CONTINUES") and "not run on the present commit" in text
    add_code(repo, "unfinished = 1\n")
    assert "RESULT  FAIL: src/a/m.py" in refused(repo, "verify")
    assert verdict(repo) == "RUN CONTINUES"
    add_code(repo, "whole = 1\n")
    ok(repo, "verify")
    assert verdict(repo) == "RUN DONE"


@pytest.mark.adversarial
def test_the_form_is_that_of_the_ticket_and_not_of_its_row(repo: Path) -> None:
    """A marginal row that holds an important ticket closes on the full form too."""
    set_importance(repo, 1, "marginal")
    break_down(repo, *TWO)
    ok(repo, "start", "1.1", "1.2")
    parts = [held_ticket(repo, ident).folder.name for ident in ("1.1", "1.2")]
    for ident, file in (("1.1", "src/a/x/m.py"), ("1.2", "src/a/y/m.py")):
        do_part(repo, ident, file)
        ok(repo, "end", ident)
        ok(repo, "join", ident)
    ok(repo, "start", "1")
    finish(repo, 1)
    ok(repo, "end", "1")
    assert calls(repo) == [
        f"fast {parts[0]}",
        f"full {parts[1]}",
        f"full {state(repo, 1).folder.name}",
    ]


def test_a_marginal_ticket_of_an_important_row_ends_on_the_fast_form(repo: Path) -> None:
    break_down(repo, *TWO)
    ok(repo, "start", "1.1")
    held = do_part(repo, "1.1", "src/a/x/m.py", "unfinished = 1\n")
    ok(repo, "end", "1.1")
    assert calls(repo) == [f"fast {held.folder.name}"]


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("at_start", "changed_by_the_lead", "later"),
    [
        ("marginal", True, "important"),
        ("important", True, "marginal"),
        ("important", False, "marginal"),
    ],
)
def test_a_ticket_is_marginal_only_when_both_plans_say_so(
    repo: Path, at_start: str, changed_by_the_lead: bool, later: str
) -> None:
    break_down(repo, TWO[0].replace("marginal", at_start))
    ok(repo, "start", "1.1")
    held = held_ticket(repo, "1.1")
    break_down(repo if changed_by_the_lead else held.folder, TWO[0].replace("marginal", later))
    do_part(repo, "1.1", "src/a/x/m.py", "unfinished = 1\n")
    assert "RESULT  FAIL" in refused(repo, "end", "1.1")
    assert calls(repo) == [f"full {held.folder.name}"]


def ask_and_answer(repo: Path, ident: str, question: str) -> None:
    ok(repo, "ask", ident, question)
    ok(repo, "answer", ident, f"Yes to {ident}")
    git(held_ticket(repo, ident).folder, "commit", "-qam", "question")


def test_the_questions_of_two_tickets_join_without_a_conflict(repo: Path) -> None:
    """Each is written at the end of one table, in the branch of its own ticket."""
    break_down(repo, *TWO)
    ok(repo, "start", "1.1", "1.2")
    ask_and_answer(repo, "1.1", "Is A | B enough?")
    ask_and_answer(repo, "1.2", "Is C enough?")
    for ident, file in (("1.1", "src/a/x/m.py"), ("1.2", "src/a/y/m.py")):
        do_part(repo, ident, file)
        ok(repo, "end", ident)
        ok(repo, "join", ident)
    ok(repo, "reopen", "1.1", "--reason", "One more case")
    ask_and_answer(repo, "1.1", "Is D enough?")
    write_note(held_ticket(repo, "1.1"))
    ok(repo, "end", "1.1")
    ok(repo, "join", "1.1")
    ok(repo, "start", "1")
    home = state(repo, 1).folder
    text = (home / "docs" / "plan" / "PLAN.md").read_text()
    asked = [line.split(" | ")[0] for line in text.split("\n") if "| Yes to 1." in line]
    assert asked == ["| Is A \\| B enough?", "| Is C enough?", "| Is D enough?"]
    before = (repo / "docs" / "plan" / "PLAN.md").read_text()
    added = [line for line in text.split("\n") if "| Yes to 1." not in line]
    assert "\n".join(added) == before, "nothing else in the plan changed"
    assert len(git(home, "log", "-1", "--format=%P").split()) == 2, "it is a merge commit"


@pytest.mark.adversarial
def test_a_plan_that_a_ticket_changed_otherwise_still_conflicts(repo: Path) -> None:
    """Only the lines that the tool wrote are joined by the tool."""
    break_down(repo, *TWO)
    ok(repo, "start", "1.1", "1.2")
    ask_and_answer(repo, "1.1", "Is A enough?")
    ask_and_answer(repo, "1.2", "Is C enough?")
    plan = held_ticket(repo, "1.2").folder / "docs" / "plan" / "PLAN.md"
    plan.write_text(plan.read_text().replace("Each is asked once.", "Each is asked twice."))
    for ident, file in (("1.1", "src/a/x/m.py"), ("1.2", "src/a/y/m.py")):
        do_part(repo, ident, file)
        git(held_ticket(repo, ident).folder, "commit", "-qam", "plan", "--allow-empty")
        ok(repo, "end", ident)
    ok(repo, "join", "1.1")
    assert "does not join (docs/plan/PLAN.md)" in refused(repo, "join", "1.2")
    assert git(plan.parents[3] / "1-method-a-is-measured", "status", "--porcelain") == ""


# -- the chain from a ticket to the end goal ---------------------------------------------

GOAL = "Method A reaches a lower error than method B on the same data."
CHAIN_TABLE = """## At a glance

TL;DR: We measure two methods and compare them.

| Row | In plain words | Why it is needed | How it helps | Needed or optional |
| --- | --- | --- | --- | --- |
| 1 | Measure method A | There is no number for A | One side of the comparison | needed |
| 2 | Measure method B | There is no number for B | The other side of it | needed |
| 3 | Compare the methods | The question stays open | It answers the goal | needed |

## Overview

| Part | What it settles | Rows |
| --- | --- | --- |
| Measurements, both methods | Each method has an error | 1, 2 |
| Comparison | Which error is lower | 3 |

## Tickets

| # | Ticket | Done when | Importance | Touches | Waits for | Used by | Lost without it |
| --- | --- | --- | --- | --- | --- | --- | --- |
{lines}

## Open decisions"""


def chained(repo: Path, *tickets: str) -> None:
    """Write tickets with their chains, each as ``id | importance | used by | lost``."""
    (repo / "CLAUDE.md").write_text(f"# Project\n\n## The end goal\n\n> {GOAL}\n\n## Rules\n")
    lines = []
    for one in tickets:
        ident, weight, used, lost = (cell.strip() for cell in one.split("|"))
        row, part = ident.split(".")
        folder = f"src/{'abc'[int(row) - 1]}/{part}"
        lines.append(
            f"| {ident} | Output {ident} | `pytest` passes | {weight} | `{folder}` | — | {used} "
            f"| {lost} |"
        )
    plan = repo / "docs" / "plan" / "PLAN.md"
    table = CHAIN_TABLE.format(lines="\n".join(lines))
    plan.write_text(plan.read_text().replace("## Open decisions", table, 1))
    git(repo, "add", "--", "CLAUDE.md", "docs")
    git(repo, "commit", "-qm", "tickets with chains")


def change_plan(repo: Path, old: str, new: str) -> None:
    plan = repo / "docs" / "plan" / "PLAN.md"
    assert old in plan.read_text()
    plan.write_text(plan.read_text().replace(old, new, 1))
    git(repo, "commit", "-qam", "change the plan")


def refused_everywhere(repo: Path, ident: str, reason: str) -> None:
    """The ticket does not start, the lead is told why, and the question gets no other answer."""
    assert reason in refused(repo, "start", ident)
    assert reason in refused(repo, "chain", ident)
    text = ok(repo, "next")
    assert reason in text and ident not in text.split("Dispatch now")[-1].split("Held")[0]


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("1.1 | — | — | No error is known", "ticket 1.1 names nothing that uses it"),
        ("1.1 | important | not-verified | No error is known", "names nothing that uses it"),
        ("1.1 | — | 1 | —", "ticket 1.1 does not say what would be lost without it"),
        ("1.1 | — | 1 | Nothing", "ticket 1.1 does not say what would be lost without it"),
    ],
)
def test_a_chain_with_a_missing_part_is_refused(repo: Path, line: str, reason: str) -> None:
    chained(repo, line)
    refused_everywhere(repo, "1.1", reason)


@pytest.mark.adversarial
@pytest.mark.parametrize("weight", ["important", "marginal"])
@pytest.mark.parametrize("user", ["9", "1.9", "The paper", "1, The paper"])
def test_a_user_that_does_not_exist_is_refused(repo: Path, weight: str, user: str) -> None:
    """Also beside a user that exists, and in a marginal ticket: what is stated is true."""
    chained(repo, f"1.1 | {weight} | {user} | No error is known")
    name = user.removeprefix("1, ")
    refused_everywhere(repo, "1.1", f"ticket 1.1 is used by '{name}', which is no row, no ticket")


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("lines", "circle"),
    [
        (("1.1 | — | 1.1 | X",), "1.1"),
        (("1.1 | — | 1.2 | X", "1.2 | — | 1.1 | Y"), "1.1, 1.2"),
        (("1.1 | — | 2.1 | X", "2.1 | marginal | 1.1 | Y"), "1.1, 2.1"),
        (("1.1 | — | 1.2 | X", "1.2 | — | 1.3 | Y", "1.3 | — | 1.2 | Z"), "1.1, 1.2, 1.3"),
    ],
)
def test_a_chain_that_runs_in_a_circle_is_refused(
    repo: Path, lines: tuple[str, ...], circle: str
) -> None:
    chained(repo, *lines)
    refused_everywhere(repo, "1.1", f"it runs in a circle through {circle}.")


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("old", "new", "stop"),
    [
        ("| 1, 2 |\n| Comp", "| 2 |\n| Comp", "it stops at row 1, which is in no part of"),
        ("10 minutes | open", "10 minutes | dropped", "it stops at row 1, which is dropped"),
        ("| 1 | No error", "| 1.2 | No error", "at ticket 1.2, which names no user that exists"),
    ],
)
def test_a_chain_that_stops_before_the_goal_is_refused(
    repo: Path, old: str, new: str, stop: str
) -> None:
    chained(repo, "1.1 | — | 1 | No error is known", "1.2 | marginal | — | —")
    ok(repo, "chain", "1.1")
    change_plan(repo, old, new)
    reason = "ticket 1.1 has a chain that does not reach the end goal: "
    said = refused(repo, "chain", "1.1")
    assert reason in said and stop in said
    assert stop in refused(repo, "start", "1.1")


@pytest.mark.adversarial
def test_a_chain_needs_the_words_of_the_user_for_the_goal(repo: Path) -> None:
    chained(repo, "1.1 | — | 1 | No error is known")
    for text in ("# Project\n", "## The end goal\n\nNot quoted.\n", "## The end goal\n\n> TODO\n"):
        (repo / "CLAUDE.md").write_text(text)
        git(repo, "commit", "-qam", "goal")
        assert "CLAUDE.md states no end goal as quoted lines" in refused(repo, "start", "1.1")


def test_a_chain_through_a_ticket_and_a_row_reaches_the_goal_and_is_printed(repo: Path) -> None:
    """The answer holds each link, what is lost without it, and the user's words at the end."""
    chained(
        repo,
        "1.1 | — | 1.2 | The model has no input",
        "1.2 | — | 9.9; 1 | Method A has no error",
        "2.1 | — | 3.1 | Method B has no error",
        "3.1 | — | comparison | No table shows both",
        "2.2 | — | Measurements, both methods; 3 | The spread is unknown",
    )
    assert "is used by '9.9'" in refused(repo, "start", "1.1")
    change_plan(repo, "9.9; 1 |", "1 |")
    assert ok(repo, "chain", "1.1").splitlines() == [
        "How ticket 1.1 helps the end goal:",
        "- Ticket 1.1 produces: Output 1.1",
        "    Without it: The model has no input",
        "    Used by: ticket 1.2",
        "- Ticket 1.2 produces: Output 1.2",
        "    Without it: Method A has no error",
        "    Used by: row 1",
        "- Row 1 produces: Measure method A",
        "    Why it is needed: There is no number for A",
        "    How it helps: One side of the comparison",
        "    Used by: the part 'Measurements, both methods' of the end goal",
        "    State: row 1 · open",
        "- The part 'Measurements, both methods' of the end goal settles: Each method has an error",
        f'- The end goal, in the words of CLAUDE.md: "{GOAL}"',
        "The names and the links were checked. Whether each claim is true was not: the plan critic "
        "and the user judge that.",
    ]
    other = ok(repo, "chain", "2.1")
    assert "Used by: ticket 3.1" in other and "Used by: the part 'Comparison'" in other
    assert "Row 3" not in other, "ticket 3.1 names the part itself"
    both = "Used by: row 3, the part 'Measurements, both methods' of the end goal"
    assert both in ok(repo, "chain", "2.2")
    ok(repo, "start", "1.1", "2.1")


def test_one_user_that_leads_to_the_goal_is_enough(repo: Path) -> None:
    chained(repo, "1.1 | — | 1.2, 1 | X", "1.2 | marginal | — | —")
    ok(repo, "start", "1.1")
    assert "Used by: ticket 1.2, row 1" in ok(repo, "chain", "1.1")


def test_a_marginal_ticket_needs_no_chain(repo: Path) -> None:
    chained(repo, "1.1 | marginal | — | —")
    ok(repo, "start", "1.1")
    text = ok(repo, "chain", "1.1")
    assert "Used by: not stated (a marginal ticket need not). It is a part of row 1" in text
    assert "- Row 1 produces: Measure method A" in text and GOAL in text


def test_a_whole_row_states_its_chain_in_the_glance_and_the_overview(repo: Path) -> None:
    chained(repo)
    text = ok(repo, "chain", "3")
    assert "- Row 3 produces: Compare the methods\n    Why it is needed: The question stays" in text
    assert "'Comparison' of the end goal settles: Which error is lower" in text and GOAL in text
    ok(repo, "start", "2")
    assert "the plan has no row 9" in refused(repo, "chain", "9")


def test_a_plan_from_before_the_chain_keeps_working(repo: Path) -> None:
    """Without tickets, an Overview or a goal, and with a table of the earlier columns."""
    ok(repo, "start", "5")
    assert "row 1, which is in no part of '## Overview'" in refused(repo, "chain", "1")
    chained(repo)
    text = (repo / "docs" / "plan" / "PLAN.md").read_text()
    change_plan(repo, text[text.index("## Tickets") : text.index("## Open decisions")], "")
    break_down(repo, *TWO)
    assert "start 1.1 1.2`" in ok(repo, "next")
    ok(repo, "start", "1.1", "1.2")
    said = ok(repo, "chain", "1.2")
    assert "Used by: not stated (the table is older than its chain columns)" in said
    assert GOAL in said


@pytest.mark.adversarial
def test_a_table_with_one_of_the_two_chain_columns_is_refused(repo: Path) -> None:
    chained(repo, "1.1 | — | 1 | X")
    change_plan(repo, "| Used by |", "| Helps |")
    assert "exactly the columns" in refused(repo, "start", "1.1")


# -- what a marginal and an important ticket have to pass --------------------------------

IMPORTANT = "| 1.1 | The input is read | `pytest` passes | important | `src/a/x` | — |"
CODE = "src/a/x/m.py"


def unreviewed(repo: Path, *lines: str, approved: bool = True) -> module.Ticket:
    """Start ticket 1.1 and do its work, but no review."""
    break_down(repo, *(lines or (IMPORTANT,)), approved=approved)
    ok(repo, "start", "1.1")
    held = held_ticket(repo, "1.1")
    commit_file(held, CODE, "x = 1\n")
    write_note(held)
    return held


def withdraw(repo: Path) -> None:
    """Take the user's approval of the breakdown of row 1 back, as the user does."""
    with typing_yes():
        assert step_record.cmd_approve_breakdown(repo, 1, "A. Person", withdraw=True) == 0
    git(repo, "commit", "--allow-empty", "-qam", "no approval")


def commit_file(held: module.Ticket, file: str, text: str) -> None:
    path = held.folder / file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    git(held.folder, "add", "--", file)
    git(held.folder, "commit", "-qm", file)


def test_an_approved_marginal_ticket_ends_and_joins_without_a_review(repo: Path) -> None:
    held = unreviewed(repo, TWO[0])
    ok(repo, "end", "1.1")
    ok(repo, "join", "1.1")
    assert calls(repo) == [f"fast {held.folder.name}"]
    assert "without the user's approval" not in ok(repo, "next")


@pytest.mark.adversarial
def test_a_marginal_ticket_that_nobody_approved_needs_what_important_work_needs(
    repo: Path,
) -> None:
    """The run goes on without a person: the ticket gets the full check and a review."""
    held = unreviewed(repo, TWO[0], approved=False)
    command = "`python3 tools/approve.py` lists the mark of row 1"
    assert "Importance: important, because the user has not" in module.Tickets(repo).brief(held)
    text = ok(repo, "next")
    assert "ticket 1.1: counts as important" in text and command in text
    said = refused(repo, "end", "1.1")
    assert "has not approved the breakdown" in said
    assert "approval of row 1, which `python3 tools/approve.py` lists" in said
    review(repo, held)
    ok(repo, "end", "1.1")
    ok(repo, "join", "1.1")
    assert calls(repo) == [f"full {held.folder.name}"]


@pytest.mark.adversarial
def test_an_approval_in_the_plan_of_the_ticket_does_not_count(repo: Path) -> None:
    """The user approves in the lead's checkout, and an agent writes in its worktree."""
    held = unreviewed(repo, TWO[0], approved=False)
    assert approve(held.folder, 1)
    git(held.folder, "commit", "-qam", "approval")
    assert "has not approved the breakdown" in refused(repo, "end", "1.1")


@pytest.mark.adversarial
def test_a_ticket_cannot_approve_what_it_changed_in_its_own_plan(repo: Path) -> None:
    """The lead's approval holds, and that of the worktree fits only the worktree's plan."""
    held = unreviewed(repo, TWO[0])
    plan = held.folder / "docs" / "plan" / "PLAN.md"
    plan.write_text(plan.read_text().replace(TWO[0], TWO[0].replace("read", "kept")))
    assert approve(held.folder, 1)
    git(held.folder, "commit", "-qam", "another ticket, approved by its own agent")
    assert "It needs a review" in refused(repo, "end", "1.1")


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("before", "later"),
    [
        (TWO[:1], ("| 1.1 | The input is read | `pytest` passes | marginal | `src/a` | — |",)),
        (TWO[:1], ("| 1.1 | The input is kept | `pytest` passes | marginal | `src/a/x` | — |",)),
        (TWO, (TWO[0], TWO[1].replace("| — | `src", "| marginal | `src"))),
        (TWO[:1], TWO),
    ],
    ids=["its folders", "its sentence", "a lowered sibling", "a new sibling"],
)
def test_the_merge_of_a_marginal_ticket_needs_an_approval_that_still_fits(
    repo: Path, before: tuple[str, ...], later: tuple[str, ...]
) -> None:
    """It ended while the approval held. The plan changed before the merge."""
    held = unreviewed(repo, *before)
    ok(repo, "end", "1.1")
    plan = repo / "docs" / "plan" / "PLAN.md"
    plan.write_text(plan.read_text().replace("\n".join(before), "\n".join(later)))
    git(repo, "commit", "-qam", "another breakdown")
    said = refused(repo, "join", "1.1")
    assert "has not approved the breakdown" in said and "tickets.py reopen 1.1" in said
    home = held.folder.parent / "1-method-a-is-measured"
    assert not (home / CODE).exists()
    assert 1 in step_record.approved_breakdowns(repo), "the earlier approval stays on file"


@pytest.mark.adversarial
def test_a_marginal_row_is_merged_unreviewed_only_while_its_approval_fits(repo: Path) -> None:
    """`next` lets the lead merge it. A row that lost its approval gets a review first."""
    set_importance(repo, 1, "marginal")
    allow_merge(repo)
    ok(repo, "goal", "Measure A.", "--rows", "1")
    ok(repo, "start", "1")
    finish(repo, 1)
    ok(repo, "end", "1")
    assert "The user allowed the merge" in ok(repo, "next")
    withdraw(repo)
    text = ok(repo, "next")
    assert "The user allowed the merge" not in text and "tickets.py reopen 1" in text
    ok(repo, "reopen", "1", "--reason", "It needs a review")
    write_note(state(repo, 1))
    review(repo, state(repo, 1))
    ok(repo, "end", "1")
    assert "The user allowed the merge" in ok(repo, "next")
    commit_file(state(repo, 1), "src/a/m.py", "x = 2\n")
    assert "The user allowed the merge" not in ok(repo, "next"), "nobody reviewed this commit"


NOT_FILED = "no reviewer has filed a review of its committed work (1 files"


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "record",
    [
        None,
        "reviewed-state: {state}\nreviewed-by: agent-8\n\nNo findings\n",
        "reviewed-state: {state}\nreviewed-by: reviewer-1 (independent-reviewer)\n",
        "# Review\n\nState: {state}\nFiled by: agent-8 (independent-reviewer)\n\nNo findings\n",
    ],
)
def test_a_record_that_the_author_writes_is_not_a_review(repo: Path, record: str | None) -> None:
    """Before, two lines that any agent could write ended an important ticket (rule 4.4)."""
    held = unreviewed(repo)
    ok(repo, "agent", "1.1", "agent-7")
    if record is not None:
        text = record.replace("{state}", filing.state(held.folder))
        commit_file(held, "docs/reviews/a.md", text)
    said = refused(repo, "end", "1.1")
    assert NOT_FILED in said and "tools/review.py prompt" in said
    assert ("was not filed by a reviewer" in said) == (record is not None)
    assert calls(repo) == [], "the slow check waits for the review"
    review(repo, held, "agent-8")
    ok(repo, "end", "1.1")


@pytest.mark.adversarial
@pytest.mark.parametrize("agent", ["", "row-worker", "general-purpose", "Independent-Reviewer"])
def test_only_a_reviewer_files_a_review(repo: Path, agent: str) -> None:
    """The session and every other kind of agent are refused, whatever name they give."""
    held = unreviewed(repo)
    done = filing.file_review(held.folder, by="agent-8", agent=agent)
    assert done.returncode == 2 and "independent-reviewer" in done.stderr
    assert not (held.folder / "docs" / "reviews").exists()
    assert NOT_FILED in refused(repo, "end", "1.1")


@pytest.mark.adversarial
def test_the_agent_of_a_ticket_does_not_review_its_own_work(repo: Path) -> None:
    held = unreviewed(repo)
    ok(repo, "agent", "1.1", "agent-7")
    review(repo, held, "agent-7")
    assert "the review of its work was filed by its own agent" in refused(repo, "end", "1.1")
    review(repo, held, "agent-8")
    ok(repo, "end", "1.1")


@pytest.mark.adversarial
def test_the_author_answers_below_the_review_and_changes_nothing_above(repo: Path) -> None:
    held = unreviewed(repo)
    done = filing.file_review(held.folder, by="agent-8", findings=filing.ONE_MAJOR)
    assert done.returncode == 0 and "1 major" in done.stdout, done.stdout + done.stderr
    record = next((held.folder / "docs" / "reviews").glob("review-*.md"))
    filed = record.read_text()
    assert "## Answers of the author" in filed
    record.write_text(filed.replace("MAJOR", "MINOR"))
    git(held.folder, "add", "--", "docs/reviews")
    git(held.folder, "commit", "-qm", "a softer finding")
    said = refused(repo, "end", "1.1")
    assert NOT_FILED in said and "was edited above the answers" in said
    record.write_text(filed + "\n1. Fixed: an empty input now raises.\n")
    git(held.folder, "commit", "-qam", "the answer")
    ok(repo, "end", "1.1")


@pytest.mark.adversarial
def test_a_change_after_the_review_is_noticed(repo: Path) -> None:
    """Every file of the work counts, and the records that closing writes do not."""
    held = unreviewed(repo)
    review(repo, held)
    commit_file(held, "docs/plan/queue.md", "Closing.\n")
    commit_file(held, "memory/attempts.jsonl", "{}\n")
    for file in (CODE, "tests/test_new.py", "notes.md", "docs/plan/frozen/x.yaml"):
        commit_file(held, file, "y = 2\n")
        assert "before a later change" in refused(repo, "end", "1.1"), file
        git(held.folder, "revert", "--no-edit", "HEAD")
    ok(repo, "end", "1.1")


@pytest.mark.adversarial
def test_a_review_belongs_to_one_ticket(repo: Path) -> None:
    """Two tickets with no file of their own would otherwise have the same state."""
    break_down(repo, IMPORTANT, TWO[1])
    ok(repo, "start", "1.1", "1.2")
    one, two = held_ticket(repo, "1.1"), held_ticket(repo, "1.2")
    for held in (one, two):
        write_note(held)
    review(repo, one)
    ok(repo, "end", "1.1")
    for path in sorted((one.folder / "docs" / "reviews").iterdir()):
        commit_file(two, f"docs/reviews/{path.name}", path.read_text())
    assert "(0 files, state" in refused(repo, "end", "1.2")


@pytest.mark.adversarial
def test_the_stricter_plan_decides_whether_a_review_is_needed(repo: Path) -> None:
    held = unreviewed(repo, TWO[0])
    plan = held.folder / "docs" / "plan" / "PLAN.md"
    plan.write_text(plan.read_text().replace("| marginal |", "| important |"))
    git(held.folder, "commit", "-qam", "it matters more")
    assert "It needs a review" in refused(repo, "end", "1.1")


@pytest.mark.adversarial
def test_a_load_bearing_row_needs_two_reviewers(repo: Path) -> None:
    set_importance(repo, 1, "important, load-bearing")
    ok(repo, "start", "1")
    finish(repo, 1, reviewed=False)
    review(repo, state(repo, 1), "agent-8", "agent-8")
    assert "one reviewer filed a review of it, not two" in refused(repo, "end", "1")
    review(repo, state(repo, 1), "agent-9")
    ok(repo, "end", "1")


@pytest.mark.adversarial
def test_a_row_with_an_important_ticket_needs_a_review_of_the_joined_work(repo: Path) -> None:
    """The review of its ticket is of another state than the row."""
    held = unreviewed(repo)
    review(repo, held)
    ok(repo, "end", "1.1")
    ok(repo, "join", "1.1")
    set_importance(repo, 1, "marginal")
    ok(repo, "start", "1")
    finish(repo, 1, reviewed=False)
    said = refused(repo, "end", "1")
    assert "because it is important" in said and "of another ticket" in said
    review(repo, state(repo, 1), marginal=True)
    ok(repo, "end", "1")


def test_a_setup_row_ends_without_a_review(repo: Path) -> None:
    ok(repo, "start", "5")
    held = state(repo, 5)
    record = held.folder / "docs" / "plan" / "steps" / held.stem
    block = "## Result\n\n```\nimported\n```\n"
    record.write_text(record.read_text().replace("## Result\n", block, 1))
    done = [PYTHON, "tools/step_record.py", "done", "5"]
    subprocess.run(done, cwd=held.folder, check=True, capture_output=True)
    commit_file(held, "src/read.py", "x = 1\n")
    write_note(held)
    ok(repo, "end", "5")


@pytest.mark.adversarial
def test_a_follow_up_is_reviewed_when_it_changes_the_work(repo: Path) -> None:
    held = unreviewed(repo)
    review(repo, held)
    ok(repo, "end", "1.1")
    ok(repo, "join", "1.1")
    ok(repo, "reopen", "1.1", "--reason", "State one more limit")
    write_note(held)
    ok(repo, "end", "1.1")
    ok(repo, "join", "1.1")
    ok(repo, "reopen", "1.1", "--reason", "Correct the reader")
    commit_file(held, CODE, "x = 2\n")
    write_note(held)
    assert "It needs a review" in refused(repo, "end", "1.1")
    review(repo, held)
    ok(repo, "end", "1.1")


def shown_state(folder: Path) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
    command = [PYTHON, ".claude/hooks/stop_gate.py", "--state"]
    return subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True, check=False)


@pytest.mark.adversarial
def test_the_state_of_a_review_is_never_the_hash_of_nothing(repo: Path) -> None:
    """Once the work is committed, nothing differs from the last commit (rule 4.4)."""
    held = unreviewed(repo)
    done = shown_state(held.folder)
    assert done.returncode == 0 and f"  {CODE}" in done.stdout, done.stderr
    assert "e3b0c44298fc1c14" not in done.stdout and "tools/review.py prompt" in done.stdout
    (held.folder / CODE).write_text("x = 2\n")
    assert "commit the work first" in shown_state(held.folder).stderr
    empty = shown_state(repo)
    assert empty.returncode == 1 and "Nothing in src/ differs" in empty.stderr
    assert "reviewed-state" not in empty.stdout


@pytest.mark.adversarial
def test_the_user_approves_the_breakdown_of_one_row(repo: Path) -> None:
    """The entry holds the name, the time and what was approved, and the newest one decides."""
    tool = [PYTHON, "tools/step_record.py", "approve", "breakdown"]

    def said(*args: str) -> tuple[int, str]:
        done = as_user([*tool, *args], repo)
        return done.returncode, done.stdout

    for args, reason in (
        (("--by", "A"), "--row states"),
        (("--by", "A", "--row", "1"), "marks nothing in row 1"),
        (("--by", "A", "--row", "9"), "marks nothing in row 9"),
    ):
        code, text = said(*args)
        assert code == 1 and reason in text
    break_down(repo, *TWO, approved=False)
    plan = repo / "docs" / "plan" / "PLAN.md"
    for name in ("A. Person", "B,  Person"):
        code, text = said("--by", name, "--row", "1")
        assert code == 0 and "nobody reviews it" in text and "ticket 1.1." in text
    assert "Breakdown approved" not in plan.read_text(), "the approval is an entry, not a line"
    signed = [entry.by for entry, _ in approvals.of(repo).find("breakdown", row=1)]
    assert signed == ["B, Person", "A. Person"], "newest first"
    tickets = module.Tickets(repo)
    assert tickets.approved(tickets.plan(), 1)
    plan.write_text(plan.read_text().replace("Status: approved", "Status: draft"))
    assert "is not approved" in said("--by", "A", "--row", "1")[1]
