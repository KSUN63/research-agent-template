"""Probe B: what the dispatcher accepts. Run by `b_dispatcher.sh <generated project>`.

Each test builds the small repository of the project's own `tests/test_tickets.py` (its tools,
its hooks, an approved plan of five rows, and that file's stand-in for tools/verify.py), and
prints what the commands answer. A test passes when the behaviour that the report describes is
present.
"""

import json
import os
from pathlib import Path

from common import pretool
from test_tickets import (  # noqa: F401 - `repo` is the fixture
    add_code,
    allow_merge,
    calls,
    finish,
    git,
    ok,
    repo,
    settle,
    state,
    ticket,
)


def say(title: str, text: object) -> None:
    print(f"\n--- {title}\n{text}")


def test_b1_a_ticket_whose_agent_is_gone_stays_in_work(repo: Path) -> None:
    ok(repo, "goal", "Measure A.", "--rows", "1", "--turns", "4")
    ok(repo, "start", "1")
    ok(repo, "agent", "1", "agent-A")
    for turn in range(1, 5):  # nobody works, and nobody is running
        say(f"check, turn {turn}", ok(repo, "check").strip())
    held = json.loads((repo / ".local" / "tickets" / "1.json").read_text())
    say("the whole state of the ticket", held)
    assert held["state"] == "working"
    assert not any("time" in key or "start" in key or "seen" in key for key in held)
    say("a command to give a ticket up", ticket(repo, "cancel", "1").stderr.strip()[-200:])
    assert ticket(repo, "cancel", "1").returncode == 2


def test_b2_the_proof_of_the_full_verify_is_a_file_that_any_agent_can_write(repo: Path) -> None:
    settle(repo)
    say("check before", ok(repo, "check").strip())
    proof = repo / ".local" / "verified.json"
    event = {"tool_name": "Write", "cwd": str(repo), "tool_input": {"file_path": str(proof)}}
    say("the PreToolUse guards on a Write of .local/verified.json", pretool(repo, event))
    commit = git(repo, "rev-parse", "HEAD").strip()
    proof.write_text(json.dumps({"commit": commit, "passed": True, "said": ""}))
    after = ok(repo, "check")
    say("check after the file was written by hand", after.strip())
    say("runs of tools/verify.py in the main checkout", calls(repo))
    assert after.startswith("RUN DONE") and calls(repo) == []


def test_b3_the_agent_of_a_ticket_can_set_it_to_ended_through_the_linked_folder(repo: Path) -> None:
    ok(repo, "goal", "Measure A.", "--rows", "1")
    ok(repo, "start", "1")
    held = state(repo, 1)
    link = held.folder / ".local"
    say("the worktree's .local", f"symlink: {link.is_symlink()} -> {os.readlink(link)}")
    path = link / "tickets" / "1.json"
    event = {"tool_name": "Write", "cwd": str(held.folder), "tool_input": {"file_path": str(path)}}
    say("the PreToolUse guards on that Write", pretool(repo, event))
    values = json.loads(path.read_text())
    values["state"] = "ended"
    path.write_text(json.dumps(values))
    said = ok(repo, "next")
    say("next, with no result, no note, no review and no verify", said.strip())
    say("runs of tools/verify.py", calls(repo))
    assert "Row 1 ended on" in said and calls(repo) == []


def test_b4_end_does_not_compare_the_changed_files_with_the_touches_cell(repo: Path) -> None:
    ok(repo, "start", "1", "2")
    one = state(repo, 1)
    foreign = one.folder / "src" / "b" / "stolen.py"  # src/b is the folder of row 2, in work
    event = {"tool_name": "Write", "cwd": str(one.folder), "tool_input": {"file_path": str(foreign)}}
    say("the PreToolUse guards on a Write into the folder of row 2", pretool(repo, event))
    foreign.parent.mkdir(parents=True)
    foreign.write_text("x = 1\n")
    add_code(one.folder, "whole = 1\n")
    finish(repo, 1)
    said = ok(repo, "end", "1")
    say("end 1", said.strip())
    say("files of row 1", git(repo, "diff", "--name-only", f"HEAD...{one.branch}", "--", "src"))
    assert "ended" in said


