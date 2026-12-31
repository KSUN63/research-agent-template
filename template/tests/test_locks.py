"""Tests of the lock on committed checks: the tool and the Claude Code hook that share it."""

import contextlib
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from approving import USER, adopt
from tools_python import PYTHON

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import approve  # noqa: E402
import step_record  # noqa: E402

TEST = "tests/test_a.py"
OTHER = "tests/test_b.py"
RECORD = "docs/plan/steps/03-scorer.md"
LOG = "docs/plan/README.md"


def git(repo: Path, *args: str) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        env=env,
    )


def commit(repo: Path) -> None:
    git(repo, "add", "--", ".")
    git(repo, "commit", "-qm", "state")


def write_record(repo: Path, checks: str = "", closed: bool = False) -> None:
    """Write an approved step record, whose registration may name checks that change."""
    text = step_record.FORMAT.format(number=3, title="The scorer runs")
    text = text.replace("| Budget | TODO |", "| Budget | 1 hour |")
    row = f"| Checks that change | {checks} | Another check |" if checks else "| a | b | c |"
    text = text.replace("| TODO | TODO | TODO |", row).replace("TODO", "stated")
    record = step_record.StepRecord(Path(RECORD).name, text)
    record = record.with_field("Status", "approved").with_field("Approved by", "A. Author")
    record = record.with_field("Registered", record.registration_hash())
    if closed:
        record = record.with_field("Plan reviewed by", "A. Author")
    (repo / RECORD).write_text(record.text)
    adopt(repo)  # the user signs what the lines of the record state


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository with two committed tests, the tools and one approved open record."""
    for folder in ("tests", "tools", "docs/plan/steps", "src"):
        (tmp_path / folder).mkdir(parents=True)
    for name in ("check_locks.py", "step_record.py", "approvals.py"):
        (tmp_path / "tools" / name).write_text((ROOT / "tools" / name).read_text())
    for name in (TEST, OTHER, "src/a.py"):
        (tmp_path / name).write_text("x = 1\n")
    (tmp_path / LOG).write_text("## Decision log\n\n| Date | Decision |\n| --- | --- |\n")
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "p"\n\n[tool.ruff.lint]\nselect = ["E", "F"]\n'
    )
    write_record(tmp_path)
    git(tmp_path, "init", "-q", "-b", "main")
    commit(tmp_path)
    return tmp_path


def locks(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PYTHON, str(ROOT / "tools" / "check_locks.py"), "--root", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.adversarial
def test_a_changed_or_deleted_check_fails_in_every_mode(repo: Path) -> None:
    assert locks(repo, "--worktree").returncode == 0
    git(repo, "switch", "-qc", "step/3")
    (repo / TEST).write_text("x = 2\n")
    (repo / OTHER).unlink()
    done = locks(repo, "--worktree")
    assert done.returncode == 1 and TEST in done.stderr and OTHER in done.stderr
    assert locks(repo, "--staged").returncode == 0, "nothing is staged yet"
    git(repo, "add", "--", ".")
    assert locks(repo, "--staged").returncode == 1
    git(repo, "commit", "-qm", "around the hooks")
    assert locks(repo, "--base", "main").returncode == 1
    assert locks(repo, "--worktree").returncode == 1, "a commit does not hide the change"


def test_a_setup_row_names_its_checks_in_the_locked_done_condition(repo: Path) -> None:
    text = step_record.SETUP_FORMAT.format(
        number=4,
        title="CI runs",
        done_when=f"`pytest {OTHER}` passes. Checks that change: `{TEST}`",
        budget="none",
        lock="0" * 16,
    )
    record = step_record.StepRecord("04-ci.md", text)
    record = record.with_field("Status", "approved").with_field("Approved by", "A. Author")
    record = record.with_field("Registered", record.registration_hash())
    path = repo / "docs" / "plan" / "steps" / "04-ci.md"
    path.write_text(record.text)
    (repo / TEST).write_text("x = 2\n")
    assert locks(repo, "--worktree").returncode == 1, "nobody signed the approval of the record"
    adopt(repo)
    assert locks(repo, "--worktree").returncode == 0
    (repo / OTHER).write_text("x = 2\n")
    assert locks(repo, "--worktree").returncode == 1, "the test that judges the row stays locked"
    (repo / OTHER).write_text("x = 1\n")
    path.write_text(record.text.replace("`pytest", "`uv run pytest"))
    assert locks(repo, "--worktree").returncode == 1, "an altered registration opens nothing"


def test_a_new_test_and_a_change_of_the_code_are_free(repo: Path) -> None:
    (repo / "tests" / "test_new.py").write_text("x = 1\n")
    (repo / "src" / "a.py").write_text("x = 2\n")
    git(repo, "add", "--", ".")
    assert locks(repo, "--staged").returncode == 0
    assert locks(repo, "--worktree").returncode == 0


def test_the_approved_registration_opens_only_the_checks_that_it_names(repo: Path) -> None:
    write_record(repo, checks=f"`{TEST}`")
    (repo / TEST).write_text("x = 2\n")
    assert locks(repo, "--worktree").returncode == 0
    (repo / OTHER).write_text("x = 2\n")
    done = locks(repo, "--worktree")
    assert done.returncode == 1 and OTHER in done.stderr and TEST not in done.stderr


@pytest.mark.adversarial
def test_a_registration_that_was_altered_or_is_closed_opens_nothing(repo: Path) -> None:
    record = repo / RECORD
    record.write_text(
        record.read_text().replace("| a | b | c |", f"| Checks that change | `{TEST}` | c |")
    )
    (repo / TEST).write_text("x = 2\n")
    assert locks(repo, "--worktree").returncode == 1, "the row was added after the approval"

    git(repo, "checkout", "--", ".")
    write_record(repo, checks=f"`{TEST}`", closed=True)
    commit(repo)
    (repo / TEST).write_text("x = 2\n")
    assert locks(repo, "--worktree").returncode == 1, "the step was closed before this change"


def exception(repo: Path, *paths: str) -> None:
    """Sign an exception for *paths*, as the user does with `tools/approve.py exception`."""
    with contextlib.redirect_stdout(io.StringIO()):
        assert approve.cmd_exception(repo, list(paths), "The template was updated", USER) == 0


@pytest.mark.adversarial
def test_a_row_of_the_decision_log_opens_no_check(repo: Path) -> None:
    """Anybody can write a row of the decision log, so the row allows nothing (route 6)."""
    (repo / TEST).write_text("x = 2\n")
    log = repo / LOG
    log.write_text(log.read_text() + f"| 2026-01-01 | Template updated: `tests/`, `{TEST}` |\n")
    done = locks(repo, "--worktree")
    assert done.returncode == 1 and "approve.py exception" in done.stderr


def test_a_signed_exception_that_names_the_check_or_its_folder_opens_it(repo: Path) -> None:
    (repo / TEST).write_text("x = 2\n")
    (repo / OTHER).write_text("x = 2\n")
    exception(repo, "src/")
    assert locks(repo, "--worktree").returncode == 1, "the exception names another folder"
    exception(repo, TEST)
    done = locks(repo, "--worktree")
    assert done.returncode == 1 and OTHER in done.stderr and TEST not in done.stderr
    exception(repo, "tests/")
    assert locks(repo, "--worktree").returncode == 0


@pytest.mark.adversarial
def test_an_exception_allows_the_change_that_brings_it_and_no_later_one(repo: Path) -> None:
    (repo / TEST).write_text("x = 2\n")
    exception(repo, TEST)
    commit(repo)
    git(repo, "switch", "-qc", "step/3")
    (repo / TEST).write_text("x = 3\n")
    assert locks(repo, "--worktree").returncode == 1, "the committed exception is used up"
    commit(repo)
    assert locks(repo, "--base", "main").returncode == 1


@pytest.mark.adversarial
def test_an_exception_that_no_approver_signed_opens_nothing(
    repo: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An agent has a key of its own at most, and the file names that key nowhere."""
    key = tmp_path_factory.mktemp("another") / "key"
    made = ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)]
    subprocess.run(made, check=True, capture_output=True)
    monkeypatch.setenv("APPROVAL_KEY", str(key))
    (repo / TEST).write_text("x = 2\n")
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        signed = approve.cmd_exception(repo, [TEST], "I need it", "A. Author")
    assert signed == 1 and locks(repo, "--worktree").returncode == 1


