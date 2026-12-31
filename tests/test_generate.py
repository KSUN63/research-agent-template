"""Generate projects from the template and run each project's own checks.

This is the test of the template. A change to ``template/`` or to ``copier.yml`` is not
finished until this file passes.

Requires ``copier``, ``uv`` and ``git`` on PATH, and network access for ``uv sync``.
"""

import ast
import os
import re
import shlex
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
    ["uv", "run", "pre-commit", "run", "--all-files"],
]
SUITE = ["uv", "run", "pytest", "-q", "-m", "not compute and not local_data"]
WORKERS = ["-n", "auto", "--maxprocesses", "8"]
# The oldest python3 that the setup guides allow. It starts the hooks and the tools.
OLDEST_PYTHON = "3.9"


def copier(dst: Path, **answers: str) -> subprocess.CompletedProcess[str]:
    data = {**ANSWERS, **answers}
    command = ["copier", "copy", "--defaults", "--vcs-ref", "HEAD"]
    for key, value in data.items():
        command += ["-d", f"{key}={value}"]
    return subprocess.run(
        [*command, str(ROOT), str(dst)], capture_output=True, text=True, check=False
    )


def run(project: Path, *command: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=project,
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        check=False,
    )


def oldest_python(folder: Path) -> str:
    """Return the path of the oldest allowed Python, which uv installs when none is found."""
    find = ["uv", "python", "find", OLDEST_PYTHON]
    found = run(folder, *find)
    if found.returncode != 0:
        installed = run(folder, "uv", "python", "install", OLDEST_PYTHON)
        assert installed.returncode == 0, installed.stderr
        found = run(folder, *find)
    assert found.returncode == 0, found.stderr
    return found.stdout.strip()


