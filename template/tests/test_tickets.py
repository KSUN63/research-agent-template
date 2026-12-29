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
    command = f"{sys.executable} tools/tickets.py end 1 > .scratchpad/end.txt 2>&1; touch {done}"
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
