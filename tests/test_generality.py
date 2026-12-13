"""Tests of the generality check of the template repository (``.claude/hooks/generality.py``).

Each test states an input for which the check must refuse, and the input that it allows.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "generality.py"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A small git repository with a template folder and one private term listed."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "template" / "rules").mkdir(parents=True)
    (tmp_path / "template" / "rules" / "a.md").write_text("A general rule.\n")
    (tmp_path / ".local").mkdir()
    (tmp_path / ".local" / "generality-denylist.txt").write_text("# private\nAcmeSecret\n")
    return tmp_path


def run(
    repo: Path, *args: str, stdin: str = "", cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Run the tool as a session of *repo* would, from *cwd* when it is given."""
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(repo)}
    return subprocess.run(
        [sys.executable, str(TOOL), *args],
        input=stdin,
        capture_output=True,
        text=True,
        env=env,
        cwd=cwd,
    )


def hook(repo: Path, tool: str, cwd: Path | None = None, **tool_input: object) -> str:
    """Return the deny reason for one event, or an empty string when it is allowed."""
    event: dict[str, object] = {
        "hook_event_name": "PreToolUse",
        "tool_name": tool,
        "tool_input": tool_input,
    }
    if cwd is not None:
        event["cwd"] = str(cwd)
    out = run(repo, "hook", stdin=json.dumps(event))
    assert out.returncode == 0, out.stderr
    if not out.stdout.strip():
        return ""
    return str(json.loads(out.stdout)["hookSpecificOutput"]["permissionDecisionReason"])


def add(repo: Path, decision: str = "generalise", *files: str, text: str = "x") -> str:
    out = run(
        repo,
        "add",
        "--source",
        "a trial project",
        "--feedback",
        text,
        "--test",
        "holds for any",
        "--decision",
        decision,
        "--general-form",
        "" if decision == "exclude" else "a rule",
        "--files",
        *files,
    )
    assert out.returncode == 0, out.stderr
    return out.stdout.split()[0]


def test_a_template_write_needs_an_open_entry(repo: Path) -> None:
    target = str(repo / "template" / "rules" / "a.md")
    assert "No open generality entry" in hook(repo, "Write", file_path=target, content="x")
    add(repo, "generalise", "template/rules/*.md")
    assert hook(repo, "Write", file_path=target, content="x") == ""
    assert hook(repo, "Write", file_path=str(repo / "notes.md"), content="x") == ""


def test_an_entry_covers_only_its_files(repo: Path) -> None:
    add(repo, "generalise", "template/rules/*.md")
    other = str(repo / "template" / "skills" / "b.md")
    assert "No open generality entry" in hook(repo, "Edit", file_path=other, new_string="x")
    assert "No open generality entry" in hook(
        repo, "Edit", file_path=str(repo / "copier.yml"), new_string="x"
    )


def test_a_private_term_is_refused_even_when_covered(repo: Path) -> None:
    add(repo, "generalise", "template/rules/*.md")
    target = str(repo / "template" / "rules" / "a.md")
    assert "AcmeSecret" in hook(repo, "Edit", file_path=target, new_string="see acmesecret")
    reason = hook(repo, "Write", file_path=target, content="at /Users/someone/x")
    assert "/Users/someone/" in reason


def test_a_folder_whose_name_ends_in_template_is_not_the_template(repo: Path) -> None:
    command = "echo x > /work/research-agent-template/notes.md"
    assert hook(repo, "Bash", command=command) == ""
    command = "echo x > /work/research-agent-template/template/rules/a.md"
    assert "No open generality entry" in hook(repo, "Bash", command=command)


def test_a_jinja_file_name_with_spaces_is_read_whole(repo: Path) -> None:
    name = "template/rules/{% if domain == 'x' %}style.md{% endif %}"
    command = f'echo y > "{name}"'
    assert "No open generality entry" in hook(repo, "Bash", command=command)
    add(repo, "generalise", "template/rules/*style.md*")
    assert hook(repo, "Bash", command=command) == ""


def test_a_cd_path_is_not_written_text(repo: Path) -> None:
    add(repo, "generalise", "template/rules/*.md")
    moved = "cd /Users/someone/work && echo x > template/rules/a.md"
    assert hook(repo, "Bash", command=moved) == ""
    leaked = "cd /tmp && echo /Users/someone/x > template/rules/a.md"
    assert "/Users/someone/" in hook(repo, "Bash", command=leaked)


def test_an_excluded_or_closed_entry_allows_nothing(repo: Path) -> None:
    target = str(repo / "template" / "rules" / "a.md")
    add(repo, "exclude")
    assert "No open generality entry" in hook(repo, "Write", file_path=target, content="x")
    entry = add(repo, "include", "template/rules/a.md")
    assert hook(repo, "Write", file_path=target, content="x") == ""
    assert run(repo, "close", entry).returncode == 0
    assert "No open generality entry" in hook(repo, "Write", file_path=target, content="x")


def test_a_shell_write_is_checked_and_a_shell_read_is_not(repo: Path) -> None:
    assert hook(repo, "Bash", command="grep -n rule template/rules/a.md") == ""
    assert hook(repo, "Bash", command="sed -n 1,5p template/rules/a.md") == ""
    writes = [
        "echo x > template/rules/a.md",
        "sed -i '' s/A/B/ template/rules/a.md",
        "python3 - <<'EOF'\nPath('template/rules/a.md').write_text('x')\nEOF",
    ]
    for command in writes:
        assert "No open generality entry" in hook(repo, "Bash", command=command), command
    add(repo, "generalise", "template/rules/*.md")
    assert hook(repo, "Bash", command=writes[0]) == ""
    assert "AcmeSecret" in hook(repo, "Bash", command="echo AcmeSecret > template/rules/a.md")