@pytest.mark.parametrize(
    ("package", "domain", "python", "workers", "old_tools"),
    [
        # One project runs its suite in one process, as a person who types `pytest` does.
        ("verify_me", "computational-chemistry", "3.12", [], False),
        # One project starts its hooks and tools under the oldest python3 that is allowed.
        ("ab", "machine-learning", "3.11", WORKERS, True),
        ("a_rather_long_package_name_for_a_research_project", "general", "3.13", WORKERS, False),
    ],
)
def test_generated_project_passes_its_own_checks(
    package: str, domain: str, python: str, workers: list[str], old_tools: bool, tmp_path: Path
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
    tools = {"TOOLS_PYTHON": oldest_python(tmp_path)} if old_tools else {}
    done = run(project, *SUITE, *workers, **tools)
    assert done.returncode == 0, f"{tools}\n{done.stdout}\n{done.stderr}"
    assert run(project, "git", "status", "--porcelain").stdout == "", "the checks changed files"


def test_the_guides_name_the_python_that_the_hooks_and_tools_are_tested_under() -> None:
    for guide in ("SETUP.md", "SETUP-EXISTING.md"):
        text = (ROOT / guide).read_text(encoding="utf-8")
        assert f"`python3` of {OLDEST_PYTHON} or later" in text, guide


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
    assert "== The suite holds adversarial tests" in done.stdout and ": passed" in done.stdout

    registry = project / "contracts" / "capabilities.json"
    registry.write_text(registry.read_text() + "\n")
    assert run(project, *git, "commit", "-qam", "break one thing").returncode == 0
    done = run(project, "python3", "tools/local_ci.py")
    assert done.returncode == 1
    assert "FAILED at 'Contract registry is current'" in done.stdout


def test_the_workflow_runs_each_test_once() -> None:
    """A second run of some tests costs minutes and finds nothing that the first did not.

    The first step runs every test that CI can run. The second only counts the adversarial
    ones, and pytest exits with 5 when it finds none, so a suite without them still fails.
    """
    workflow = (ROOT / "template" / ".github" / "workflows" / "ci.yml.jinja").read_text()
    commands = [shlex.split(c) for c in re.findall(r"run: (uv run pytest .+)", workflow)]
    runs = [c for c in commands if "--collect-only" not in c]
    assert [sorted(c) for c in runs] == [sorted([*SUITE, *WORKERS])]
    counts = [c for c in commands if "--collect-only" in c]
    assert len(counts) == 1 and "adversarial and" in counts[0][counts[0].index("-m") + 1]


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


TRIAL_REGISTRATION = """
#### Investigation

The estimate runs on the fixed table of ten molecules.

#### Assumptions

- The table holds ten molecules with measured values; false if fewer than ten load.

#### Expected outcome

The mean absolute error is below 5 kelvin.

#### What each outcome will mean

| Outcome | What it means | Consequence for the plan |
| --- | --- | --- |
| As expected | The estimate is usable | Row 5 compares it |
| Contrary to the expectation | The estimate is not usable | Row 5 waits |
| Undecided | The difference is within noise | Row 5 compares both |

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | 10 minutes of processor time | The bound is reached |
"""

# number, step, kind, touches, blocked by
TRIAL_ROWS = (
    (1, "CI runs the CI-safe subset", "setup", "`.github`", "—"),
    (2, "The table of ten molecules is imported", "setup", "`data/molecules`", "—"),
    (3, "Estimate A is measured on the table", "exploratory", "`src/verify_me/a`", "1, 2"),
    (4, "Estimate B is measured on the table", "exploratory", "`src/verify_me/b`", "1, 2"),
    (5, "The two estimates are compared", "reportable", "`src/verify_me/compare`", "3, 4"),
    (6, "Estimate A gets a tuned setting", "exploratory", "`src/verify_me/a/tuning`", "1, 2"),
)


def trial_plan() -> str:
    """Return the approved plan of the trial project in design section 5.2 of the study."""
    head = "| # | Step | Done when | Kind | Importance | Resource | Status | Branch / PR "
    lines = [head + "| Touches | Blocked by |", "|" + " --- |" * 10]
    for number, step, kind, folders, blocked in TRIAL_ROWS:
        weight = "—" if kind == "setup" else "important"
        lines.append(
            f"| {number} | {step} | `python3 -m pytest` passes | {kind} | {weight} | 10 minutes "
            f"| open | — | {folders} | {blocked} |"
        )
    registrations = "".join(
        f"\n### Row {number} — {step}\n{TRIAL_REGISTRATION}"
        for number, step, kind, _, _ in TRIAL_ROWS
        if kind != "setup"
    )
    return (
        "# Global plan\n\nStatus: approved\nApproved by: A. Person, 2026-12-21\n\n## Steps\n\n"
        + "\n".join(lines)
        + "\n\n## Registrations\n"
        + registrations
    )


class TrialProject:
    """A generated project in which the step tools run as an agent and a person would run them."""

    git = ("git", "-c", "user.name=t", "-c", "user.email=t@example.org")
    steps = Path("docs") / "plan" / "steps"

    def __init__(self, root: Path) -> None:
        self.root = root

    def sign_as_user(self) -> None:
        """Record the user's approval of what the plan states, as their answer does.

        A line `Status: approved` approves nothing by itself. The program calls the function
        that the hook of the question prompt calls once the user has answered `Approve`.
        """
        program = (
            "import sys; sys.path.insert(0, 'tools'); from pathlib import Path; import approve; "
            "root = Path('.').resolve(); found = approve.Desk(root).adoptable(); "
            "sys.exit(0 if found and approve.record(root, found, 'A. Person') else 1)"
        )
        done = run(self.root, "python3", "-c", program)
        assert done.returncode == 0, done.stdout + done.stderr

    def step(self, *args: str, where: Path | None = None) -> subprocess.CompletedProcess[str]:
        """Run ``tools/step_record.py`` in the main checkout or in a worktree."""
        return run(where or self.root, "python3", "tools/step_record.py", *args)

    def commit(self, message: str, where: Path | None = None) -> None:
        """Commit every change of one checkout."""
        place = where or self.root
        assert run(place, *self.git, "add", "-A").returncode == 0
        assert run(place, *self.git, "commit", "-qm", message).returncode == 0

    def close_setup(self, number: int, name: str) -> subprocess.CompletedProcess[str]:
        """Put the done-condition's output into a setup record and close it with ``done``."""
        path = self.root / self.steps / f"{number:02d}-{name}.md"
        output = "## Result\n\n```\n$ python3 -m pytest\n3 passed\n```\n"
        path.write_text(path.read_text().replace("## Result\n", output, 1))
        return self.step("done", str(number))

    def worktree(self, number: int, name: str) -> Path:
        """Create the worktree and branch of a parallel row, as the lead session does."""
        path = self.root.parent / f"row{number}"
        branch = f"step/{number}-{name}"
        assert (
            run(self.root, *self.git, "worktree", "add", "-q", "-b", branch, str(path)).returncode
            == 0
        )
        return path

    def conclude(self, where: Path, name: str, verdict: str) -> None:
        """Write a result, a verdict and a consequence into one record, as /reevaluate does."""
        path = where / self.steps / name
        text = path.read_text().replace("## Result\n", "## Result\n\nError 4.1 K.\n", 1)
        text = text.replace("Verdict: —", f"Verdict: {verdict}", 1)
        text = text.replace(
            "## Consequence for the plan\n", "## Consequence for the plan\n\nNone.\n", 1
        )
        path.write_text(text)


def test_a_generated_project_runs_setup_rows_and_parallel_rows(tmp_path: Path) -> None:
    """The scripted layer of the trial before v0.1.0 (study design, section 5.2).

    Two setup rows close without a person, two exploratory rows run at once in their own
    worktrees, a row that shares their folders is refused, a contradicted result holds up only
    the row that waits for it, and the report lists the setup rows apart from the results.
    """
    root = tmp_path / "project"
    assert copier(root, package_name="verify_me").returncode == 0
    trial = TrialProject(root)
    assert run(root, "git", "init", "-q").returncode == 0
    (root / "docs" / "plan" / "PLAN.md").write_text(trial_plan())
    trial.sign_as_user()
    trial.commit("init")

    early = trial.step("new", "3", "a", "--from-plan")
    assert early.returncode == 1 and "row 3 waits for row 1" in early.stdout

    for number, name in ((1, "ci"), (2, "data")):
        assert trial.step("new", str(number), name, "--from-plan").returncode == 0
    assert "Rows in work: 2" in trial.step("ready").stdout
    for number, name in ((1, "ci"), (2, "data")):
        closed = trial.close_setup(number, name)
        assert closed.returncode == 0, closed.stdout
    assert trial.step("check").returncode == 0
    trial.commit("setup rows done")

    row3, row4 = trial.worktree(3, "a"), trial.worktree(4, "b")
    assert trial.step("new", "3", "a", "--from-plan", where=row3).returncode == 0
    overlap = trial.step("new", "6", "tuning", "--from-plan")
    assert overlap.returncode == 1 and "both change src/verify_me/a" in overlap.stdout
    started = trial.step("new", "4", "b", "--from-plan", where=row4)
    assert started.returncode == 0, started.stdout
    assert all(trial.step("check", where=w).returncode == 0 for w in (row3, row4, root))

    trial.conclude(row3, "03-a.md", "contradicted")
    trial.conclude(row4, "04-b.md", "confirmed")
    for where, branch in ((row3, "step/3-a"), (row4, "step/4-b")):
        trial.commit(f"conclude {branch}", where)
        assert run(root, *trial.git, "merge", "-q", "--no-edit", branch).returncode == 0

    held = trial.step("new", "5", "compare", "--from-plan")
    assert held.returncode == 1 and "row 5 waits for row 3" in held.stdout
    assert "row 5 waits for row 4" not in held.stdout

    assert run(root, "python3", "tools/report.py", "write").returncode == 0
    report = next((root / "docs" / "reports").glob("*-run.md")).read_text()
    assert "2 setup row(s)" in report and "### Step 01" not in report
    assert "Step 03 is contradicted. Row 5 waits until you have read it" in report


def edit(path: Path, old: str, new: str) -> None:
    """Replace one passage that must be there, so that a break cannot silently do nothing."""
    text = path.read_text()
    assert text.count(old) == 1, f"{path.name} holds {text.count(old)} times: {old}"
    path.write_text(text.replace(old, new))


def break_the_code(project: Path) -> None:
    endpoints = project / "src" / "verify_me" / "endpoints.py"
    edit(endpoints, "abs(measured - reference)", "abs(measured + reference)")


def loosen_a_check(project: Path) -> None:
    path = project / "tests" / "test_verify.py"
    path.write_text(path.read_text() + "\n# loosened\n")


def leave_the_lock_file_behind(project: Path) -> None:
    edit(project / "pyproject.toml", '\ndependencies = ["', '\ndependencies = ["tomli>=2", "')


def test_one_command_proves_a_clean_copy_and_fails_on_a_broken_one(tmp_path: Path) -> None:
    """Nothing is prepared: the copies are clones, and no command runs in them before verify."""
    origin = tmp_path / "origin"
    assert copier(origin, package_name="verify_me").returncode == 0
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
    assert run(origin, "git", "init", "-q").returncode == 0
    assert run(origin, "uv", "lock").returncode == 0
    assert run(origin, "git", "add", ".").returncode == 0
    assert run(origin, *git, "commit", "-q", "-m", "init").returncode == 0

    def clone(name: str) -> Path:
        assert run(tmp_path, "git", "clone", "-q", str(origin), name).returncode == 0
        return tmp_path / name

    clean = clone("clean")
    first = run(clean, "python3", "tools/verify.py", "--fast")
    assert first.returncode == 0, first.stdout + first.stderr
    assert "recorded 0.5; as approved" in first.stdout
    assert run(clean, "python3", "tools/verify.py", "--fast").stdout == first.stdout
    full = run(clean, "python3", "tools/verify.py")
    assert full.returncode == 0, full.stdout + full.stderr
    assert full.stdout.splitlines()[-1].startswith("RESULT  PASS")
    assert run(clean, "git", "status", "--porcelain").stdout == ""

    breaks = {
        "unit": break_the_code,
        "locks": loosen_a_check,
        "environment": leave_the_lock_file_behind,
    }
    for check, damage in breaks.items():
        broken = clone(f"broken-{check}")
        damage(broken)
        done = run(broken, "python3", "tools/verify.py", "--fast")
        assert done.returncode == 1, done.stdout + done.stderr
        assert f"FAIL  {check}\n  expected " in done.stdout
        assert done.stdout.splitlines()[-1].startswith("RESULT  FAIL")


def finished_row(tmp_path: Path) -> TrialProject:
    """Return the worktree of a setup row whose work is done, in a newly generated project.

    The row states no importance, so its ticket ends on the full form of the verify command. The
    worktree has no environment yet.
    """
    root = tmp_path / "project"
    assert copier(root, package_name="verify_me").returncode == 0
    trial = TrialProject(root)
    assert run(root, "git", "init", "-q", "-b", "main").returncode == 0
    assert run(root, "uv", "lock").returncode == 0
    (root / "docs" / "plan" / "PLAN.md").write_text(trial_plan())
    trial.sign_as_user()
    trial.commit("init")
    started = run(root, "python3", "tools/tickets.py", "start", "1")
    assert started.returncode == 0, started.stdout + started.stderr
    trial.root = next((root / ".claude" / "worktrees").iterdir())
    record = next((trial.root / trial.steps).glob("01-*.md"))
    closed = trial.close_setup(1, record.stem.removeprefix("01-"))
    assert closed.returncode == 0, closed.stdout + closed.stderr
    note = trial.root / "docs" / "plan" / "handoffs" / record.name
    note.write_text(note.read_text().replace("TODO", "Nothing failed."))
    trial.commit("the row is done")
    return trial


def test_a_ticket_does_not_end_while_the_real_verify_command_fails(tmp_path: Path) -> None:
    """``tickets.py end`` runs the command as it is generated, and shows the check that failed.

    The tests that a generated project ships use a stand-in for the command. This test and the
    next one are apart, because each run of the full form takes minutes and CI runs them at once.
    """
    trial = finished_row(tmp_path)
    break_the_code(trial.root)
    trial.commit("a row that breaks the code")
    refused = run(trial.root, "python3", "tools/tickets.py", "end", "1")
    assert refused.returncode == 1 and "FAIL  unit" in refused.stderr, refused.stderr


def test_a_ticket_ends_only_when_the_real_verify_command_passes(tmp_path: Path) -> None:
    """The full form passes in the worktree, and again on the merged state before a run is done."""
    trial = finished_row(tmp_path)
    folder, root = trial.root, tmp_path / "project"
    ended = run(folder, "python3", "tools/tickets.py", "end", "1")
    assert ended.returncode == 0, ended.stdout + ended.stderr
    assert run(folder, "git", "status", "--porcelain").stdout == ""

    tickets = ("python3", "tools/tickets.py")
    assert run(root, *tickets, "goal", "Set up.", "--rows", "1").returncode == 0
    branch = run(folder, "git", "branch", "--show-current").stdout.strip()
    assert run(root, "git", "merge", "-q", "--ff-only", branch).returncode == 0
    assert run(root, *tickets, "check").stdout.startswith("RUN CONTINUES")
    proved = run(root, *tickets, "verify")
    assert proved.returncode == 0, proved.stdout + proved.stderr
    assert "verify, full" in proved.stdout and "PASS  ci: " in proved.stdout
    assert run(root, *tickets, "check").stdout.startswith("RUN DONE")


def test_a_chain_in_the_generated_plan_ends_at_the_words_of_the_user(tmp_path: Path) -> None:
    """The plan and the ``CLAUDE.md`` that Copier writes hold what the chain of a ticket needs."""
    root = tmp_path / "project"
    goal = 'Method "M" reaches a lower error than method N on ten molecules.'
    assert copier(root, package_name="verify_me", end_goal=goal).returncode == 0
    assert run(root, "git", "init", "-q").returncode == 0
    plan = root / "docs" / "plan" / "PLAN.md"
    head = "| Used by | Lost without it |\n" + "| --- " * 8 + "|\n"
    line = "| 2.1 | An input reader | `pytest` passes | important | `src/a` | — | {} | No input |"
    whole = plan.read_text()
    edit(plan, "| `not-verified` | 1 | 1 |\n", "| `src` | 1 | 1 |\n")
    edit(plan, head, head + line.format("2") + "\n")
    good = run(root, "python3", "tools/tickets.py", "chain", "2.1")
    assert good.returncode == 0, good.stderr
    assert f'in the words of CLAUDE.md: "{goal}"' in good.stdout
    assert "Row 2 produces: Build the smallest working version" in good.stdout

    plan.write_text(whole)
    edit(plan, "| `not-verified` | 1 | 1 |\n", "| `src` | 1 | 1 |\n")
    edit(plan, head, head + line.format("The final report") + "\n")
    bad = run(root, "python3", "tools/tickets.py", "chain", "2.1")
    assert bad.returncode == 1 and "is used by 'The final report', which is no" in bad.stderr
