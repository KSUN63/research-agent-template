"""Tests of the cleanup tools of an adopted folder: the baseline, known failures, the archive.

Each tool runs as a subprocess against a temporary repository, with the interpreter of this
project, which has ruff, mypy and pytest.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import baseline  # noqa: E402

PYPROJECT = """\
[tool.ruff]
line-length = 100

[tool.ruff.lint]
select = ["F"]

[tool.mypy]
strict = true
files = ["pkg"]
"""
CONFTEST = f"""\
import sys

sys.path.insert(0, {str(ROOT / "tests")!r})

from known_failures import KnownFailures


def pytest_addoption(parser):
    KnownFailures.add_option(parser)


def pytest_configure(config):
    config.pluginmanager.register(KnownFailures(config), "known-failures")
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
        [sys.executable, str(ROOT / "tools" / name), "--root", str(repo), *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


def pytest_in(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A repository with one lint finding, one unformatted file and one type error."""
    (tmp_path / "pyproject.toml").write_text(PYPROJECT)
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("")
    (tmp_path / "pkg" / "a.py").write_text("import os\n\n\ndef f(x: int) -> str:\n    return x\n")
    (tmp_path / "pkg" / "b.py").write_text("y=1\n")
    git(tmp_path, "init", "-q")
    return tmp_path


def baseline_of(repo: Path) -> dict[str, object]:
    data: dict[str, object] = json.loads((repo / ".baseline.json").read_text())
    return data


def test_without_a_baseline_every_finding_fails(project: Path) -> None:
    done = tool("baseline.py", project, "check")
    assert done.returncode == 1
    assert "pkg/a.py F401: 1, baseline 0" in done.stderr
    assert "pkg/b.py unformatted: 1, baseline 0" in done.stderr
    assert "pkg/a.py return-value: 1, baseline 0" in done.stderr


def test_the_baseline_holds_the_counts_and_only_falls(project: Path) -> None:
    assert tool("baseline.py", project, "init").returncode == 0
    assert baseline_of(project)["lint"] == {"pkg/a.py": {"F401": 1}}
    assert baseline_of(project)["format"] == {"pkg/b.py": {"unformatted": 1}}
    assert baseline_of(project)["types"] == {"pkg/a.py": {"return-value": 1}}
    assert tool("baseline.py", project, "check").returncode == 0
    assert tool("baseline.py", project, "init").returncode == 1, "a second init must refuse"

    a = project / "pkg" / "a.py"
    a.write_text("import os\nimport sys\n\n\ndef f(x: int) -> str:\n    return x\n")
    rose = tool("baseline.py", project, "--only", "lint", "check")
    assert rose.returncode == 1 and "pkg/a.py F401: 2, baseline 1" in rose.stderr
    assert "a.py:2: F401" in rose.stderr, "the findings of a rise are listed"
    before = (project / ".baseline.json").read_text()
    refused = tool("baseline.py", project, "update")
    assert refused.returncode == 1 and "rose from 1 to 2" in refused.stderr
    assert (project / ".baseline.json").read_text() == before, "a refused update writes nothing"

    a.write_text("def f(x: int) -> str:\n    return str(x)\n")
    fell = tool("baseline.py", project, "check")
    assert fell.returncode == 1
    assert "pkg/a.py F401: fell from 1 to 0" in fell.stderr
    assert "pkg/a.py return-value: fell from 1 to 0" in fell.stderr
    assert tool("baseline.py", project, "update").returncode == 0
    assert baseline_of(project)["lint"] == {}
    assert baseline_of(project)["types"] == {}
    assert tool("baseline.py", project, "check").returncode == 0


def test_a_check_of_some_paths_compares_only_those(project: Path) -> None:
    scoped = tool("baseline.py", project, "--only", "lint,format", "check", "pkg/__init__.py")
    assert scoped.returncode == 0, scoped.stderr
    whole = tool("baseline.py", project, "--only", "lint,format", "check", "pkg")
    assert whole.returncode == 1 and "pkg/b.py unformatted" in whole.stderr


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("script", "reason"),
    [
        ("print('[]'); raise SystemExit(1)", "listed no finding"),
        ("print('pkg/a.py:1:1: F401 unused'); raise SystemExit(1)", "is not JSON"),
        ("raise SystemExit(2)", "exited 2"),
        ('print(\'[{"filename": "a.py", "code": "F401"}]\')', "reported success"),
    ],
)
def test_a_gate_refuses_output_that_it_cannot_count(
    script: str, reason: str, tmp_path: Path
) -> None:
    class Stub(baseline.RuffLint):
        def command(self, paths: list[str]) -> list[str]:
            return [sys.executable, "-c", script]

    with pytest.raises(baseline.BaselineError, match=reason):
        Stub(tmp_path).run([])


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("content", "reason"),
    [
        ('{"lint": {}, "extra": {}}', "unknown sections"),
        ('{"lint": {"a.py": {"F401": 0}}}', "count below one"),
        ('{"lint": {"a.py": {}}}', "lists no code"),
        ('{"tests": {"tests/test_a.py::test_a": " "}}', "needs a reason"),
        ("not json", "cannot be read"),
    ],
)
def test_a_malformed_baseline_is_refused(content: str, reason: str, project: Path) -> None:
    (project / ".baseline.json").write_text(content)
    done = tool("baseline.py", project, "--only", "lint", "check")
    assert done.returncode == 2 and reason in done.stderr


@pytest.fixture
def suite(tmp_path: Path) -> Path:
    """A repository whose test suite has one failing test and one passing test."""
    (tmp_path / "pyproject.toml").write_text('[tool.ruff]\nexclude = ["tests"]\n')
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "conftest.py").write_text(CONFTEST)
    (tmp_path / "tests" / "test_a.py").write_text(
        "def test_broken():\n    assert 1 == 2\n\n\ndef test_fine():\n    assert True\n"
    )
    git(tmp_path, "init", "-q")
    return tmp_path


@pytest.mark.parametrize("split", [(), ("-n", "2")], ids=["one-process", "two-workers"])
def test_known_failures_are_strict_expected_failures(suite: Path, split: tuple[str, ...]) -> None:
    """The list holds in one process, and with the workers that CI uses (5.2)."""
    out = suite / "failing.json"
    first = pytest_in(suite, *split, "--known-failures-out", str(out))
    assert first.returncode == 1
    assert json.loads(out.read_text()) == ["tests/test_a.py::test_broken"]

    init = tool("baseline.py", suite, "--only", "lint", "init", "--failing-tests", str(out))
    assert init.returncode == 0, init.stderr
    held = pytest_in(suite, *split)
    assert held.returncode == 0 and "1 xfailed" in held.stdout

    test_file = suite / "tests" / "test_a.py"
    test_file.write_text("def test_broken():\n    assert True\n\n\ndef test_fine():\n    pass\n")
    passing = pytest_in(suite, *split)
    assert passing.returncode == 1 and "XPASS(strict)" in passing.stdout

    test_file.write_text("def test_renamed():\n    assert True\n")
    gone = pytest_in(suite, *split)
    assert gone.returncode != 0 and "no longer exist" in gone.stdout + gone.stderr


@pytest.mark.adversarial
def test_a_known_failure_without_a_reason_is_refused(suite: Path) -> None:
    (suite / ".baseline.json").write_text('{"tests": {"tests/test_a.py::test_broken": ""}}')
    done = pytest_in(suite)
    assert done.returncode != 0 and "needs a reason" in done.stdout + done.stderr


@pytest.fixture
def documents(tmp_path: Path) -> Path:
    """A repository with an old plan cited by a current note, and a spec cited by a test."""
    for name, text in {
        "docs/old-plan.md": "# Old plan\n",
        "docs/note.md": "See docs/old-plan.md for the history.\n",
        "docs/spec.md": "# Spec\n",
        "tests/test_spec.py": "SPEC = 'docs/spec.md'\n",
        "docs/plan/adoption.md": "Superseded: docs/spec.md, docs/old-plan.md\n",
    }.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "init")
    return tmp_path


def test_a_cited_file_is_not_archived(documents: Path) -> None:
    done = tool("archive.py", documents, "move", "docs/spec.md", "--why", "the new plan")
    assert done.returncode == 1
    assert "docs/spec.md is cited by tests/test_spec.py" in done.stderr
    assert (documents / "docs" / "spec.md").exists(), "nothing moves when one file is cited"
    assert "adoption.md" not in done.stderr, "a planning record is not a citation"


def test_archived_files_are_indexed_and_checked(documents: Path) -> None:
    moved = tool(
        "archive.py", documents, "move", "docs/old-plan.md", "docs/note.md", "--why", "PLAN.md"
    )
    assert moved.returncode == 0, moved.stderr
    assert (documents / "docs/archive/docs/old-plan.md").is_file()
    assert not (documents / "docs/old-plan.md").exists()
    index = (documents / "docs/archive/README.md").read_text()
    assert "| `docs/archive/docs/old-plan.md` | `docs/old-plan.md` | PLAN.md |" in index
    assert tool("archive.py", documents, "check").returncode == 0

    (documents / "README.md").write_text("The archived plan is docs/archive/docs/old-plan.md.\n")
    git(documents, "add", "README.md")
    assert tool("archive.py", documents, "check").returncode == 0, "an archived path is fine"

    (documents / "README.md").write_text("Read docs/old-plan.md first.\n")
    cited = tool("archive.py", documents, "check")
    assert cited.returncode == 1 and "README.md cites docs/old-plan.md" in cited.stderr


@pytest.mark.adversarial
def test_the_archive_check_finds_an_unlisted_file_and_a_returned_one(documents: Path) -> None:
    paths = ["docs/old-plan.md", "docs/note.md"]
    assert tool("archive.py", documents, "move", *paths, "--why", "PLAN.md").returncode == 0
    (documents / "docs/archive/stray.md").write_text("x\n")
    (documents / "docs/old-plan.md").write_text("back again\n")
    done = tool("archive.py", documents, "check")
    assert done.returncode == 1
    assert "docs/archive/stray.md is in the archive and not in the index" in done.stderr
    assert "docs/old-plan.md was archived and exists again" in done.stderr


@pytest.mark.adversarial
def test_only_tracked_files_are_archived(documents: Path) -> None:
    (documents / "draft.md").write_text("untracked\n")
    done = tool("archive.py", documents, "move", "draft.md", "--why", "nothing")
    assert done.returncode == 1 and "not a tracked file" in done.stderr


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("name", "text", "codes"),
    [
        ("a.py", "try:\n    f()\nexcept E:\n    pass\n", ["swallowed-error"]),
        ("a.py", "for i in x:\n    try:\n        f()\n    except E:\n        continue\n", 1),
        ("a.py", "with suppress(E):\n    f()\n", ["swallowed-error"]),
        ("a.py", "def g():\n    try:\n        f()\n    except E:\n        return 0.0\n", 1),
        ("a.py", "def g():\n    try:\n        f()\n    except E:\n        return -math.inf\n", 1),
        ("test_a.py", "def test_x():\n    f()\n", ["test-without-check"]),
        ("test_a.py", "def test_x():\n    assert True\n", ["test-without-check"]),
        ("test_a.py", "@pytest.mark.skip\ndef test_x():\n    assert f()\n", ["skipped-test"]),
        ("test_a.py", "def test_x():\n    pytest.skip('no')\n    assert f()\n", ["skipped-test"]),
    ],
)
def test_the_rules_gate_sees_each_broken_rule(name: str, text: str, codes: list[str] | int) -> None:
    found = [f.code for f in baseline.RuleReader(name, text).findings()]
    assert found == codes or len(found) == codes


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("a.py", "try:\n    f()\nexcept E:\n    pass  # declared fallback: f is optional\n"),
        ("a.py", "with suppress(E):  # declared fallback: f is optional\n    f()\n"),
        ("a.py", "def main():\n    try:\n        f()\n    except E:\n        return 2\n"),
        ("a.py", "try:\n    f()\nexcept E as e:\n    raise G from e\n"),
        ("a.py", "def test_x():\n    f()\n"),
        ("test_a.py", "def ok():\n    assert f()\n\n\ndef test_x():\n    ok()\n"),
        ("test_a.py", "def test_x():\n    with pytest.raises(E):\n        f()\n"),
        ("test_a.py", "def test_x():\n    np.testing.assert_allclose(f(), 1)\n"),
    ],
)
def test_the_rules_gate_accepts_what_the_rules_allow(name: str, text: str) -> None:
    assert baseline.RuleReader(name, text).findings() == []


def test_the_findings_that_a_comment_clears_are_listed_for_the_reviewer(project: Path) -> None:
    """The author writes the comment, so somebody else has to see it."""
    text = "try:\n    f = 1\nexcept ValueError:\n    pass  # declared fallback: {}\n"
    (project / "pkg" / "c.py").write_text(text.format("f is optional"))
    (project / "pkg" / "d.py").write_text("x = 1  # declared fallback: it clears nothing here\n")
    git(project, "add", "--", ".")
    git(project, "commit", "-qm", "one")
    git(project, "branch", "-M", "main")
    git(project, "switch", "-qc", "work")
    (project / "pkg" / "e.py").write_text(text.format("a bad value is rare"))
    git(project, "add", "--", ".")
    git(project, "commit", "-qm", "two")
    said = tool("baseline.py", project, "declared")
    assert said.returncode == 0, said.stderr
    assert said.stdout.splitlines() == [
        "2 findings are cleared by a comment, 1 of them new",
        "  new pkg/e.py:3: swallowed-error, declared: a bad value is rare",
        "      pkg/c.py:3: swallowed-error, declared: f is optional",
    ]
    checked = tool("baseline.py", project, "--only", "rules", "check")
    assert checked.returncode == 0 and "2 more are cleared by a comment" in checked.stdout


def test_a_section_that_is_new_is_recorded_once_and_then_only_falls(project: Path) -> None:
    """A folder that recorded its baseline before the gate existed can still adopt the gate."""
    (project / "pkg" / "c.py").write_text("try:\n    f = 1\nexcept ValueError:\n    pass\n")
    assert tool("baseline.py", project, "--only", "lint,format,types", "init").returncode == 0
    assert "rules" not in baseline_of(project)
    done = tool("baseline.py", project, "check")
    assert done.returncode == 1 and "has no section rules" in done.stderr
    assert tool("baseline.py", project, "--only", "rules", "init").returncode == 0
    assert baseline_of(project)["rules"] == {"pkg/c.py": {"swallowed-error": 1}}
    assert tool("baseline.py", project, "check").returncode == 0
    assert tool("baseline.py", project, "--only", "rules", "init").returncode == 1, "only once"


@pytest.mark.adversarial
def test_the_ratchet_refuses_a_baseline_that_was_raised_by_hand(project: Path) -> None:
    path = project / ".baseline.json"
    assert tool("baseline.py", project, "ratchet").returncode == 0, "no commit, no baseline"
    assert tool("baseline.py", project, "init").returncode == 0
    git(project, "add", "--", ".")
    git(project, "commit", "-qm", "baseline")
    assert tool("baseline.py", project, "ratchet").returncode == 0
    recorded = baseline_of(project)

    def ratchet(**sections: object) -> subprocess.CompletedProcess[str]:
        path.write_text(json.dumps({**recorded, **sections}))
        return tool("baseline.py", project, "ratchet")

    assert ratchet(lint={}).returncode == 0, "a fall is allowed"
    assert "raised from 1 to 2" in ratchet(lint={"pkg/a.py": {"F401": 2}}).stderr
    assert "known failures" in ratchet(tests={"tests/test_a.py::test_x": "why"}).stderr
    path.write_text(json.dumps({k: v for k, v in recorded.items() if k != "lint"}))
    assert "section was removed" in tool("baseline.py", project, "ratchet").stderr
    git(project, "switch", "-qc", "work")
    ratchet(lint={"pkg/a.py": {"F401": 2}})
    git(project, "commit", "-qam", "raise it")
    assert tool("baseline.py", project, "ratchet").returncode == 0, "the last commit holds it"
    first = subprocess.run(
        ["git", "rev-parse", "HEAD~1"], cwd=project, capture_output=True, text=True, check=True
    ).stdout.strip()
    assert tool("baseline.py", project, "ratchet", "--base", first).returncode == 1
