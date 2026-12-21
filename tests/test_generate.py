"""Generate projects from the template and run each project's own checks.

This is the test of the template. A change to ``template/`` or to ``copier.yml`` is not
finished until this file passes.

Requires ``copier``, ``uv`` and ``git`` on PATH, and network access for ``uv sync``.
"""

import ast
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
# The lines that Claude Code loads into every session of a generated project.
ALWAYS_LOADED_LIMIT = 150
ANSWERS = {
    "project_name": "Verify Me",
    "end_goal": "State X is reached at a cost below Y on system Z.",
    "author_name": "A. Author",
    "author_email": "a@example.org",
}
CHECKS = [
    ["uv", "lock", "--check"],
    ["uv", "run", "ruff", "check", "."],
    ["uv", "run", "ruff", "format", "--check", "."],
    ["uv", "run", "mypy"],
    ["uv", "run", "python", "tools/baseline.py", "check"],
    ["python3", "tools/archive.py", "check"],
    ["uv", "run", "lint-imports"],
    ["uv", "run", "python", "contracts/build.py", "--check"],
    ["uv", "run", "python", "contracts/selftest.py"],
    ["python3", "tools/report.py", "check"],
    ["python3", "tools/plan_map.py", "check"],
    ["python3", "tools/check_large_files.py", "--all"],
    ["python3", "tools/data_manifest.py", "verify", "--allow-missing"],
    ["python3", "tools/memory.py", "validate"],
    ["python3", "tools/step_record.py", "check"],
    ["uv", "run", "pytest", "-q", "-m", "not compute and not local_data"],
    ["uv", "run", "pre-commit", "run", "--all-files"],
]


def copier(dst: Path, **answers: str) -> subprocess.CompletedProcess[str]:
    data = {**ANSWERS, **answers}
    command = ["copier", "copy", "--defaults", "--vcs-ref", "HEAD"]
    for key, value in data.items():
        command += ["-d", f"{key}={value}"]
    return subprocess.run(
        [*command, str(ROOT), str(dst)], capture_output=True, text=True, check=False
    )


def run(project: Path, *command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=project, capture_output=True, text=True, check=False)


@pytest.mark.parametrize(
    ("package", "domain", "python"),
    [
        ("verify_me", "computational-chemistry", "3.12"),
        ("ab", "machine-learning", "3.11"),
        ("a_rather_long_package_name_for_a_research_project", "general", "3.13"),
    ],
)
def test_generated_project_passes_its_own_checks(
    package: str, domain: str, python: str, tmp_path: Path
) -> None:
    project = tmp_path / "project"
    done = copier(
        project,
        package_name=package,
        project_slug=package.replace("_", "-"),
        domain=domain,
        python_version=python,
    )
    assert done.returncode == 0, done.stderr

    rules = {p.name for p in (project / "docs" / "rules").iterdir()}
    assert "writing-style.md" in rules
    assert (f"domain-{domain}.md" in rules) == (domain != "general")
    assert not any("{" in name or "~" in name for name in rules)
    assert not (project / "~repo-root").exists()
    assert (project / ".copier-answers.yml").is_file()

    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
    assert run(project, "git", "init", "-q").returncode == 0
    synced = run(project, "uv", "sync", "--all-extras", "--python", python)
    assert synced.returncode == 0, synced.stderr
    assert run(project, *git, "add", ".").returncode == 0
    assert run(project, *git, "commit", "-qm", "init").returncode == 0

    for command in CHECKS:
        done = run(project, *command)
        assert done.returncode == 0, f"{' '.join(command)}\n{done.stdout}\n{done.stderr}"
    assert run(project, "git", "status", "--porcelain").stdout == "", "the checks changed files"


def always_loaded_lines(project: Path) -> dict[str, int]:
    """Return the files that Claude Code loads at every session start, with their lines.

    Those are ``CLAUDE.md``, each file that it imports with ``@path``, and each Markdown file
    under ``.claude/rules/`` without a ``paths`` restriction
    (https://code.claude.com/docs/en/memory.md).
    """
    claude = project / "CLAUDE.md"
    files = {"CLAUDE.md": claude}
    for target in re.findall(r"^@(\S+)", claude.read_text(), flags=re.MULTILINE):
        files[target] = project / target
    rules = project / ".claude" / "rules"
    if rules.is_dir():
        for path in rules.rglob("*.md"):
            if not path.read_text().startswith("---\npaths:"):
                files[str(path.relative_to(project))] = path
    return {name: len(path.read_text().splitlines()) for name, path in files.items()}


@pytest.mark.parametrize("domain", ["computational-chemistry", "machine-learning", "general"])
def test_every_session_loads_at_most_the_line_limit(domain: str, tmp_path: Path) -> None:
    """The rules are read on demand, so a session starts with a short context (design 3.1)."""
    project = tmp_path / "project"
    done = copier(project, domain=domain)
    assert done.returncode == 0, done.stderr

    loaded = always_loaded_lines(project)
    assert sum(loaded.values()) <= ALWAYS_LOADED_LIMIT, loaded
    assert not (project / ".claude" / "rules").exists()
    claude = (project / "CLAUDE.md").read_text()
    for rule in (project / "docs" / "rules").iterdir():
        assert f"`{rule.name}`" in claude, f"CLAUDE.md does not index {rule.name}"


