"""Tests of ``tools/tickets.py`` and of the guards in the worktrees that it makes.

Every command runs as a subprocess against a temporary repository, as an agent runs it.
"""

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))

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
# The real command needs uv and a whole project; tests/test_verify.py covers it.
VERIFY = """import pathlib, sys
assert sys.argv[1:] == ["--fast"]
broken = [str(p) for p in pathlib.Path("src").rglob("*.py") if "broken" in p.read_text()]
print("RESULT  FAIL: " + broken[0] if broken else "RESULT  PASS")
sys.exit(bool(broken))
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
        [sys.executable, str((where or repo) / "tools" / "tickets.py"), *args],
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


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository with the tools, the hooks and an approved plan of five rows."""
    root = tmp_path / "project"
    for folder in ("tools", ".claude/hooks"):
        shutil.copytree(
            ROOT / folder, root / folder, ignore=shutil.ignore_patterns("__pycache__", "*_cache")
        )
    shutil.copy(ROOT / ".gitignore", root / ".gitignore")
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
        [sys.executable, str(ROOT / "tools" / "environment.py"), "template"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    (root / ".local" / "environment.json").write_text(environment)
    git(root, "init", "-q")
    git(root, "config", "user.name", "t")
    git(root, "config", "user.email", "t@example.org")
    git(root, "add", "--", ".gitignore", "docs", "tools", "tests", ".claude")
    git(root, "commit", "-qm", "init")
    return root


def state(repo: Path, row: int) -> module.Ticket:
    return module.Tickets(repo).find(row)


def finish(repo: Path, row: int, verdict: str = "confirmed") -> None:
    """Do the work of a row's agent: the result, the handoff note and the commit."""
    held = state(repo, row)
    record = held.folder / "docs" / "plan" / "steps" / held.stem
    text = record.read_text()
    for old, new in (
        ("## Result\n", "## Result\n\nThe error is 4.1.\n"),
        ("Verdict: —", f"Verdict: {verdict}"),
        ("## Consequence for the plan\n", "## Consequence for the plan\n\nNone.\n"),
    ):
        text = text.replace(old, new, 1)
    record.write_text(text)
    write_note(held)


def write_note(held: module.Ticket) -> None:
    held.note.write_text(held.note.read_text().replace("TODO", "Nothing failed."))
    git(held.folder, "add", "--", "docs")
    git(held.folder, "commit", "-qm", f"row {held.row}")


def allow_merge(repo: Path) -> None:
    path = repo / "docs" / "plan" / "README.md"
    path.write_text(
        path.read_text() + "\n| May the agent merge a finished row? | yes | A. Person |\n"
    )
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


@pytest.mark.adversarial
def test_start_refuses_while_the_plan_is_not_committed_or_not_approved(repo: Path) -> None:
    plan = repo / "docs" / "plan" / "PLAN.md"
    plan.write_text(plan.read_text().replace("Status: approved", "Status: draft"))
    assert "not committed" in refused(repo, "start", "1")
    git(repo, "commit", "-qam", "draft")
    assert "no locked record" in refused(repo, "start", "1")
    assert len(git(repo, "worktree", "list").splitlines()) == 1
    assert "step/1" not in git(repo, "branch")
    ok(repo, "goal", "Measure.")
    assert verdict(repo) == "RUN WAITS"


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
    git(repo, "commit", "-qam", "importance")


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


@pytest.mark.adversarial
def test_a_ticket_whose_fast_check_fails_does_not_end(repo: Path) -> None:
    """The check runs in the ticket's worktree: the lead's checkout passes all the while."""
    ok(repo, "start", "1")
    held = state(repo, 1)
    code = held.folder / "src" / "a" / "m.py"
    code.parent.mkdir(parents=True)
    code.write_text("broken = 1\n")
    git(held.folder, "add", "--", "src")
    finish(repo, 1)
    said = refused(repo, "end", "1")
    assert "verify.py --fast` fails" in said and "RESULT  FAIL: src/a/m.py" in said
    assert state(repo, 1).state == module.WORKING
    code.write_text("whole = 1\n")
    git(held.folder, "commit", "-qam", "correct the code")
    ok(repo, "end", "1")


@pytest.mark.adversarial
def test_a_fast_check_that_cannot_run_is_not_a_pass(repo: Path) -> None:
    ok(repo, "start", "1")
    git(state(repo, 1).folder, "rm", "-q", "tools/verify.py")
    finish(repo, 1)
    assert "verify.py --fast` fails" in refused(repo, "end", "1")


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
        [sys.executable, str(repo / ".claude" / "hooks" / hook)],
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
    git(repo, "commit", "-qam", "row 5 changes a check")
    ok(repo, "start", "5")
    held = state(repo, 5)
    record = held.folder / "docs" / "plan" / "steps" / held.stem
    record.write_text(
        record.read_text().replace("## Result\n", "## Result\n\n```\n$ pytest\n1 passed\n```\n", 1)
    )
    step = [sys.executable, "tools/step_record.py", "done", "5"]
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


def break_down(repo: Path, *lines: str) -> None:
    """Write the tickets of the plan and commit them."""
    plan = repo / "docs" / "plan" / "PLAN.md"
    text = plan.read_text().split("## Tickets")[0].split("## Open decisions")
    rest = plan.read_text().split("## Open decisions")[1]
    section = TICKETS.format(lines="\n".join(lines))
    plan.write_text(f"{text[0]}{section}\n## Open decisions{rest}")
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
    assert verdict(repo) == "RUN DONE"


def test_a_plan_without_tickets_keeps_its_state_files(repo: Path) -> None:
    ok(repo, "start", "1")
    folder = repo / ".local" / "tickets"
    assert [p.name for p in folder.iterdir()] == ["1.json"]
    assert set(json.loads((folder / "1.json").read_text())) == {
        *("row", "name", "branch", "worktree", "state", "agent", "job", "until", "question"),
        "reopened",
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
    by_hand = [sys.executable, "tools/step_record.py", "new", "1", "x", "--from-plan"]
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