def test_a_commit_of_an_uncovered_template_file_is_refused(repo: Path) -> None:
    (repo / "template" / "rules" / "a.md").write_text("changed\n")
    subprocess.run(["git", "add", "template/rules/a.md"], cwd=repo, check=True)
    assert "No open generality entry" in hook(repo, "Bash", command="git commit -m x")
    add(repo, "generalise", "template/rules/*.md")
    assert hook(repo, "Bash", command="git commit -m x") == ""


def test_the_log_refuses_an_incomplete_or_private_entry(repo: Path) -> None:
    base = ["add", "--source", "s", "--feedback", "f", "--test", "t"]
    assert run(repo, *base, "--decision", "generalise").returncode == 1
    assert run(repo, *base, "--decision", "exclude", "--files", "template/a").returncode == 1
    leak = run(
        repo,
        "add",
        "--source",
        "AcmeSecret",
        "--feedback",
        "f",
        "--test",
        "t",
        "--decision",
        "exclude",
    )
    assert leak.returncode == 1 and "private" in leak.stderr
    outside = run(
        repo, *base, "--decision", "include", "--general-form", "g", "--files", "docs/x.md"
    )
    assert outside.returncode == 1 and "not a guarded path" in outside.stderr


def test_unreadable_input_is_refused(repo: Path) -> None:
    out = run(repo, "hook", stdin="not json")
    assert "deny" in out.stdout


def test_check_scans_the_tracked_template(repo: Path) -> None:
    subprocess.run(["git", "add", "template"], cwd=repo, check=True)
    assert run(repo, "check").returncode == 0
    (repo / "template" / "rules" / "a.md").write_text("from AcmeSecret\n")
    failed = run(repo, "check")
    assert failed.returncode == 1 and "template/rules/a.md: AcmeSecret" in failed.stderr


GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]


@pytest.fixture
def worktree(repo: Path) -> Path:
    """A linked worktree of *repo* under ``.claude/worktrees/``, as a desktop session has."""
    subprocess.run(["git", "add", "template"], cwd=repo, check=True)
    subprocess.run([*GIT, "commit", "-qm", "init"], cwd=repo, check=True)
    path = repo / ".claude" / "worktrees" / "w"
    subprocess.run(["git", "worktree", "add", "-q", "-b", "w", str(path)], cwd=repo, check=True)
    return path


def test_an_entry_recorded_in_a_worktree_goes_to_its_own_log(repo: Path, worktree: Path) -> None:
    add_out = run(
        repo,
        "add",
        "--source",
        "s",
        "--feedback",
        "f",
        "--test",
        "t",
        "--decision",
        "include",
        "--general-form",
        "g",
        "--files",
        "template/rules/*.md",
        cwd=worktree,
    )
    assert add_out.returncode == 0, add_out.stderr
    assert (worktree / "diagnostics" / "generality" / "log.jsonl").is_file()
    assert not (repo / "diagnostics" / "generality" / "log.jsonl").exists()
    command = "echo x > template/rules/a.md"
    assert hook(repo, "Bash", cwd=worktree, command=command) == ""
    assert "No open generality entry" in hook(repo, "Bash", cwd=repo, command=command)


def test_a_file_write_in_a_worktree_is_guarded_by_that_worktree(repo: Path, worktree: Path) -> None:
    target = str(worktree / "template" / "rules" / "a.md")
    assert "No open generality entry" in hook(repo, "Write", file_path=target, content="x")
    add(repo, "generalise", "template/rules/*.md")  # in the main checkout's log only
    assert "No open generality entry" in hook(repo, "Write", file_path=target, content="x")


def test_a_command_that_moves_into_a_worktree_is_judged_there(repo: Path, worktree: Path) -> None:
    command = f"cd {worktree} && echo x > template/rules/a.md"
    add(repo, "generalise", "template/rules/*.md")  # in the main checkout's log only
    assert "No open generality entry" in hook(repo, "Bash", cwd=repo, command=command)


def test_a_commit_in_a_worktree_checks_the_files_staged_there(repo: Path, worktree: Path) -> None:
    (worktree / "template" / "rules" / "a.md").write_text("changed\n")
    subprocess.run(["git", "add", "template/rules/a.md"], cwd=worktree, check=True)
    reason = hook(repo, "Bash", cwd=worktree, command="git commit -m x")
    assert "No open generality entry covers template/rules/a.md" in reason


def test_the_private_terms_of_the_main_checkout_reach_a_worktree(
    repo: Path, worktree: Path
) -> None:
    target = str(worktree / "template" / "rules" / "a.md")
    assert "AcmeSecret" in hook(repo, "Write", file_path=target, content="see acmesecret")
    (worktree / "template" / "rules" / "a.md").write_text("from AcmeSecret\n")
    scanned = run(repo, "check", cwd=worktree)
    assert scanned.returncode == 1 and "AcmeSecret" in scanned.stderr


def test_a_scan_without_private_terms_says_so(repo: Path) -> None:
    (repo / ".local" / "generality-denylist.txt").unlink()
    subprocess.run(["git", "add", "template"], cwd=repo, check=True)
    scanned = run(repo, "check")
    assert scanned.returncode == 0
    assert "no private terms" in scanned.stderr