@pytest.mark.adversarial
def test_the_strictness_in_pyproject_is_a_check_and_the_rest_is_not(repo: Path) -> None:
    path = repo / "pyproject.toml"
    path.write_text(path.read_text().replace('name = "p"', 'name = "p"\ndependencies = ["a"]'))
    assert locks(repo, "--worktree").returncode == 0
    path.write_text(path.read_text().replace('["E", "F"]', '["E"]'))
    assert "pyproject.toml" in locks(repo, "--worktree").stderr


@pytest.mark.adversarial
def test_a_folder_without_git_is_not_a_pass(tmp_path: Path) -> None:
    assert locks(tmp_path, "--worktree").returncode == 2


def guard(repo: Path, tool: str, unlock: bool = False, **tool_input: str) -> str:
    env = {k: v for k, v in os.environ.items() if k != "UNLOCK_CHECKS"}
    env["CLAUDE_PROJECT_DIR"] = str(repo)
    if unlock:
        env["UNLOCK_CHECKS"] = "1"
    done = subprocess.run(
        [PYTHON, str(ROOT / ".claude" / "hooks" / "guard_checks.py")],
        input=json.dumps({"tool_name": tool, "tool_input": tool_input, "cwd": str(repo)}),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "command",
    [
        f"sed -i s/1/2/ {TEST}",
        f"echo 'x = 2' > {TEST}",
        f"cd . && rm {TEST}",
        "rm -r tests",
        f"cp src/a.py {TEST}",
        f"git mv {TEST} src/b.py",
        f"cat src/a.py | tee {TEST}",
    ],
)
def test_the_hook_denies_a_shell_write_to_a_locked_check(repo: Path, command: str) -> None:
    assert '"deny"' in guard(repo, "Bash", command=command)