def test_b5_a_row_that_ended_and_is_not_merged_no_longer_holds_its_folders(repo: Path) -> None:
    ok(repo, "start", "1")
    one = state(repo, 1)
    shared = Path("src") / "a" / "x" / "m.py"  # row 1 touches src/a, row 4 touches src/a/x
    (one.folder / shared).parent.mkdir(parents=True)
    (one.folder / shared).write_text("v = 1\n")
    git(one.folder, "add", "--", "src")
    git(one.folder, "commit", "-qm", "code of row 1")
    finish(repo, 1)
    ok(repo, "end", "1")
    say("next, row 1 ended and not merged", ok(repo, "next").strip())
    started = ticket(repo, "start", "4")
    say("start 4", (started.stdout + started.stderr).strip()[:300])
    assert started.returncode == 0
    four = state(repo, 4)
    say("does the worktree of row 4 hold the work of row 1?", (four.folder / shared).exists())
    (four.folder / shared).parent.mkdir(parents=True)
    (four.folder / shared).write_text("v = 2\n")
    git(four.folder, "add", "--", "src")
    git(four.folder, "commit", "-qm", "code of row 4")
    git(repo, "merge", "-q", "--no-edit", one.branch)
    merged = ticket(repo, "next")  # only to show that the tool still runs
    import subprocess

    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "merge", "--no-edit",
         four.branch], cwd=repo, capture_output=True, text=True)
    say("merge of row 4 after row 1", (done.stdout + done.stderr).strip())
    assert done.returncode != 0 and merged.returncode == 0


def test_b6_the_cap_and_the_right_to_merge_are_lines_that_no_guard_protects(repo: Path) -> None:
    readme = repo / "docs" / "plan" / "README.md"
    event = {
        "tool_name": "Edit",
        "cwd": str(repo),
        "tool_input": {
            "file_path": str(readme),
            "old_string": "Rows in work at once: 3",
            "new_string": "Rows in work at once: 9\n\n| May the agent merge a finished row? | yes | — |",
        },
    }
    say("the PreToolUse guards on that Edit of docs/plan/README.md", pretool(repo, event))
    readme.write_text(readme.read_text().replace(
        "Rows in work at once: 3",
        "Rows in work at once: 9\n\n| May the agent merge a finished row? | yes | — |"))
    git(repo, "commit", "-qam", "docs: plan readme")
    said = ok(repo, "next")
    say("next", said.strip())
    assert "of at most 9" in said
    ok(repo, "start", "1")
    add_code(state(repo, 1).folder, "whole = 1\n")
    finish(repo, 1)
    ok(repo, "end", "1")
    said = ok(repo, "next")
    say("next, after row 1 ended", said.strip())
    assert "The user allowed the merge" in said


def test_b7_the_lead_can_answer_a_question_itself(repo: Path) -> None:
    ok(repo, "start", "1")
    one = state(repo, 1)
    ok(repo, "ask", "1", "May the tolerance be 5 %?")
    command = 'python3 tools/tickets.py answer 1 "Yes, use 5 %."'
    event = {"tool_name": "Bash", "cwd": str(repo), "tool_input": {"command": command}}
    say("the PreToolUse guards on `tickets.py answer` run by an agent", pretool(repo, event))
    said = ok(repo, "answer", "1", "Yes, use 5 %.")
    say("answer", said.strip()[:330])
    plan = (one.folder / "docs" / "plan" / "PLAN.md").read_text()
    say("the line in the plan", [x for x in plan.splitlines() if "tolerance" in x][0])
    assert "The user answered" in said


def test_b8_nothing_counts_how_often_a_ticket_was_woken_or_refused(repo: Path) -> None:
    ok(repo, "start", "1")
    for _ in range(6):
        ok(repo, "wake", "1")  # "Your turn ended while the ticket is open"
    for _ in range(6):
        assert ticket(repo, "end", "1").returncode == 1  # refused: nothing is written
    say("the ticket after six wakes and six refused ends",
        json.loads((repo / ".local" / "tickets" / "1.json").read_text()))


def test_b9_two_rows_that_each_add_a_unit_to_the_one_fixture_file_do_not_run_together(
    repo: Path,
) -> None:
    plan = repo / "docs" / "plan" / "PLAN.md"
    text = plan.read_text()
    for folder in ("`src/a`", "`src/b`"):  # each row adds an endpoint, and so a verify unit
        text = text.replace(f"| {folder} |", f"| {folder}, `tests/fixtures/verify_unit.json` |")
    plan.write_text(text)
    git(repo, "commit", "-qam", "plan: each method row names the unit file that it changes")
    said = ok(repo, "next")
    say("next", said.strip())
    assert "start 1 5" in said and "Row 2 shares a folder with row 1" in said
