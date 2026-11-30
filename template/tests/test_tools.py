"""Tests of the standalone tools. Each tool runs as a subprocess against a temporary repo."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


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


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    for folder in ("memory", "data", "tests/data_local", "docs/plan/frozen"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "memory" / "attempts.jsonl").write_text("")
    (tmp_path / "data" / "manifest.jsonl").write_text("")
    (tmp_path / "docs" / "plan" / "README.md").write_text("# Plan\n")
    (tmp_path / "docs" / "plan" / "frozen" / "x.yaml").write_text("a: 1\n")
    git(tmp_path, "add", "--", "memory", "data", "docs")
    git(tmp_path, "commit", "-qm", "init")
    return tmp_path


ENTRY = [
    "--goal",
    "Reach state X on system A",
    "--approach",
    "Raised the sample count from 4 to 64",
    "--observed",
    "0 of 64 samples within tolerance",
    "--interpretation",
    "The sample count is not the limit",
    "--lesson",
    "Change the input channel before the sample count",
    "--step",
    "step/03",
    "--author",
    "agent:test",
]


def record(repo: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return tool("memory.py", repo, "record", *ENTRY, *extra)


def test_memory_records_a_failure_and_finds_it(repo: Path) -> None:
    done = record(
        repo,
        "--outcome",
        "failed",
        "--evidence",
        "runs/a.jsonl rows r1-r64",
        "--retry-if",
        "a new input channel exists",
        "--tag",
        "sampling",
    )
    assert done.returncode == 0, done.stderr
    lines = (repo / "memory" / "attempts.jsonl").read_text().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["outcome"] == "failed"

    assert tool("memory.py", repo, "validate").returncode == 0
    found = tool("memory.py", repo, "search", "sample", "--json")
    assert [h["outcome"] for h in json.loads(found.stdout)] == ["failed"]
    none = tool("memory.py", repo, "search", "sample", "--outcome", "worked", "--json")
    assert json.loads(none.stdout) == []


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (["--outcome", "worked", "--evidence", "not-verified"], "requires evidence"),
        (["--outcome", "worked"], "'evidence' must be a non-empty list"),
        (["--outcome", "failed", "--evidence", "runs/a.jsonl"], "'retry_if' is required"),
        (
            [
                "--outcome",
                "failed",
                "--evidence",
                "x",
                "--retry-if",
                "y",
                "--interpretation",
                "0 of 64 samples within tolerance",
            ],
            "repeats 'observed'",
        ),
        (
            ["--outcome", "failed", "--evidence", "x", "--retry-if", "y", "--supersedes", "nope"],
            "not an earlier entry",
        ),
        (
            ["--outcome", "failed", "--evidence", "x", "--retry-if", "y", "--author", " "],
            "'author' must be a non-empty string",
        ),
    ],
)
def test_memory_refuses_a_dishonest_or_incomplete_entry(
    repo: Path, extra: list[str], message: str
) -> None:
    done = record(repo, *extra)
    assert done.returncode == 2
    assert message in done.stderr
    assert (repo / "memory" / "attempts.jsonl").read_text() == ""


@pytest.mark.adversarial
def test_memory_validate_fails_when_a_committed_entry_is_edited(repo: Path) -> None:
    assert record(repo, "--outcome", "failed", "--evidence", "x", "--retry-if", "y").returncode == 0
    git(repo, "add", "--", "memory/attempts.jsonl")
    git(repo, "commit", "-qm", "attempt")
    log = repo / "memory" / "attempts.jsonl"
    log.write_text(log.read_text().replace('"failed"', '"partial"'))
    done = tool("memory.py", repo, "validate", "--base", "HEAD")
    assert done.returncode == 1
    assert "changed or removed" in done.stderr


@pytest.mark.adversarial
def test_memory_validate_fails_when_the_required_base_is_unreadable(repo: Path) -> None:
    done = tool("memory.py", repo, "validate", "--require-base", "--base", "origin/absent")
    assert done.returncode == 1
    assert "could not run" in done.stderr


def test_manifest_lists_a_file_and_detects_change_absence_and_omission(repo: Path) -> None:
    raw = repo / "data" / "raw"
    raw.mkdir()
    (raw / "a.bin").write_bytes(b"abc")
    done = tool("data_manifest.py", repo, "add", "data/raw/a.bin", "--source", "made by a test")
    assert done.returncode == 0, done.stderr
    assert tool("data_manifest.py", repo, "verify").returncode == 0

    (raw / "a.bin").write_bytes(b"abd")
    changed = tool("data_manifest.py", repo, "verify")
    assert changed.returncode == 1 and "changed since it was listed" in changed.stderr

    (raw / "a.bin").write_bytes(b"abc")
    (raw / "b.bin").write_bytes(b"x")
    unlisted = tool("data_manifest.py", repo, "verify")
    assert unlisted.returncode == 1 and "on disk and not listed: data/raw/b.bin" in unlisted.stderr

    (raw / "b.bin").unlink()
    (raw / "a.bin").unlink()
    assert tool("data_manifest.py", repo, "verify").returncode == 1
    assert tool("data_manifest.py", repo, "verify", "--allow-missing").returncode == 0


@pytest.mark.adversarial
def test_manifest_refuses_a_file_outside_the_data_folders(repo: Path) -> None:
    (repo / "elsewhere.bin").write_bytes(b"abc")
    done = tool("data_manifest.py", repo, "add", "elsewhere.bin", "--source", "s")
    assert done.returncode == 2 and "outside" in done.stderr


def test_large_file_guard(repo: Path) -> None:
    (repo / "small.txt").write_text("ok")
    git(repo, "add", "--", "small.txt")
    assert tool("check_large_files.py", repo, "--staged").returncode == 0

    (repo / "big.bin").write_bytes(b"\0" * (2 * 1024 * 1024))
    git(repo, "add", "--", "big.bin")
    big = tool("check_large_files.py", repo, "--staged")
    assert big.returncode == 1 and "big.bin" in big.stderr and "exceeds" in big.stderr

    (repo / ".largefiles-allow").write_text("big.bin  # a test\n")
    assert tool("check_large_files.py", repo, "--staged").returncode == 0

    (repo / "data" / "forced.csv").write_text("1,2\n")
    git(repo, "add", "-f", "--", "data/forced.csv")
    forced = tool("check_large_files.py", repo, "--staged")
    assert forced.returncode == 1 and "data files stay untracked" in forced.stderr


@pytest.mark.adversarial
def test_large_file_guard_reports_a_git_failure(tmp_path: Path) -> None:
    done = tool("check_large_files.py", tmp_path, "--all")
    assert done.returncode == 2


def test_frozen_change_needs_a_decision_log_entry(repo: Path) -> None:
    (repo / "docs" / "plan" / "frozen" / "x.yaml").write_text("a: 2\n")
    git(repo, "add", "--", "docs/plan/frozen/x.yaml")
    alone = tool("check_frozen.py", repo, "--staged")
    assert alone.returncode == 1 and "decision" in alone.stderr

    (repo / "docs" / "plan" / "README.md").write_text("# Plan\n| 2026-01-01 | a: 1 to 2 | why |\n")
    git(repo, "add", "--", "docs/plan/README.md")
    assert tool("check_frozen.py", repo, "--staged").returncode == 0


def write_environment(repo: Path, **changes: object) -> None:
    template = json.loads(tool("environment.py", repo, "template").stdout)
    template["scheduler"].update(changes)
    (repo / ".local").mkdir(exist_ok=True)
    (repo / ".local" / "environment.json").write_text(json.dumps(template))


@pytest.mark.adversarial
def test_environment_check_fails_when_the_file_is_absent(repo: Path) -> None:
    done = tool("environment.py", repo, "check")
    assert done.returncode == 1 and "is absent" in done.stderr


def test_environment_template_passes_and_reports_what_is_not_verified(repo: Path) -> None:
    write_environment(repo)
    done = tool("environment.py", repo, "check")
    assert done.returncode == 0, done.stderr
    assert "values are not-verified" in done.stdout
    compute = tool("environment.py", repo, "check", "--compute")
    assert compute.returncode == 1
    assert "'scheduler.agent_may_submit' is not-verified" in compute.stderr


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"account": ""}, "'scheduler.account' is blank"),
        ({"kind": "kubernetes"}, "'scheduler.kind' must be one of"),
        ({"agent_may_submit": "yes"}, "must be true or false"),
        ({"api_token": "abc"}, "looks like a credential"),
    ],
)
def test_environment_check_refuses_bad_values(
    repo: Path, changes: dict[str, object], message: str
) -> None:
    write_environment(repo, **changes)
    done = tool("environment.py", repo, "check")
    assert done.returncode == 1
    assert message in done.stderr


@pytest.mark.adversarial
def test_environment_check_refuses_a_path_that_does_not_exist(repo: Path) -> None:
    write_environment(repo)
    path = repo / ".local" / "environment.json"
    data = json.loads(path.read_text())
    data["paths"]["data_root"] = str(repo / "nowhere")
    path.write_text(json.dumps(data))
    done = tool("environment.py", repo, "check")
    assert done.returncode == 1 and "is not a directory" in done.stderr


FILLED = {
    "### Investigation\n\nTODO": "### Investigation\n\nRun the scorer on 12 systems.",
    "### Assumptions\n\nTODO": "### Assumptions\n\nA1. The reference values are in kcal/mol.",
    "### Expected outcome\n\nTODO": "### Expected outcome\n\nAt least 10 of 12 within 0.5.",
    "| TODO | TODO |": "| The scorer is usable | Row 4 starts |",
}
RECORD = "docs/plan/steps/03-scorer.md"


def register(repo: Path) -> Path:
    done = tool("step_record.py", repo, "new", "3", "scorer", "--title", "The scorer runs")
    assert done.returncode == 0, done.stdout
    record = repo / RECORD
    text = record.read_text()
    for old, new in FILLED.items():
        text = text.replace(old, new)
    record.write_text(text)
    return record


def replace(record: Path, old: str, new: str) -> None:
    assert old in record.read_text()
    record.write_text(record.read_text().replace(old, new))


def test_step_record_runs_from_registration_to_closure(repo: Path) -> None:
    record = register(repo)
    assert tool("step_record.py", repo, "check").returncode == 0
    assert tool("step_record.py", repo, "approve", "3", "--by", "A. Author").returncode == 0
    assert "open" in tool("step_record.py", repo, "status").stdout

    early = tool("step_record.py", repo, "accept", "3", "--by", "A. Author")
    assert early.returncode == 1 and "it is open" in early.stdout

    replace(record, "## Result\n", "## Result\n\n9 of 12 within 0.5 (runs/a.txt).\n")
    assert "awaiting analysis" in tool("step_record.py", repo, "status").stdout
    replace(record, "Verdict: —", "Verdict: contradicted\n\nA1 held.")
    replace(record, "## Amendments", "| 4 | change | 9 of 12 |\n\n## Amendments")
    assert "awaiting acceptance" in tool("step_record.py", repo, "status").stdout

    assert tool("step_record.py", repo, "accept", "3", "--by", "A. Author").returncode == 0
    assert "closed" in tool("step_record.py", repo, "status").stdout
    assert tool("step_record.py", repo, "check").returncode == 0


@pytest.mark.adversarial
def test_step_record_approval_refuses_an_unfinished_registration(repo: Path) -> None:
    tool("step_record.py", repo, "new", "3", "scorer", "--title", "The scorer runs")
    done = tool("step_record.py", repo, "approve", "3", "--by", "A. Author")
    assert done.returncode == 1 and "Expected outcome" in done.stdout
    assert tool("step_record.py", repo, "approve", "9", "--by", "A").returncode == 1


@pytest.mark.adversarial
def test_step_record_allows_one_step_in_work(repo: Path) -> None:
    register(repo)
    assert tool("step_record.py", repo, "approve", "3", "--by", "A").returncode == 0
    tool("step_record.py", repo, "new", "4", "next", "--title", "The next step")
    second = repo / "docs" / "plan" / "steps" / "04-next.md"
    text = second.read_text()
    for old, new in FILLED.items():
        text = text.replace(old, new)
    second.write_text(text)
    done = tool("step_record.py", repo, "approve", "4", "--by", "A")
    assert done.returncode == 1 and "03-scorer.md is open" in done.stdout


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("At least 10 of 12", "At least 6 of 12", "differs from the one that was approved"),
        ("## Analysis", "## Discussion", "sections are not exactly"),
        ("## Result\n", "## Notes\n\nExtra.\n\n## Result\n", "sections are not exactly"),
        ("# Step 3: The scorer runs", "# The scorer", "first line"),
    ],
)
def test_step_record_check_fails_on_a_changed_lock_or_format(
    repo: Path, old: str, new: str, message: str
) -> None:
    record = register(repo)
    assert tool("step_record.py", repo, "approve", "3", "--by", "A").returncode == 0
    replace(record, old, new)
    done = tool("step_record.py", repo, "check")
    assert done.returncode == 1 and message in done.stderr


@pytest.mark.adversarial
def test_step_record_check_fails_on_a_result_that_was_never_registered(repo: Path) -> None:
    record = register(repo)
    replace(record, "## Result\n", "## Result\n\n12 of 12.\n")
    done = tool("step_record.py", repo, "check")
    assert done.returncode == 1 and "not approved" in done.stderr


@pytest.mark.adversarial
def test_step_record_history_check_catches_a_relocked_registration(repo: Path) -> None:
    """Changing the expectation and the hash together passes the plain check, not this one."""
    record = register(repo)
    assert tool("step_record.py", repo, "approve", "3", "--by", "A").returncode == 0
    git(repo, "add", "--", RECORD)
    git(repo, "commit", "-qm", "register step 3")
    assert tool("step_record.py", repo, "check", "--staged").returncode == 0

    replace(record, "Status: approved", "Status: draft")
    replace(record, "At least 10 of 12", "At least 6 of 12")
    for line in ("Approved by", "Registered"):
        text = record.read_text()
        start = text.index(f"{line}:")
        record.write_text(text[:start] + f"{line}: —" + text[text.index("\n", start) :])
    assert tool("step_record.py", repo, "approve", "3", "--by", "A").returncode == 0
    assert tool("step_record.py", repo, "check").returncode == 0

    git(repo, "add", "--", RECORD)
    staged = tool("step_record.py", repo, "check", "--staged")
    assert staged.returncode == 1 and "registration of an approved record changed" in staged.stderr
    git(repo, "commit", "-qm", "relock")
    based = tool("step_record.py", repo, "check", "--base", "HEAD~1")
    assert based.returncode == 1

    git(repo, "rm", "-q", "--", RECORD)
    assert "deleted" in tool("step_record.py", repo, "check", "--staged").stderr
    assert tool("step_record.py", repo, "check", "--base", "no-such-ref").returncode == 2
