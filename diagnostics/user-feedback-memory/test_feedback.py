"""Diagnostic tests of the user-feedback memory, run against the files in ``template/``.

Run from the repository root:

    uvx pytest diagnostics/user-feedback-memory/test_feedback.py -q
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

TEMPLATE = Path(__file__).resolve().parents[2] / "template"
TOOL = TEMPLATE / "tools" / "feedback.py"
HOOKS = TEMPLATE / ".claude" / "hooks"


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=Tester", "-c", "user.email=t@example.org", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def fb(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(TOOL), "--root", str(repo), *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


def hook(name: str, repo: Path, event: dict[str, object]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(HOOKS / name)],
        input=json.dumps(event),
        cwd=repo,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(repo)},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "Tester")
    (tmp_path / "memory").mkdir()
    (tmp_path / "memory" / "feedback.jsonl").write_text("")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "feedback.py").write_text(TOOL.read_text())
    return tmp_path


def add_staging_note(repo: Path) -> None:
    done = fb(
        repo,
        "add",
        "Stage files by explicit path",
        "--topic",
        "git staging commit",
        "--quote",
        "commit by explicit paths",
    )
    assert done.returncode == 0, done.stderr


def test_a_note_becomes_permanent_on_the_third_matching_answer(repo: Path) -> None:
    add_staging_note(repo)
    first = fb(repo, "confirm", "F1", "--quote", "explicit paths again")
    assert "short-term, 2 of 3" in first.stdout and "permanent" not in first.stdout
    second = fb(repo, "confirm", "F1", "--quote", "as I said, explicit paths")
    assert "permanent, given 3 times" in second.stdout
    assert "Tell the user in one line" in second.stdout
    third = fb(repo, "confirm", "F1", "--quote", "and again")
    assert "Tell the user" not in third.stdout
    assert "1 permanent preferences" in fb(repo, "summary").stdout


def test_a_different_answer_revises_the_note_and_restarts_the_count(repo: Path) -> None:
    add_staging_note(repo)
    fb(repo, "confirm", "F1", "--quote", "again")
    fb(repo, "confirm", "F1", "--quote", "again")
    done = fb(
        repo,
        "revise",
        "F1",
        "Stage with git add -p",
        "--quote",
        "use add -p now",
        "--evidence",
        "two commits picked up stray files",
    )
    assert "short-term, 1 of 3" in done.stdout and "git add -p" in done.stdout
    last = json.loads((repo / "memory" / "feedback.jsonl").read_text().splitlines()[-1])
    assert last["kind"] == "revise" and last["evidence"].startswith("two commits")
    assert last["author"] == "Tester"


def test_the_user_quote_is_required(repo: Path) -> None:
    done = fb(repo, "add", "x", "--topic", "y")
    assert done.returncode == 2 and "--quote" in done.stderr


def test_confirming_an_unknown_note_fails_and_writes_nothing(repo: Path) -> None:
    done = fb(repo, "confirm", "F9", "--quote", "x")
    assert done.returncode == 2 and "no note F9" in done.stderr
    assert (repo / "memory" / "feedback.jsonl").read_text() == ""


def test_search_and_match(repo: Path) -> None:
    add_staging_note(repo)
    fb(repo, "add", "Ask one question per message", "--topic", "questions asking", "--quote", "q")
    assert fb(repo, "search", "commits").stdout.startswith("F1")
    matched = fb(repo, "match", "Can you stage and commit the tests?").stdout.splitlines()
    assert [line.split()[0] for line in matched] == ["F1"]
    assert fb(repo, "match", "What is the weather?").stdout == ""
    for message in ("stage these", "the staged files", "commits please"):
        assert fb(repo, "match", message).stdout.startswith("F1"), message


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ('{"id": "F1", "kind": "maybe"}', "not one of"),
        ('{"id": "F1", "kind": "confirm", "recorded_at": "t", "author": "a", '
         '"quote": "q", "context": "c"}', "no earlier note"),
        ('{"id": "X1", "kind": "note", "recorded_at": "t", "author": "a", "quote": "q", '
         '"context": "c", "topic": "t", "statement": "s"}', "not of the form"),
        ('{"id": "F1", "kind": "note", "recorded_at": "t", "author": "a", "quote": "q", '
         '"context": "c", "topic": "t"}', "needs a non-empty 'statement'"),
        ('{"id": "F1", "kind": "note", "recorded_at": "t", "author": "a", "quote": "q", '
         '"context": "c", "topic": "t", "statement": "s", "extra": 1}', "unknown field"),
        ("[1, 2]", "not a JSON object"),
    ],
)
def test_check_fails_on_a_broken_record(repo: Path, line: str, message: str) -> None:
    (repo / "memory" / "feedback.jsonl").write_text(line + "\n")
    done = fb(repo, "check")
    assert done.returncode == 1 and message in done.stderr


def test_check_fails_on_a_line_that_is_not_json(repo: Path) -> None:
    (repo / "memory" / "feedback.jsonl").write_text("not json\n")
    done = fb(repo, "check")
    assert done.returncode == 2 and "is not JSON" in done.stderr


def test_check_with_a_base_fails_when_a_committed_line_is_edited(repo: Path) -> None:
    add_staging_note(repo)
    git(repo, "add", "memory/feedback.jsonl")
    git(repo, "commit", "-qm", "note")
    fb(repo, "confirm", "F1", "--quote", "again")
    assert fb(repo, "check", "--base", "HEAD").returncode == 0
    path = repo / "memory" / "feedback.jsonl"
    path.write_text(path.read_text().replace("explicit path", "any path", 1))
    done = fb(repo, "check", "--base", "HEAD")
    assert done.returncode == 1 and "changed or removed" in done.stderr


def install_hooks(repo: Path) -> None:
    target = repo / ".claude" / "hooks"
    target.mkdir(parents=True)
    for name in ("_common.py", "feedback_recall.py", "session_start.py"):
        (target / name).write_text((HOOKS / name).read_text())


def test_prompt_hook_adds_matching_notes_and_nothing_else(repo: Path) -> None:
    install_hooks(repo)
    add_staging_note(repo)
    done = hook("feedback_recall.py", repo, {"prompt": "please commit the staging changes"})
    added = json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "F1 (short-term, 1 of 3) [git staging commit]" in added and "confirm" in added
    assert hook("feedback_recall.py", repo, {"prompt": "what is the weather"}).stdout == ""
    assert hook("feedback_recall.py", repo, {}).stdout == ""


def test_prompt_hook_reports_an_unreadable_record(repo: Path) -> None:
    install_hooks(repo)
    (repo / "memory" / "feedback.jsonl").write_text("not json\n")
    done = hook("feedback_recall.py", repo, {"prompt": "commit it"})
    assert "cannot be read" in json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]


def test_session_start_prints_the_permanent_preferences(repo: Path) -> None:
    install_hooks(repo)
    add_staging_note(repo)
    for _ in range(2):
        fb(repo, "confirm", "F1", "--quote", "again")
    fb(repo, "add", "Plots go to results/", "--topic", "plots figures", "--quote", "results/")
    done = hook("session_start.py", repo, {"hook_event_name": "SessionStart"})
    text = json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "1 permanent preferences of the user and 1 short-term notes" in text
    assert "- F1 (permanent, given 3 times) [git staging commit]" in text
    assert "F2 [plots figures] 1 of 3" in text