def test_a_project_without_a_remote_sees_its_checks_pass_and_then_fail(tmp_path: Path) -> None:
    """Step 1 of the plan can be done on one machine, with the steps of the shipped workflow."""
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
    project = tmp_path / "project"
    assert copier(project, package_name="verify_me").returncode == 0
    for command in (["git", "init", "-q"], ["uv", "lock"], [*git, "add", "."]):
        assert run(project, *command).returncode == 0
    assert run(project, *git, "commit", "-qm", "init").returncode == 0
    assert run(project, "git", "remote").stdout == ""

    done = run(project, "python3", "tools/local_ci.py")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "== Adversarial battery" in done.stdout and ": passed" in done.stdout

    registry = project / "contracts" / "capabilities.json"
    registry.write_text(registry.read_text() + "\n")
    assert run(project, *git, "commit", "-qam", "break one thing").returncode == 0
    done = run(project, "python3", "tools/local_ci.py")
    assert done.returncode == 1
    assert "FAILED at 'Contract registry is current'" in done.stdout


def test_quotes_and_backslashes_in_free_text_answers_reach_the_project_intact(
    tmp_path: Path,
) -> None:
    """A title or author with quotes or a backslash still gives valid TOML and Python."""
    title = 'Crystal "Packing" Study: C:\\archive'
    author = "O'Brien \"Ob\" \\ Lab"
    project = tmp_path / "project"
    done = copier(project, project_name=title, author_name=author, package_name="crystal")
    assert done.returncode == 0, done.stderr

    meta = tomllib.loads((project / "pyproject.toml").read_text())["project"]
    assert meta["description"] == title
    assert meta["authors"] == [{"name": author, "email": ANSWERS["author_email"]}]
    module = ast.parse((project / "src" / "crystal" / "__init__.py").read_text())
    assert ast.get_docstring(module) == f"{title}."


def test_the_license_stays_undecided_until_it_is_recorded(tmp_path: Path) -> None:
    """A skipped license question records no license, and the choice can be made later."""
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
    source = tmp_path / "template-repo"
    shutil.copytree(ROOT, source, ignore=shutil.ignore_patterns(".git", "worktrees"))
    for command in (["init", "-q"], ["add", "."], ["commit", "-qm", "v1"], ["tag", "v1.0.0"]):
        assert run(source, *git, *command).returncode == 0

    project = tmp_path / "project"
    answers = [part for item in ANSWERS.items() for part in ("-d", "=".join(item))]
    done = run(tmp_path, "copier", "copy", "--defaults", *answers, str(source), str(project))
    assert done.returncode == 0, done.stderr
    pyproject = project / "pyproject.toml"
    assert "license" not in tomllib.loads(pyproject.read_text())["project"]

    for command in (["init", "-q"], ["add", "."], ["commit", "-qm", "init"]):
        assert run(project, *git, *command).returncode == 0
    update = ["copier", "update", "--vcs-ref=:current:", "--defaults"]
    done = run(project, *update, "--data", "license=Apache-2.0")
    assert done.returncode == 0, done.stderr
    assert tomllib.loads(pyproject.read_text())["project"]["license"] == {"text": "Apache-2.0"}
    changed = run(project, "git", "status", "--porcelain").stdout.split()
    assert changed == ["M", ".copier-answers.yml", "M", "pyproject.toml"]


@pytest.mark.parametrize(
    ("answers", "message"),
    [
        ({"package_name": "class"}, "Python keyword"),
        ({"package_name": "3d_docking"}, "start with a letter"),
        ({"package_name": "a.b.c"}, "start with a letter"),
        ({"package_name": "tests"}, "used by the template"),
        ({"project_slug": "2026 study"}, "start with a letter"),
        ({"project_name": " "}, "title is required"),
        ({"end_goal": "Win."}, "at least 20 characters"),
        ({"author_email": "nobody"}, "e-mail address"),
        ({"domain": "astrology"}, ""),
    ],
)
def test_invalid_answers_are_refused(answers: dict[str, str], message: str, tmp_path: Path) -> None:
    done = copier(tmp_path / "project", **answers)
    assert done.returncode != 0
    assert message in done.stdout + done.stderr
    assert not (tmp_path / "project" / "pyproject.toml").exists()


def test_update_applies_a_template_change(tmp_path: Path) -> None:
    """``copier update`` needs the answers file and a git-tracked template with tags."""
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
    source = tmp_path / "template-repo"
    subprocess.run(["cp", "-R", str(ROOT), str(source)], check=True)
    subprocess.run(["rm", "-rf", str(source / ".git")], check=True)
    for command in (["init", "-q"], ["add", "."], ["commit", "-qm", "v1"], ["tag", "v1.0.0"]):
        subprocess.run([*git, *command], cwd=source, check=True)

    project = tmp_path / "project"
    command = ["copier", "copy", "--defaults", "--vcs-ref", "v1.0.0"]
    for key, value in ANSWERS.items():
        command += ["-d", f"{key}={value}"]
    subprocess.run([*command, str(source), str(project)], check=True, capture_output=True)
    for command in (["init", "-q"], ["add", "."], ["commit", "-qm", "init"]):
        subprocess.run([*git, *command], cwd=project, check=True)

    with (source / "template" / "docs" / "plan" / "ci.md").open("a") as handle:
        handle.write("\n<!-- marker of version 2 -->\n")
    for command in (["commit", "-qam", "v2"], ["tag", "v2.0.0"]):
        subprocess.run([*git, *command], cwd=source, check=True)

    done = run(project, "copier", "update", "--defaults")
    assert done.returncode == 0, done.stderr
    assert "marker of version 2" in (project / "docs" / "plan" / "ci.md").read_text()
    assert "v2.0.0" in (project / ".copier-answers.yml").read_text()
