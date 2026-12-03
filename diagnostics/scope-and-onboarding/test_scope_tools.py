"""Tests of task_queue.py and survey_folder.py, run against temporary repositories."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).parent / "tools"
QUEUE_FILE = """# Task queue

Text above the table.

| Id | Task | Found in | Blocks | Status |
| --- | --- | --- | --- | --- |

Text below the table.
"""


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def tool(name: str, repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(TOOLS / name), "--root", str(repo), *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture
def queue_repo(tmp_path: Path) -> Path:
    (tmp_path / "docs" / "plan").mkdir(parents=True)
    (tmp_path / "docs" / "plan" / "queue.md").write_text(QUEUE_FILE)
    return tmp_path


def test_queue_add_numbers_items_and_keeps_the_text_around_the_table(queue_repo: Path) -> None:
    assert tool("task_queue.py", queue_repo, "add", "Cache inputs", "--found-in", "step 2").returncode == 0
    done = tool("task_queue.py", queue_repo, "add", "Speed up | sort", "--found-in", "review")
    assert done.returncode == 0
    text = (queue_repo / "docs" / "plan" / "queue.md").read_text()
    assert "| Q1 | Cache inputs | step 2 | none | queued |" in text
    assert "| Q2 | Speed up / sort | review | none | queued |" in text
    assert text.startswith("# Task queue") and text.rstrip().endswith("Text below the table.")
    assert tool("task_queue.py", queue_repo, "check").returncode == 0


def test_a_blocking_item_is_raised_and_reported(queue_repo: Path) -> None:
    tool("task_queue.py", queue_repo, "add", "Nice to have", "--found-in", "step 1")
    done = tool(
        "task_queue.py", queue_repo, "add", "Parser drops row 1", "--found-in", "step 3",
        "--blocks", "step 3",
    )
    assert "Tell the user" in done.stdout
    assert "| Q2 | Parser drops row 1 | step 3 | step 3 | raised |" in done.stdout
    blocking = tool("task_queue.py", queue_repo, "list", "--blocking").stdout.splitlines()
    assert blocking == ["| Q2 | Parser drops row 1 | step 3 | step 3 | raised |"]
    summary = tool("task_queue.py", queue_repo, "summary").stdout
    assert "2 open items" in summary and "1 block current work (Q2)" in summary


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("| Q1 | Fix it | step 2 | step 2 | queued |", "only queued"),
        ("| Q1 | Fix it | step 2 | none | raised |", "blocks nothing"),
        ("| Q1 | Fix it | step 2 | none | maybe |", "is not queued"),
        ("| X1 | Fix it | step 2 | none | queued |", "is not of the form"),
        ("| Q1 |  | step 2 | none | queued |", "Task is empty"),
        ("| Q1 | A | s | none | queued |\n| Q1 | B | s | none | queued |", "used twice"),
    ],
)
def test_check_fails_on_a_broken_table(queue_repo: Path, row: str, message: str) -> None:
    path = queue_repo / "docs" / "plan" / "queue.md"
    path.write_text(QUEUE_FILE.replace("| --- | --- | --- | --- | --- |\n", "| --- | --- | --- | --- | --- |\n" + row + "\n"))
    done = tool("task_queue.py", queue_repo, "check")
    assert done.returncode == 1
    assert message in done.stderr


def test_closed_items_are_not_open(queue_repo: Path) -> None:
    path = queue_repo / "docs" / "plan" / "queue.md"
    rows = "| Q1 | A | s | none | promoted: row 5 |\n| Q2 | B | s | step 4 | dropped: done in step 4 |\n"
    path.write_text(QUEUE_FILE.replace("| --- | --- | --- | --- | --- |\n", "| --- | --- | --- | --- | --- |\n" + rows))
    assert tool("task_queue.py", queue_repo, "check").returncode == 0
    assert "0 open items" in tool("task_queue.py", queue_repo, "summary").stdout
    assert tool("task_queue.py", queue_repo, "list", "--open").stdout == ""


def test_queue_without_the_file_fails_with_a_reason(tmp_path: Path) -> None:
    done = tool("task_queue.py", tmp_path, "check")
    assert done.returncode == 2 and "does not exist" in done.stderr


def commit_all(repo: Path, message: str) -> None:
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", message)


def test_survey_of_an_existing_folder_measures_the_work_before_the_template(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    (tmp_path / "fit.py").write_text("a = 1\nb = 2\n")
    (tmp_path / "README.md").write_text("# Fits\n")
    (tmp_path / "plans").mkdir()
    (tmp_path / "plans" / "01-first.md").write_text("one\ntwo\nthree\n")
    (tmp_path / "data.csv").write_text("x\n1\n")
    commit_all(tmp_path, "user work")
    (tmp_path / ".copier-answers.yml").write_text("a: 1\n")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "big.py").write_text("x = 1\n" * 500)
    commit_all(tmp_path, "add the template")
    data = json.loads(tool("survey_folder.py", tmp_path, "--json").stdout)
    assert data["existing"] is True
    assert data["files"] == 3 and data["lines"] == 6
    assert data["large"] is False
    assert data["plan_documents"] == ["README.md", "plans/01-first.md"]
    small = tool("survey_folder.py", tmp_path, "--max-lines", "5").stdout
    assert "Ask the user which parts to read" in small


def test_survey_before_the_template_is_committed_measures_head(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    (tmp_path / "fit.py").write_text("a = 1\n")
    commit_all(tmp_path, "user work")
    (tmp_path / ".copier-answers.yml").write_text("a: 1\n")
    data = json.loads(tool("survey_folder.py", tmp_path, "--json").stdout)
    assert data["existing"] is True and data["files"] == 1


def test_survey_of_a_generated_project_reports_a_new_project(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    (tmp_path / ".copier-answers.yml").write_text("a: 1\n")
    (tmp_path / "x.py").write_text("a = 1\n")
    commit_all(tmp_path, "chore: generate from template")
    done = tool("survey_folder.py", tmp_path)
    assert done.returncode == 0 and "new project" in done.stdout


@pytest.mark.parametrize("make_git", [False, True])
def test_survey_refuses_a_folder_without_a_commit(tmp_path: Path, make_git: bool) -> None:
    if make_git:
        git(tmp_path, "init", "-q")
    (tmp_path / "fit.py").write_text("a = 1\n")
    done = tool("survey_folder.py", tmp_path)
    assert done.returncode == 2
    assert "Commit the existing work first" in done.stderr