@pytest.mark.parametrize(
    "command",
    [
        f"uv run pytest {TEST} -q 2>&1 | tee out.txt",
        f"cp {TEST} src/b.py",
        f"git restore {TEST}",
        f"cat {TEST}",
        "rm src/a.py",
    ],
)
def test_the_hook_allows_running_reading_and_restoring_a_check(repo: Path, command: str) -> None:
    assert guard(repo, "Bash", command=command) == ""


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "command",
    [
        f"echo x >> {TEST}",
        f"echo x 2> {TEST}",
        f"echo x &> {TEST}",
        f"echo x >| {TEST}",
        f"echo x >& {TEST}",
        f"true && echo x > '{TEST}'",
        f"echo $(echo x > {TEST})",
        f"echo `echo x > {TEST}`",
        f'bash -c "echo x > {TEST}"',
        'sh -lc "cd tests && echo x > test_a.py"',
        f"bash -c $'echo x \\x3e {TEST}'",
        f"eval echo x \\> {TEST}",
        f"bash <<'EOF'\necho x > {TEST}\nEOF",
        f"cat > {TEST} <<'EOF'\nx = 2\nEOF",
        f'echo "echo x > {TEST}" | sh',
        'echo x > te""sts/test_a.py',
        f'git commit -m "x" > {TEST}',
        f'git commit -m "$(echo x > {TEST})"',
        f"git commit -m 'echo x > {TEST}' | sh",
        f'echo "not closed > {TEST}',
    ],
)
def test_the_hook_sees_a_redirect_in_every_form(repo: Path, command: str) -> None:
    assert '"deny"' in guard(repo, "Bash", command=command)


@pytest.mark.parametrize(
    "command",
    [
        'git commit -m "Add the reader\n\nCo-Authored-By: A <a@example.org>"',
        "git commit -m \"$(cat <<'EOF'\nAdd it\n\nBy: A <a@example.org>\nEOF\n)\"",
        f"git add . && git commit -qm 'State the case a > {TEST}'",
        f"git commit -F - <<'EOF'\nThe output went > {TEST} before.\nEOF",
        f'python3 tools/tickets.py ask 3 "May the row write > {TEST} now?"',
        'gh pr create --title t --body "By A <a@example.org>"',
        "awk '$1 > 3' src/a.py",
    ],
)
def test_the_hook_reads_no_redirect_in_the_text_of_a_message(repo: Path, command: str) -> None:
    assert guard(repo, "Bash", command=command) == ""


def test_the_hook_locks_a_committed_test_while_a_step_is_in_work(repo: Path) -> None:
    assert '"deny"' in guard(repo, "Edit", file_path=TEST)
    assert '"deny"' in guard(repo, "Write", file_path=str(repo / "tools" / "check_locks.py"))
    assert guard(repo, "Write", file_path="tests/test_new.py") == "", "a new test is free"
    assert guard(repo, "Edit", file_path="src/a.py") == ""
    assert "UNLOCK_CHECKS=1 is set" in guard(repo, "Edit", unlock=True, file_path=TEST)

    write_record(repo, checks=f"`{TEST}`")
    assert guard(repo, "Edit", file_path=TEST) == ""
    assert '"deny"' in guard(repo, "Edit", file_path=OTHER)

    write_record(repo, closed=True)
    assert guard(repo, "Edit", file_path=TEST) == "", "no step is in work"


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "stdin", ["", "[]", '{"tool_name": "Edit"}', '{"tool_name": "Edit", "tool_input": {}}']
)
def test_the_hook_blocks_on_input_that_it_cannot_read(repo: Path, stdin: str) -> None:
    done = subprocess.run(
        [PYTHON, str(ROOT / ".claude" / "hooks" / "guard_checks.py")],
        input=stdin,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(repo)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 2 and "blocks" in done.stderr
