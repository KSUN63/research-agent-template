"""Tests of the standalone tools. Each tool runs as a subprocess against a temporary repo."""

import html
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from approving import USER, adopt, sign_all
from tools_python import PYTHON

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import approvals  # noqa: E402
import notebook  # noqa: E402
import plan_map  # noqa: E402
import report  # noqa: E402
import step_record  # noqa: E402


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def tool(name: str, repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PYTHON, str(ROOT / "tools" / name), "--root", str(repo), *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


PROGRAMS = sorted([*(ROOT / "tools").glob("*.py"), *(ROOT / ".claude" / "hooks").glob("*.py")])


@pytest.mark.parametrize("program", PROGRAMS, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_every_hook_and_tool_loads_under_the_interpreter_that_starts_it(program: Path) -> None:
    """A hook that cannot load exits 1, and Claude Code lets the tool call go on after that."""
    load = "import runpy, sys; runpy.run_path(sys.argv[1], run_name='loaded')"
    done = subprocess.run(
        [PYTHON, "-c", load, program.name],
        cwd=program.parent,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr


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

    (repo / ".largefiles-allow").write_text("big.bin\n")
    unexplained = tool("check_large_files.py", repo, "--staged")
    assert unexplained.returncode == 1 and "big.bin states no reason" in unexplained.stderr

    (repo / ".largefiles-allow").write_text("# a comment line\nbig.bin  # a test\n")
    assert tool("check_large_files.py", repo, "--staged").returncode == 0

    (repo / "data" / "forced.csv").write_text("1,2\n")
    git(repo, "add", "-f", "--", "data/forced.csv")
    forced = tool("check_large_files.py", repo, "--staged")
    assert forced.returncode == 1 and "data files stay untracked" in forced.stderr


@pytest.mark.adversarial
def test_large_file_guard_reports_a_git_failure(tmp_path: Path) -> None:
    done = tool("check_large_files.py", tmp_path, "--all")
    assert done.returncode == 2


def test_a_frozen_change_needs_a_decision_log_entry_and_the_users_signature(repo: Path) -> None:
    """A row of the decision log allows nothing by itself, because anybody can write one."""
    (repo / "docs" / "plan" / "frozen" / "x.yaml").write_text("a: 2\n")
    git(repo, "add", "--", "docs/plan/frozen/x.yaml")
    alone = tool("check_frozen.py", repo, "--staged")
    assert alone.returncode == 1 and "decision" in alone.stderr

    (repo / "docs" / "plan" / "README.md").write_text("# Plan\n| 2026-01-01 | a: 1 to 2 | why |\n")
    git(repo, "add", "--", "docs/plan/README.md")
    logged = tool("check_frozen.py", repo, "--staged")
    assert logged.returncode == 1 and "approve.py exception" in logged.stderr

    signed = tool("approve.py", repo, "--by", USER, "exception", "docs/plan/frozen/x.yaml")
    assert signed.returncode == 1, "an exception states its reason"
    reason = ("--reason", "The cutoff was measured again")
    signed = tool("approve.py", repo, "--by", USER, "exception", "docs/plan/frozen/x.yaml", *reason)
    assert signed.returncode == 0, signed.stdout
    assert tool("check_frozen.py", repo, "--staged").returncode == 1, "the entry is not staged"
    git(repo, "add", "--", "docs/plan/approvals.jsonl")
    assert tool("check_frozen.py", repo, "--staged").returncode == 0
    git(repo, "commit", "-qm", "a: 1 to 2")

    (repo / "docs" / "plan" / "frozen" / "x.yaml").write_text("a: 3\n")
    readme = repo / "docs" / "plan" / "README.md"
    readme.write_text(readme.read_text() + "| 2026-01-02 | a: 2 to 3 | why |\n")
    git(repo, "add", "--", "docs")
    again = tool("check_frozen.py", repo, "--staged")
    assert again.returncode == 1, "the committed exception allowed one change"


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
    "| Budget | TODO | The bound is reached |": (
        "| Budget | 30 minutes on this machine, no job | The bound is reached |"
    ),
    "| TODO | TODO | TODO |": (
        "| Which of the 12 systems runs first | Any order of the shipped list "
        "| A system outside the list is needed |"
    ),
    "### Investigation\n\nTODO": "### Investigation\n\nRun the scorer on 12 systems.",
    "### Assumptions\n\nTODO": "### Assumptions\n\nA1. The frozen values are still `TODO`.",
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


def put_record(repo: Path, name: str, text: str) -> Path:
    """Write a step record as text, and let the user sign what its lines state.

    A line such as `Status: approved` counts only with a signed entry (sequencing.md 5.8).
    The signing leaves a record out whose registration differs from its line `Registered`.
    """
    path = repo / "docs" / "plan" / "steps" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    adopt(repo)
    record = step_record.Backing(repo).of(read_record(path))
    if "approval" in record.lacks and record.number >= 0 and record.field("Registered"):
        # The user approved the registration that the line `Registered` names, and the text
        # of the record was changed since: the signed entry holds the hash of that time.
        item = {**step_record.record_item(record), "registered": record.field("Registered")}
        assert step_record.sign(repo, [item], USER) is not None
    return path


def read_record(path: Path) -> step_record.StepRecord:
    """Return the record at *path*, read through the tool's own class."""
    return step_record.StepRecord.read(path)


def replace(record: Path, old: str, new: str) -> None:
    assert old in record.read_text()
    record.write_text(record.read_text().replace(old, new))


PLAN_ROW = """\
## Registrations

### Row 3 — The scorer reproduces table 2

#### Investigation

Run the scorer on the 12 systems of the fixture.

#### Assumptions

A1. The reference values are in kcal/mol (P3). False when the header states another unit.

#### Expected outcome

At least 10 of the 12 systems fall within 0.5 kcal/mol.

#### What each outcome will mean

| Outcome | What it means | Consequence for the plan |
| --- | --- | --- |
| As expected | The scorer is usable | Row 4 starts |
| Contrary to the expectation | The scorer disagrees with the table | Row 4 waits |
| Undecided | The run did not finish | The step is repeated |

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | 30 minutes on this machine, no job | The bound is reached |
| Which system runs first | Any order of the 12 | A system outside the fixture is needed |
"""


def write_plan(repo: Path, status: str = "approved", body: str = PLAN_ROW) -> Path:
    """Write a global plan whose row 3 states a registration; the user signs an approved one."""
    path = repo / "docs" / "plan" / "PLAN.md"
    path.write_text(f"# Global plan\n\nStatus: {status}\n\n{body}")
    if status.startswith("approved"):
        adopt(repo)
    return path


def test_from_plan_refuses_a_plan_that_no_person_approved(repo: Path) -> None:
    """A row locks a registration only while the plan states `Status: approved` (5.8)."""
    write_plan(repo, status="draft")
    refused = tool("step_record.py", repo, "new", "3", "scorer", "--from-plan")
    assert refused.returncode == 1
    assert "no approved '### Row 3'" in refused.stdout
    assert not (repo / RECORD).exists()

    write_plan(repo, status="approved")
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0
    record = read_record(repo / RECORD)
    assert record.state == "open"
    assert "Locked to plan row 3," in record.text
    assert tool("step_record.py", repo, "check").returncode == 0


def test_from_plan_refuses_a_row_that_states_four_of_the_five_parts(repo: Path) -> None:
    """All five parts are approved together, or the row locks nothing (5.8, 5.10)."""
    write_plan(repo, body=PLAN_ROW.split("#### Discretion")[0])
    refused = tool("step_record.py", repo, "new", "3", "scorer", "--from-plan")
    assert refused.returncode == 1
    assert "states no Discretion" in refused.stdout


def test_from_plan_refuses_while_another_record_holds_up_the_step(repo: Path) -> None:
    """A plan without a Touches column runs one step at a time (5.1), on both routes."""
    register(repo)
    assert tool("step_record.py", repo, "approve", "3", "--by", "A. Author").returncode == 0
    write_plan(repo, body=PLAN_ROW.replace("Row 3", "Row 4"))
    refused = tool("step_record.py", repo, "new", "4", "later", "--from-plan")
    assert refused.returncode == 1
    assert "one step runs at a time" in refused.stdout.lower()


def test_check_fails_once_a_locked_plan_row_changes(repo: Path) -> None:
    """The expectation stays as it was approved, and the lock says so (5.8)."""
    plan = write_plan(repo)
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0
    assert tool("step_record.py", repo, "check").returncode == 0

    plan.write_text(plan.read_text().replace("At least 10 of the 12", "At least 6 of the 12"))
    failed = tool("step_record.py", repo, "check")
    assert failed.returncode == 1
    assert "that row has changed" in failed.stdout + failed.stderr


def test_a_plan_back_in_draft_keeps_the_locks_of_records_that_ran(repo: Path) -> None:
    """A planning session on later rows does not break the lock of a record that ran."""
    plan = write_plan(repo)
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0
    plan.write_text(plan.read_text().replace("Status: approved", "Status: draft"))
    assert tool("step_record.py", repo, "check").returncode == 0


def test_an_accepted_step_waits_only_when_its_verdict_is_not_confirmed(repo: Path) -> None:
    """A confirmed result does not hold up the next step; any other verdict does (5.8).

    The plan has no Touches column, so a waiting verdict holds up every later row.
    """
    record = register(repo)
    assert tool("step_record.py", repo, "approve", "3", "--by", "A. Author").returncode == 0
    replace(record, "## Result\n", "## Result\n\n10 of 12 within 0.5.\n")
    replace(record, "Verdict: —", "Verdict: confirmed")
    replace(record, "## Consequence for the plan\n", "## Consequence for the plan\n\nRow 4.\n")
    assert read_record(record).state == "awaiting acceptance"
    write_plan(repo, body=PLAN_ROW.replace("Row 3", "Row 4"))
    assert tool("step_record.py", repo, "new", "4", "later", "--from-plan").returncode == 0

    (repo / "docs" / "plan" / "steps" / "04-later.md").unlink()
    replace(record, "Verdict: confirmed", "Verdict: contradicted")
    held = tool("step_record.py", repo, "new", "4", "later", "--from-plan")
    assert held.returncode == 1
    assert "one step runs at a time" in held.stdout.lower()


def test_step_record_refuses_a_registration_without_a_budget(repo: Path) -> None:
    """The budget row is the bound of the step (`docs/rules/sequencing.md` 5.10)."""
    record = register(repo)
    replace(record, "| Budget | 30 minutes on this machine, no job | The bound is reached |\n", "")
    refused = tool("step_record.py", repo, "approve", "3", "--by", "A. Author")
    assert refused.returncode == 1
    assert "no budget row" in refused.stdout

    replace(
        record,
        "| What may be decided | The bound | What makes it a stop |",
        "| What may be decided | The bound | What makes it a stop |\n"
        "| Budget | the done-condition bounds this step | The bound is reached |",
    )
    assert tool("step_record.py", repo, "approve", "3", "--by", "A. Author").returncode == 0

    replace(record, "| Budget | the done-condition bounds this step | The bound is reached |\n", "")
    failed = tool("step_record.py", repo, "check")
    assert failed.returncode == 1
    assert "no budget row" in failed.stdout + failed.stderr


def test_step_record_runs_from_registration_to_closure(repo: Path) -> None:
    record = register(repo)
    assert tool("step_record.py", repo, "check").returncode == 0
    assert tool("step_record.py", repo, "approve", "3", "--by", "A. Author").returncode == 0
    assert "open" in tool("step_record.py", repo, "status").stdout

    early = tool("step_record.py", repo, "accept", "3", "--by", "A. Author")
    assert early.returncode == 1 and "it is open" in early.stdout

    replace(
        record,
        "## Result\n",
        "## Result\n\n9 of 12 within 0.5 (runs/a.txt).\n\nReported values: none\n",
    )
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
def test_step_record_allows_one_step_in_work_without_a_touches_column(repo: Path) -> None:
    """The route through `approve` keeps one step at a time in a plan without Touches."""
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


# The task queue and the folder survey (change-scope.md 3.7, /onboard, /adopt).

QUEUE_FILE = """# Task queue

Text above the table.

| Id | Task | Found in | Blocks | Status |
| --- | --- | --- | --- | --- |

Text below the table.
"""


@pytest.fixture
def queue_repo(tmp_path: Path) -> Path:
    (tmp_path / "docs" / "plan").mkdir(parents=True)
    (tmp_path / "docs" / "plan" / "queue.md").write_text(QUEUE_FILE)
    return tmp_path


def test_queue_add_numbers_items_and_keeps_the_text_around_the_table(queue_repo: Path) -> None:
    assert (
        tool("task_queue.py", queue_repo, "add", "Cache inputs", "--found-in", "step 2").returncode
        == 0
    )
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
        "task_queue.py",
        queue_repo,
        "add",
        "Parser drops row 1",
        "--found-in",
        "step 3",
        "--blocks",
        "step 3",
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
    path.write_text(
        QUEUE_FILE.replace(
            "| --- | --- | --- | --- | --- |\n", "| --- | --- | --- | --- | --- |\n" + row + "\n"
        )
    )
    done = tool("task_queue.py", queue_repo, "check")
    assert done.returncode == 1
    assert message in done.stderr


def test_closed_items_are_not_open(queue_repo: Path) -> None:
    path = queue_repo / "docs" / "plan" / "queue.md"
    rows = (
        "| Q1 | A | s | none | promoted: row 5 |\n"
        "| Q2 | B | s | step 4 | dropped: done in step 4 |\n"
    )
    path.write_text(
        QUEUE_FILE.replace(
            "| --- | --- | --- | --- | --- |\n", "| --- | --- | --- | --- | --- |\n" + rows
        )
    )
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


@pytest.fixture
def feedback_repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    (tmp_path / "memory").mkdir()
    (tmp_path / "memory" / "feedback.jsonl").write_text("")
    return tmp_path


def feedback(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return tool("feedback.py", repo, *args)


def test_feedback_note_is_permanent_on_the_third_answer_and_revision_restarts(
    feedback_repo: Path,
) -> None:
    feedback(
        feedback_repo,
        "add",
        "Stage by path",
        "--topic",
        "git staging",
        "--quote",
        "paths",
    )
    assert "short-term, 2 of 3" in feedback(feedback_repo, "confirm", "F1", "--quote", "a").stdout
    third = feedback(feedback_repo, "confirm", "F1", "--quote", "b").stdout
    assert "permanent, given 3 times" in third and "Tell the user" in third
    assert "- F1 (permanent" in feedback(feedback_repo, "summary").stdout
    revised = feedback(feedback_repo, "revise", "F1", "Use add -p", "--quote", "c").stdout
    assert "short-term, 1 of 3" in revised
    assert feedback(feedback_repo, "match", "stage the files").stdout.startswith("F1")
    assert feedback(feedback_repo, "match", "the weather").stdout == ""


def test_feedback_check_fails_on_a_broken_or_edited_record(feedback_repo: Path) -> None:
    path = feedback_repo / "memory" / "feedback.jsonl"
    path.write_text('{"id": "F1", "kind": "confirm"}\n')
    done = feedback(feedback_repo, "check")
    assert done.returncode == 1 and "no earlier note" in done.stderr
    path.write_text("")
    feedback(
        feedback_repo,
        "add",
        "Stage by path",
        "--topic",
        "git staging",
        "--quote",
        "paths",
    )
    git(feedback_repo, "add", "memory/feedback.jsonl")
    git(feedback_repo, "commit", "-qm", "note")
    assert feedback(feedback_repo, "check", "--base", "HEAD").returncode == 0
    path.write_text(path.read_text().replace("Stage by path", "Stage anything"))
    done = feedback(feedback_repo, "check", "--base", "HEAD")
    assert done.returncode == 1 and "changed or removed" in done.stderr


MAP_PLAN = """# Global plan

## Steps

| # | Step | Done when | Tier | Tests | Resource | Status | Branch / PR | Blocked by |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | The loader reads one file | `pytest` passes | standard | unit | none | closed | — | — |
| 2 | The scorer ranks two inputs | `pytest` passes | standard | unit | none | open | — | 1 |

## Assumptions of row 2

| 9 | A numbered row of another table | a | b | c | d | e | f | g |
"""

MAP_RECORD = """# Step 1: The loader reads one file

Status: approved 2026-12-01
Approved by: t
Registered: abc
Plan reviewed by: —

## Registration

### Expected outcome

The loader returns 3 rows.

## Result

- The loader returned 3 rows; the log is `runs/one/loader.log`.

## Analysis

Verdict: confirmed

The expectation held: 3 of 3 rows.

## Consequence for the plan

None.

## Amendments
"""


def test_notebook_map_shows_records_and_attempts_and_flags_a_missing_citation(
    repo: Path,
) -> None:
    (repo / "CLAUDE.md").write_text("## The end goal\n\n> The scorer ranks A above B.\n\nIf that\n")
    (repo / "docs" / "plan" / "PLAN.md").write_text(MAP_PLAN)
    (repo / "docs" / "plan" / "steps").mkdir()
    accepted = LOCKED_RECORD.replace("Plan reviewed by: —", "Plan reviewed by: t")
    put_record(repo, "01-loader.md", accepted)
    attempt = {"id": "a1", "step": "1", "goal": "Read with pandas", "outcome": "failed"}
    (repo / "memory" / "attempts.jsonl").write_text(json.dumps(attempt) + "\n")

    built = tool("notebook.py", repo, "build")
    assert built.returncode == 0, built.stderr
    page = (repo / "docs" / "notebook" / "index.html").read_text()
    assert "The scorer ranks A above B." in page
    for node in ('data-id="step-1"', 'data-id="step-2"', 'data-id="attempt-a1"', "s-confirmed"):
        assert node in page
    assert 'data-id="step-9"' not in page
    assert "4 nodes" in built.stdout

    missing = tool("notebook.py", repo, "check")
    assert missing.returncode == 1 and "runs/one/loader.log" in missing.stderr
    (repo / "runs" / "one").mkdir(parents=True)
    (repo / "runs" / "one" / "loader.log").write_text("3 rows\n")
    assert tool("notebook.py", repo, "check").returncode == 0


@pytest.mark.adversarial
def test_notebook_check_reads_the_correction_and_not_the_entry_it_supersedes(
    repo: Path,
) -> None:
    """An attempt entry is never edited, so a corrected path lives in a new entry (6.2)."""
    (repo / "docs" / "plan" / "PLAN.md").write_text(MAP_PLAN)
    (repo / "runs").mkdir()
    (repo / "runs" / "kept.log").write_text("1 row\n")
    wrong = {"id": "a1", "step": "1", "goal": "g", "evidence": ["runs/moved.log"]}
    fixed = {"id": "a2", "step": "1", "goal": "g", "evidence": ["runs/kept.log"]}
    log = repo / "memory" / "attempts.jsonl"
    log.write_text(json.dumps(wrong) + "\n")
    assert tool("notebook.py", repo, "check").returncode == 1
    log.write_text(json.dumps(wrong) + "\n" + json.dumps({**fixed, "supersedes": "a1"}) + "\n")
    assert tool("notebook.py", repo, "check").returncode == 0
    log.write_text(json.dumps(wrong) + "\n" + json.dumps(fixed) + "\n")
    assert tool("notebook.py", repo, "check").returncode == 1  # no supersedes, no excuse


# -- step_record.py approve plan: the user's approval of the whole plan -------------------


def test_a_person_approves_the_plan_with_one_command(repo: Path) -> None:
    plan = write_plan(repo, status="draft\nApproved by: —")
    before = plan.read_text()
    assert not step_record.plan_approved(repo)
    done = tool("step_record.py", repo, "approve", "plan", "--by", r"A. \\1 Author")
    assert done.returncode == 0, done.stdout
    assert step_record.plan_approved(repo)
    after = plan.read_text()
    assert r"Approved by: A. \\1 Author, " in after
    assert before.split("\n## ", 1)[1:] == after.split("\n## ", 1)[1:]
    again = tool("step_record.py", repo, "approve", "plan", "--by", "B")
    assert again.returncode == 1 and "approved already" in again.stdout
    assert plan.read_text() == after


def test_the_approval_of_the_plan_covers_the_marginal_work_that_it_holds(repo: Path) -> None:
    """Only rows that hold some get a line, and a later approval replaces the earlier lines."""
    row = "| {} | Step {} | `true` | exploratory | {} | open | `src/{}` | — |"
    table = [
        "## Steps\n",
        "| # | Step | Done when | Kind | Importance | Status | Touches | Blocked by |",
        "|" + " --- |" * 8,
        *(row.format(n, n, w, n) for n, w in ((1, "marginal"), (2, "important"), (3, "marginal"))),
    ]
    plan = write_plan(repo, status="draft\nApproved by: —", body="\n".join(table) + "\n")
    done = tool("step_record.py", repo, "approve", "plan", "--by", "A. Author")
    assert done.returncode == 0 and "nobody reviews it" in done.stdout
    assert "row 1, row 3." in done.stdout
    first = step_record.approved_breakdowns(repo)
    assert sorted(first) == [1, 3]
    text = plan.read_text().replace("Status: approved", "Status: draft")
    text = text.replace("| Step 1 |", "| Another step |")
    text = text.replace("marginal | open | `src/3`", "important | open | `src/3`")
    plan.write_text(text)
    assert tool("step_record.py", repo, "approve", "plan", "--by", "A").returncode == 0
    second = step_record.approved_breakdowns(repo)
    assert sorted(second) == [1] and second[1] != first[1]
    assert "Breakdown approved:" not in plan.read_text(), "the approval is a signed entry"
    assert plan.read_text().split("\n## ")[1:] == text.split("\n## ")[1:]


# -- step_record.py approve row: the approval covers the text that the user read -----------

STEPS_HEADER = [
    "## Steps\n",
    "| # | Step | Done when | Kind | Importance | Status | Touches | Blocked by |",
    "|" + " --- |" * 8,
]
TABLE_ROW = "| {n} | Step {n} | {done} | {kind} | important | open | `src/{n}` | — |"


def approved_plan(repo: Path, rows: str = "", body: str = PLAN_ROW) -> Path:
    """Write a plan with a Steps table and a registration, and let a person approve it."""
    table = "\n".join([*STEPS_HEADER, TABLE_ROW.format(n=3, done="`true`", kind="exploratory")])
    plan = write_plan(repo, status="draft\nApproved by: —", body=f"{table}{rows}\n\n{body}")
    done = tool("step_record.py", repo, "approve", "plan", "--by", "A. Author")
    assert done.returncode == 0, done.stdout
    return plan


def test_the_approval_of_the_plan_covers_each_row_as_the_user_read_it(repo: Path) -> None:
    """One signed item per row holds the hash of the text that the person approved (5.8)."""
    plan = approved_plan(repo)
    assert "Row approved" not in plan.read_text(), "the approval of a row is no line of the plan"
    held = [(entry.by, item) for entry, item in approvals.of(repo).find("row", row=3)]
    assert len(held) == 1 and held[0][0] == "A. Author"
    assert re.fullmatch("[0-9a-f]{16}", held[0][1]["lock"])
    assert held[0][1]["cells"]["importance"] == "important"
    assert sorted(step_record.approved_rows(repo)) == [3]
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0
    assert tool("step_record.py", repo, "check").returncode == 0


def test_a_row_added_after_the_approval_does_not_lock_its_own_registration(repo: Path) -> None:
    """An agent that writes a row the user never saw cannot start it by itself (5.8)."""
    plan = approved_plan(repo)
    line = TABLE_ROW.format(n=3, done="`true`", kind="exploratory")
    added = PLAN_ROW.split("## Registrations\n")[1].replace("Row 3", "Row 4")
    whole = plan.read_text().replace(
        line, line + "\n" + TABLE_ROW.format(n=4, done="`true`", kind="exploratory")
    )
    plan.write_text(whole + "\n" + added)
    refused = tool("step_record.py", repo, "new", "4", "later", "--from-plan")
    assert refused.returncode == 1
    assert "holds no signed approval of row 4" in refused.stdout
    assert "approve row --row 4" in refused.stdout
    assert not (repo / "docs" / "plan" / "steps" / "04-later.md").exists()

    done = tool("step_record.py", repo, "approve", "row", "--row", "4", "--by", "A. Author")
    assert done.returncode == 0, done.stdout
    assert sorted(step_record.approved_rows(repo)) == [3, 4]
    assert tool("step_record.py", repo, "new", "4", "later", "--from-plan").returncode == 0
    assert tool("step_record.py", repo, "check").returncode == 0


def test_a_row_reworded_after_the_approval_does_not_lock_its_own_registration(repo: Path) -> None:
    """The approval covers one text, and a row that now states another is not that text."""
    plan = approved_plan(repo)
    plan.write_text(plan.read_text().replace("At least 10 of the 12", "At least 2 of the 12"))
    refused = tool("step_record.py", repo, "new", "3", "scorer", "--from-plan")
    assert refused.returncode == 1
    assert "has changed since the user approved it" in refused.stdout

    assert tool("step_record.py", repo, "approve", "row", "--row", "3", "--by", "A").returncode == 0
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0
    assert "At least 2 of the 12" in (repo / RECORD).read_text()


def test_a_setup_row_weakened_after_the_approval_does_not_lock_its_own_record(repo: Path) -> None:
    """A setup record is locked to four cells, and those cells are approved too (5.8)."""
    setup = "\n" + TABLE_ROW.format(n=1, done="`pytest tests/test_ci.py` passes", kind="setup")
    plan = approved_plan(repo, rows=setup)
    assert sorted(step_record.approved_rows(repo)) == [1, 3]
    plan.write_text(plan.read_text().replace("`pytest tests/test_ci.py` passes", "`true` exits 0"))
    refused = tool("step_record.py", repo, "new", "1", "ci", "--from-plan")
    assert refused.returncode == 1
    assert "has changed since the user approved it" in refused.stdout

    assert tool("step_record.py", repo, "approve", "row", "--row", "1", "--by", "A").returncode == 0
    assert tool("step_record.py", repo, "new", "1", "ci", "--from-plan").returncode == 0


def test_a_plan_approved_before_signatures_existed_is_signed_once_by_its_user(repo: Path) -> None:
    """The line of text starts nothing; `approve.py adopt` signs what it states, once."""
    path = repo / "docs" / "plan" / "PLAN.md"
    path.write_text(f"# Global plan\n\nStatus: approved\nApproved by: A. Author\n\n{PLAN_ROW}")
    assert step_record.approved_rows(repo) == {} and not step_record.plan_approved(repo)
    refused = tool("step_record.py", repo, "new", "3", "scorer", "--from-plan")
    assert refused.returncode == 1 and "approve.py adopt" in refused.stdout
    listed = adopt(repo)
    assert "docs/plan/PLAN.md states `Status: approved`" in listed
    assert sorted(step_record.approved_rows(repo)) == [3] and step_record.plan_approved(repo)
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0
    assert "No approval stands in the files as text" in adopt(repo)


@pytest.mark.adversarial
def test_adopt_leaves_out_a_row_that_changed_after_its_line_was_written(repo: Path) -> None:
    """A plan of the earlier form names the hash of each row, and adopt holds a row to it."""
    path = repo / "docs" / "plan" / "PLAN.md"
    path.write_text(f"# Global plan\n\nStatus: draft\n\n{PLAN_ROW}")
    held = step_record.lock_hash(repo, 3, step_record.row_lock_text(repo, 3) or "")
    head = "Status: approved\nApproved by: A. Author\n"
    head += f"Row approved: row 3, A. Author, 2026-01-01, {held}"
    changed = PLAN_ROW.replace("At least 10 of the 12", "At least 6 of the 12")
    assert changed != PLAN_ROW
    path.write_text(f"# Global plan\n\n{head}\n\n{changed}")
    adopt(repo)
    assert step_record.plan_approved(repo) and step_record.approved_rows(repo) == {}
    refused = tool("step_record.py", repo, "new", "3", "scorer", "--from-plan")
    assert refused.returncode == 1 and "approve row --row 3" in refused.stdout


@pytest.mark.adversarial
def test_approve_row_refuses_what_it_cannot_cover(repo: Path) -> None:
    """It names the row, the person, an approved plan, and a row that has not started."""

    def refuse(*args: str) -> str:
        done = tool("step_record.py", repo, "approve", "row", *args)
        assert done.returncode == 1, done.stdout
        return done.stdout

    assert "--row states the row" in refuse("--by", "A")
    write_plan(repo, status="draft\nApproved by: —")
    assert "is not approved" in refuse("--row", "3", "--by", "A")
    plan = approved_plan(repo)
    assert "states neither" in refuse("--row", "9", "--by", "A")
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0
    plan.write_text(plan.read_text().replace("At least 10 of the 12", "At least 6 of the 12"))
    assert "has a step record already" in refuse("--row", "3", "--by", "A")
    assert sorted(step_record.approved_rows(repo)) == [3]
    assert len(list(approvals.of(repo).find("row", row=3))) == 1 and plan.is_file()


@pytest.mark.parametrize("ends", [True, False])
def test_the_effect_of_an_acceptance_is_stated_by_the_tool(repo: Path, ends: bool) -> None:
    """A dead end starts nothing that waits for it, and a flagged row is held by nothing."""
    row = "| {} | Step {} | `true` | exploratory | open | `src/{}` | {} |"
    table = (
        "| # | Step | Done when | Kind | Status | Touches | Blocked by |\n" + "| --- " * 7 + "|\n"
    )
    rows = ((1, "—"), (2, "1"), (3, "2"), (4, "—"))
    body = "## Steps\n\n" + table + "\n".join(row.format(n, n, n, by) for n, by in rows) + "\n"
    write_plan(repo, body=body)
    (repo / "docs" / "plan" / "README.md").write_text("Rows in work at once: 3\n")
    folder = repo / "docs" / "plan" / "steps"
    folder.mkdir()
    answer = "no, because the signal is absent" if ends else "yes"
    text = LOCKED_RECORD.replace("Verdict: confirmed", "Verdict: contradicted")
    text = text.replace("The expectation held", f"Reaches the end goal: {answer}\n\nIt was seen")
    put_record(repo, "01-loader.md", text)
    before = (folder / "01-loader.md").read_text()

    said = tool("step_record.py", repo, "effect", "1")
    assert said.returncode == 0, said.stdout
    start, rest = said.stdout.split("It leaves held")
    held, free = rest.split("These may start before and after it")
    assert ("row 2" in start) != ends and ("row 2: row 2 waits for row 1" in held) == ends
    assert "row 3: row 3 waits for row 2" in held, "it waits through another row"
    assert "row 4: Step 4" in free
    assert ("only the user drops a row" in free) == ends
    assert (folder / "01-loader.md").read_text() == before
    put_record(repo, "01-loader.md", before.replace("Plan reviewed by: —", "Plan reviewed by: A"))
    closed = tool("step_record.py", repo, "effect", "1")
    assert closed.returncode == 1 and "is closed" in closed.stdout


@pytest.mark.adversarial
def test_the_plan_is_not_approved_while_a_row_names_a_test_that_stays_locked(repo: Path) -> None:
    """The lock would refuse the edit in the middle of the row, where only the user can help."""
    (repo / "tests" / "test_old.py").write_text("def test_a():\n    assert True\n")
    git(repo, "add", "--", "tests/test_old.py")
    git(repo, "commit", "-qm", "a test")
    head = "| # | Step | Done when | Kind | Tests | Status | Blocked by |\n" + "| --- " * 7 + "|\n"
    row = "| 3 | Step | `true` passes.{note} | {kind} | {tests} | {status} | — |\n"
    part = "\n## Registrations\n\n### Row 3\n\n#### Discretion\n\n{checks}\n"

    def approve(checks: str | None, **cells: str) -> tuple[int, str]:
        said = {"note": "", "kind": "reportable", "tests": "`tests/test_old.py::test_a`"}
        body = "## Steps\n\n" + head + row.format(**{**said, "status": "open", **cells})
        body += "" if checks is None else part.format(checks=checks)
        write_plan(repo, status="draft\nApproved by: —", body=body)
        done = tool("step_record.py", repo, "approve", "plan", "--by", "A")
        return done.returncode, done.stdout

    code, said = approve("| Budget | 1 h | — |")
    assert code == 1 and "row 3 names tests/test_old.py under Tests" in said, said
    assert not step_record.plan_approved(repo)
    code, said = approve(None, kind="setup")
    assert code == 1 and "Checks that change" in said
    assert approve("| Checks that change | `tests/test_old.py` | — |")[0] == 0
    assert approve("| Checks that change | `tests/` | — |")[0] == 0
    assert approve(None, kind="setup", note=" Checks that change: `tests/test_old.py`")[0] == 0
    assert approve("| Budget | 1 h | — |", tests="`tests/test_new.py`")[0] == 0
    assert approve("| Budget | 1 h | — |", status="closed")[0] == 0
    assert approve(None)[0] == 0, "/register-step still writes the registration of this row"


def test_the_plan_map_names_a_locked_test_before_the_plan_is_approved(repo: Path) -> None:
    (repo / "tests" / "test_old.py").write_text("def test_a():\n    assert True\n")
    git(repo, "add", "--", "tests/test_old.py")
    git(repo, "commit", "-qm", "a test")
    old, new = (
        "baseline | `pytest` passes | standard | unit",
        "baseline | `pytest` passes | standard | `tests/test_old.py`",
    )
    part = "\n## Registrations\n\n### Row 3\n\n#### Discretion\n\n| Budget | 1 h | — |\n"
    plan_map_repo(repo, OVERVIEW_PLAN.replace(old, new) + part)
    done = tool("plan_map.py", repo, "check")
    assert done.returncode == 0, done.stderr
    assert "NOTE docs/plan/PLAN.md: row 3 names tests/test_old.py" in done.stdout
    plan_map_repo(repo, OVERVIEW_PLAN + part)
    assert "NOTE" not in tool("plan_map.py", repo, "check").stdout


@pytest.mark.adversarial
def test_the_plan_is_not_approved_without_a_name_a_header_or_a_file(repo: Path) -> None:
    def approve(by: str) -> str:
        done = tool("step_record.py", repo, "approve", "plan", "--by", by)
        assert done.returncode == 1
        return done.stdout

    assert "does not exist" in approve("A")
    plan = write_plan(repo, status="draft")
    plan.write_text("# Global plan\n\n## Steps\n\nStatus: draft\nApproved by: —\n")
    assert "its top does not hold" in approve("A")
    assert not step_record.plan_approved(repo)


def test_an_outline_asks_for_the_path_and_cannot_be_approved(repo: Path) -> None:
    page = plan_map_repo(repo, OVERVIEW_PLAN.replace("Status: draft", "Status: outline"))
    assert tool("plan_map.py", repo, "build").returncode == 0
    assert "Is this your path to the end goal?" in page.read_text()
    assert "This is worked out after you confirm the path." in page.read_text()
    assert "Approve the plan" not in page.read_text()
    refused = tool("step_record.py", repo, "approve", "plan", "--by", "A")
    assert refused.returncode == 1 and "it is an outline" in refused.stdout
    assert not step_record.plan_approved(repo)


def test_the_plan_page_shows_the_marks_of_an_open_decision(repo: Path) -> None:
    text = OVERVIEW_PLAN.replace("Which baseline is used", "**Baseline:** is `a <b>` used")
    page = plan_map_repo(repo, text)
    assert tool("plan_map.py", repo, "build").returncode == 0
    shown = "<li><strong>Baseline:</strong> is <code>a &lt;b&gt;</code> used "
    assert shown in page.read_text()


def test_the_plan_page_shows_a_gist_that_runs_over_two_lines(repo: Path) -> None:
    page = plan_map_repo(
        repo, OVERVIEW_PLAN.replace("two inputs, and then", "two inputs,\nand then")
    )
    assert tool("plan_map.py", repo, "build").returncode == 0
    gist = "We read one file, rank two inputs, and then test the method against the baseline.<"
    assert gist in page.read_text()


def test_the_research_map_shows_the_budget_beside_the_cost_of_the_runs(repo: Path) -> None:
    (repo / "docs" / "plan" / "PLAN.md").write_text(MAP_PLAN)
    plan_run(repo, "Rank the inputs", step="2")
    page = repo / "docs" / "notebook" / "index.html"
    assert tool("notebook.py", repo, "build").returncode == 0
    assert "No budget is recorded." in page.read_text()
    readme = repo / "docs" / "plan" / "README.md"
    readme.write_text("# Plan\n\n## Budget\n\nIn all.\n\nLimit: here, <3 hours>.\n\n## Next\n")
    assert tool("notebook.py", repo, "build").returncode == 0
    assert "The budget is: here, &lt;3 hours&gt;." in page.read_text()


# -- tools/runs.py: the runs of each step, and their place on the research map -----------


def runs(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return tool("runs.py", repo, *args)


def plan_run(repo: Path, purpose: str, step: str = "1", cost: str = "20-30 minutes") -> None:
    done = runs(repo, "plan", purpose, "--step", step, "--where", "here", "--cost", cost)
    assert done.returncode == 0, done.stderr


def finish_run(repo: Path, run: str, outcome: str, cost: str, result: str = "It ended.") -> None:
    end = ("--outcome", outcome, "--cost", cost, "--result", result, "--evidence", "not-verified")
    done = runs(repo, "finish", run, *end)
    assert done.returncode == 0, done.stderr


def test_runs_are_registered_started_and_finished_with_their_cost(repo: Path) -> None:
    plan_run(repo, "Time the baseline")
    plan_run(repo, "Time the method", cost="1 hour")
    plan_run(repo, "Time both again", cost="not-verified")
    assert "Commit memory/runs.jsonl" in runs(repo, "start", "R1").stdout
    finish_run(repo, "R1", "failed", "10 min")
    assert runs(repo, "start", "R2").returncode == 0
    finish_run(repo, "R2", "done", "45 minutes")
    listed = runs(repo, "list").stdout
    assert "R1 (failed) step 1: Time the baseline" in listed
    assert "2 of 3 runs have ended and used 55 minutes" in listed
    assert "was 20-30 minutes, 1 hour, 1 of unknown cost" in listed
    assert runs(repo, "drop", "R3", "--reason", "R1 answers it.").returncode == 0
    assert "2 of 2 runs have ended" in runs(repo, "list").stdout


def test_a_second_finish_corrects_the_first(repo: Path) -> None:
    plan_run(repo, "Time the baseline")
    runs(repo, "start", "R1")
    finish_run(repo, "R1", "done", "10 minutes")
    finish_run(repo, "R1", "failed", "12 minutes", "The log shows an error.")
    assert "R1 (failed)" in runs(repo, "list").stdout
    assert "used 12 minutes" in runs(repo, "list").stdout


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("args", "reason"),
    [
        (("start", "R9"), "registers"),
        (
            (
                "finish",
                "R1",
                "--outcome",
                "done",
                "--cost",
                "1 h",
                "--result",
                "r",
                "--evidence",
                "not-verified",
            ),
            "planned",
        ),
        (("plan", "p", "--step", "one", "--where", "here", "--cost", "1 hour"), "row number"),
        (("plan", "p", "--step", "1", "--where", "here", "--cost", "a while"), "with a unit"),
        (("plan", "p", "--step", "1", "--where", "here", "--cost", "30"), "with a unit"),
        (("plan", " ", "--step", "1", "--where", "here", "--cost", "1 hour"), "non-empty"),
    ],
)
def test_runs_refuses_an_event_that_does_not_fit(
    repo: Path, args: tuple[str, ...], reason: str
) -> None:
    plan_run(repo, "Time the baseline")
    before = (repo / "memory" / "runs.jsonl").read_text()
    done = runs(repo, *args)
    assert done.returncode == 2 and reason in done.stderr
    assert (repo / "memory" / "runs.jsonl").read_text() == before


@pytest.mark.adversarial
def test_runs_check_fails_on_an_edited_line_and_on_a_repeated_id(repo: Path) -> None:
    plan_run(repo, "Time the baseline")
    commit_all(repo, "register R1")
    path = repo / "memory" / "runs.jsonl"
    line = path.read_text()
    assert runs(repo, "check", "--base", "HEAD").returncode == 0
    path.write_text(line + line)
    done = runs(repo, "check", "--base", "HEAD")
    assert done.returncode == 1 and "a second time" in done.stderr
    path.write_text(line.replace("Time the baseline", "Time the method"))
    done = runs(repo, "check", "--base", "HEAD")
    assert done.returncode == 1 and "changed or removed" in done.stderr


def test_the_research_map_draws_each_run_under_its_step_and_states_what_is_running(
    repo: Path,
) -> None:
    (repo / "CLAUDE.md").write_text("## The end goal\n\n> The scorer ranks A above B.\n")
    (repo / "docs" / "plan" / "PLAN.md").write_text(MAP_PLAN)
    assert tool("notebook.py", repo, "build").returncode == 0
    page_path = repo / "docs" / "notebook" / "index.html"
    assert "What is happening now" not in page_path.read_text()

    plan_run(repo, "Rank <all> the inputs", step="2")
    plan_run(repo, "Rank them again", step="2")
    runs(repo, "start", "R1", "--by", "job 7")
    assert tool("notebook.py", repo, "build").returncode == 0
    page = page_path.read_text()
    assert "<strong>Running:</strong>" in page and 'data-go="run-R1"' in page
    assert "Rank &lt;all&gt; the inputs" in page and "Rank <all> the inputs" not in page
    node = page_data(page)["run-R1"]
    assert node["state"] == "running" and "Started by: job 7" in str(node["facts"])
    finish_run(repo, "R1", "done", "25 minutes", "A ranks first.")
    assert tool("notebook.py", repo, "build").returncode == 0
    page = page_path.read_text()
    assert "<strong>Running:</strong>" not in page
    assert page_data(page)["run-R1"]["conclusion"] == "A ranks first."


@pytest.mark.adversarial
def test_the_research_map_names_a_run_that_it_cannot_place(repo: Path) -> None:
    """A run of a step that the plan does not hold is drawn and named, never left out."""
    (repo / "docs" / "plan" / "PLAN.md").write_text(MAP_PLAN)
    plan_run(repo, "Rank the inputs", step="7")
    done = tool("notebook.py", repo, "check")
    assert done.returncode == 1 and "belongs to step 7" in done.stderr
    assert tool("notebook.py", repo, "build").returncode == 0
    page = (repo / "docs" / "notebook" / "index.html").read_text()
    assert 'data-id="run-R1"' in page and "belongs to step 7" in page
    (repo / "memory" / "runs.jsonl").write_text("not json\n")
    done = tool("notebook.py", repo, "check")
    assert done.returncode == 1 and "The runs cannot be read" in done.stderr


# -- tools/plan_map.py: the plan at a glance, the subpage of the research map -------------

OVERVIEW_PLAN = """# Global plan

Status: draft
Approved by: —

## At a glance

TL;DR: We read one file, rank two inputs, and then test the method against the baseline.

| Row | In plain words | Why it is needed | How it helps | Needed or optional |
| --- | --- | --- | --- | --- |
| 1 | Read one input file | Nothing runs without input | Later steps use real data | needed |
| 2 | Rank two inputs | It shows the scoring works | The method test needs a ranking | needed |
| 3 | Test the method against the baseline | This is the question | It answers the goal | needed |

## Overview

| Part | What it settles | Rows |
| --- | --- | --- |
| Skeleton | One unit runs from input to ledger row | 1, 2 |
| Method | The method beats the baseline | 3 |

## Steps

| # | Step | Done when | Tier | Tests | Resource | Status | Branch / PR | Blocked by |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | The loader reads one file | `pytest` passes | standard | unit | none | closed | — | — |
| 2 | The scorer ranks two inputs | `pytest` passes | standard | unit | none | open | — | 1 |
| 3 | The method beats the baseline | `pytest` passes | standard | unit | none | open | — | 1, 2 |

## Open decisions

| Decision | Blocks step | Needed by | Answer |
| --- | --- | --- | --- |
| Which baseline is used | 3 | before row 3 | — |
"""

LOCKED_RECORD = MAP_RECORD.replace(
    "Registered: abc",
    f"Registered: {step_record.StepRecord('01-loader.md', MAP_RECORD).registration_hash()}",
)

ROW_4 = "| 4 | The ranking is reported | `pytest` passes | standard | unit | none | open | — | 3 |"


def plan_map_repo(repo: Path, plan: str = OVERVIEW_PLAN) -> Path:
    """Write a goal, a plan and a stale page, and return the page's path."""
    (repo / "CLAUDE.md").write_text("## The end goal\n\n> The method ranks A above B.\n")
    (repo / "docs" / "plan" / "PLAN.md").write_text(plan)
    page = repo / "docs" / "notebook" / "plan.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text("an earlier page")
    return page


def node_state(page: str, row: int) -> str:
    """Return the colour class of a row's node on the plan page."""
    found = re.search(rf'<g class="node row s-([a-z]+)" data-id="row-{row}"', page)
    assert found, f"row {row} has no node"
    return found.group(1)


def test_plan_map_shows_the_goal_every_part_and_every_row(repo: Path) -> None:
    page = plan_map_repo(repo)
    (repo / "docs" / "plan" / "steps").mkdir()
    record = LOCKED_RECORD.replace("Verdict: confirmed", "Verdict: contradicted")
    put_record(repo, "01-loader.md", record)

    built = tool("plan_map.py", repo, "build")
    assert built.returncode == 0, built.stderr
    assert "3 rows in 2 parts" in built.stdout
    text = page.read_text()
    assert "The method ranks A above B." in text
    for node in ('data-id="goal"', 'data-id="part-1"', 'data-id="part-2"'):
        assert node in text
    assert len(set(re.findall(r'data-id="row-(\d+)"', text))) == 3
    assert "Which baseline is used" in text and "1 of 2 steps closed" in text
    # Nobody has accepted the record yet, so its verdict waits on the user and is not settled.
    assert node_state(text, 1) == "awaiting"
    assert "its verdict is contradicted, so the next step waits" in text

    accepted = record.replace("Plan reviewed by: —", "Plan reviewed by: t 2026-12-02")
    put_record(repo, "01-loader.md", accepted)
    assert tool("plan_map.py", repo, "build").returncode == 0
    text = page.read_text()
    assert node_state(text, 1) == "contradicted"
    assert "its verdict is contradicted" not in text

    assert tool("notebook.py", repo, "build").returncode == 0
    assert 'href="plan.html"' in (repo / "docs" / "notebook" / "index.html").read_text()


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ("| 1, 2 |", "| 1 |", "row 2 is in no part"),
        ("| 3 |\n", "| 2, 3 |\n", "row 2 is in both"),
        ("| 3 |\n", "| 3, 4 |\n", "names row 4"),
        ("| 3 |\n", "| three |\n", "list of row numbers"),
        ("| — | 1, 2 |\n", "| — | 1, 2 |\n\n" + ROW_4 + "\n", "row 4 is in no part"),
        ("| 2 | The scorer", "| 2a | The scorer", "'2a' is not a whole number"),
        ("| 2 | The scorer", "| 1 | The scorer", "row 1 appears more than once"),
        ("| none | open | — | 1 |", "| none | done | — | 1 |", "the status 'done'"),
        ("| — | 1, 2 |", "| — | 1, 9 |", "blocked by row 9"),
        ("| unit | none | closed | — | — |", "| unit | closed | — | — |", "has 8 cells"),
        ("## Overview", "## Summary", "no '## Overview'"),
        ("| 3 |\n", "| 3-2 |\n", "list of row numbers"),
        ("| 3 |\n", "| 3, 3 |\n", "lists row 3 twice"),
        ("| 3 |\n", "| 3-900 |\n", "list of row numbers"),
        ("| Method |", "| Skeleton |", "appears twice in Overview"),
        ("| — | 1, 2 |", "| — | row 1 |", "not a list of row numbers"),
        ("| 2 | The scorer", "| ³ | The scorer", "not a whole number"),
    ],
)
def test_plan_map_refuses_a_plan_row_that_the_map_cannot_show(
    repo: Path, old: str, new: str, reason: str
) -> None:
    """A map that leaves out a row is what the user would approve, so no page is written."""
    assert old in OVERVIEW_PLAN
    page = plan_map_repo(repo, OVERVIEW_PLAN.replace(old, new, 1))
    checked = tool("plan_map.py", repo, "check")
    assert checked.returncode == 1 and reason in checked.stderr
    built = tool("plan_map.py", repo, "build")
    assert built.returncode == 1 and reason in built.stderr
    assert not page.exists(), "an earlier page that no longer shows the plan was kept"


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("status", "approved"),
    [
        ("approved 2026-12-01", True),
        ("draft (was approved 2026-11-01)", False),
        ("not approved", False),
        ("unapproved", False),
        ("draft, to be approved by the PI", False),
    ],
)
def test_plan_map_reads_the_approval_as_the_step_records_do(
    repo: Path, status: str, approved: bool
) -> None:
    """A status line that only mentions approval must not show the plan as approved."""
    page = plan_map_repo(repo, OVERVIEW_PLAN.replace("Status: draft", f"Status: {status}"))
    adopt(repo)  # the user signs a plan that states its approval, and nothing else
    assert tool("plan_map.py", repo, "build").returncode == 0
    text = page.read_text()
    assert ("Approve the plan" not in text) is approved
    assert ("The plan is not approved: its status line reads" not in text) is approved


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("answer", "waits"),
    [
        ("—", True),
        ("TBD", True),
        ("pending", True),
        ("?", True),
        ("`—`", True),
        ("*not yet*", True),
        ("Open", True),
        ("(open)", True),
        ("Open question", True),
        ("Not decided", True),
        ("unknown", True),
        ("— (asked 2026-12-01)", True),
        ("waiting for the user", True),
        ("Use the published baseline, 2026-12-03", False),
    ],
)
def test_plan_map_lists_a_decision_until_it_has_a_real_answer(
    repo: Path, answer: str, waits: bool
) -> None:
    plan = OVERVIEW_PLAN.replace("| before row 3 | — |", f"| before row 3 | {answer} |")
    page = plan_map_repo(repo, plan)
    assert tool("plan_map.py", repo, "build").returncode == 0
    text = page.read_text()
    waiting = text.split('<div class="wait">', 1)[1].split("</div>", 1)[0]
    assert ("Which baseline is used" in waiting) is waits
    assert "Which baseline is used" in text, "an answered decision stays on the page"


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("name", "record", "reason"),
    [
        ("1-loader.md", LOCKED_RECORD, "is not named as a step record is"),
        ("01_loader.md", LOCKED_RECORD, "is not named as a step record is"),
        (
            "01-loader.md",
            LOCKED_RECORD.replace("Status: approved 2026-12-01", "Status: draft"),
            "nobody approved its registration",
        ),
        ("04-later.md", LOCKED_RECORD, "row 4, which Steps does not have"),
        (
            "01-loader.md",
            LOCKED_RECORD.replace("returns 3 rows.", "returns 4 rows."),
            "its registration differs from the one that was approved",
        ),
    ],
)
def test_plan_map_refuses_a_record_whose_verdict_it_cannot_place(
    repo: Path, name: str, record: str, reason: str
) -> None:
    page = plan_map_repo(repo)
    (repo / "docs" / "plan" / "steps").mkdir()
    put_record(repo, name, record)
    built = tool("plan_map.py", repo, "build")
    assert built.returncode == 1 and reason in built.stderr
    assert not page.exists()


def test_plan_map_refuses_two_records_for_one_row(repo: Path) -> None:
    page = plan_map_repo(repo)
    (repo / "docs" / "plan" / "steps").mkdir()
    for name in ("01-loader.md", "001-loader.md"):
        put_record(repo, name, LOCKED_RECORD)
    built = tool("plan_map.py", repo, "build")
    assert built.returncode == 1 and "Row 1 has two step records" in built.stderr
    assert not page.exists()


def test_plan_map_lists_records_and_proposed_steps_that_wait_on_the_user(repo: Path) -> None:
    plan = OVERVIEW_PLAN.replace("Status: draft", "Status: approved 2026-12-01").replace(
        "## Open decisions",
        "## Proposed steps\n\n| Proposed | By | Reason |\n| --- | --- | --- |\n"
        "| Split row 3 | agent | `docs/plan/steps/01-loader.md` |\n\n## Open decisions",
    )
    page = plan_map_repo(repo, plan.replace("| before row 3 | — |", "| before row 3 | B1 |"))
    (repo / "docs" / "plan" / "steps").mkdir()
    put_record(repo, "01-loader.md", LOCKED_RECORD)
    draft = LOCKED_RECORD.split("## Result")[0].replace(
        "Status: approved 2026-12-01", "Status: draft"
    )
    draft += "## Result\n\n## Analysis\n\n## Consequence for the plan\n\n## Amendments\n"
    (repo / "docs" / "plan" / "steps" / "02-scorer.md").write_text(
        draft.replace("Step 1", "Step 2")
    )
    assert tool("plan_map.py", repo, "build").returncode == 0
    text = page.read_text()
    assert "accept it with <code>python3 tools/step_record.py accept 1</code>" in text
    assert "approve what it expects before the work starts" in text
    assert "Step 2 (Rank two inputs)" in text and "step_record.py approve 2" in text
    assert "1 proposed change(s) to the plan wait" in text
    assert "Nothing in the plan is waiting on you" not in text
    assert node_state(text, 1) == "awaiting" and node_state(text, 2) == "open"


def test_plan_map_shows_each_row_s_budget_and_expected_outcome(repo: Path) -> None:
    registration = (
        "\n## Registrations\n\n### Row 3 — The method beats the baseline\n\n"
        "#### Investigation\n\nRun both.\n\n#### Expected outcome\n\n"
        "The method ranks A above B in 9 of 10 cases.\n\n#### Discretion\n\nNone.\n"
    )
    plan = OVERVIEW_PLAN.replace(
        "| unit | none | open | — | 1, 2 |", "| unit | 2 CPU-hours | open | — | 1, 2 |"
    )
    page = plan_map_repo(repo, plan + registration)
    (repo / "docs" / "plan" / "steps").mkdir()
    put_record(repo, "01-loader.md", LOCKED_RECORD)
    assert tool("plan_map.py", repo, "build").returncode == 0
    data = re.search(r'<script id="data"[^>]*>(.*?)</script>', page.read_text(), re.S)
    assert data, "the page holds no panel data"
    panels = json.loads(data[1])
    row3 = dict(panels["row-3"]["details"])
    assert row3["Expected outcome"] == "The method ranks A above B in 9 of 10 cases."
    assert row3["Budget"] == "2 CPU-hours"
    assert row3["Registration"].startswith("Under `### Row 3`")
    row2 = dict(panels["row-2"]["details"])
    assert "/register-step writes it" in row2["Expected outcome"]
    assert row2["Registration"].startswith("None yet")
    row1 = dict(panels["row-1"]["details"])
    locked_in = "(as locked in `docs/plan/steps/01-loader.md`)"
    assert row1["Expected outcome"] == f"The loader returns 3 rows. {locked_in}"
    assert row1["Registration"].startswith("In `docs/plan/steps/01-loader.md`")


@pytest.mark.adversarial
def test_plan_map_lists_the_tickets_of_a_row(repo: Path) -> None:
    """Each ticket stands in the panel of its row, and a finished handoff note ends it."""
    table = (
        "## Tickets\n\n| # | Ticket | Done when | Importance | Touches | Waits for |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| 2.1 | The parser reads a file | `pytest` passes | — | `src/a` | — |\n"
        "| 2.2 | The writer writes a file | `pytest` passes | — | `src/b` | 2.1 |\n\n"
    )
    plan = OVERVIEW_PLAN.replace(
        "| Blocked by |\n| --- |", "| Blocked by | Touches |\n| --- | --- |"
    )
    for row, blocked, touches in ((1, "—", "data"), (2, "1", "src"), (3, "1, 2", "x")):
        plan = re.sub(
            rf"^(\| {row} \| The .*\| {blocked} \|)$", rf"\1 `{touches}` |", plan, flags=re.M
        )
    page = plan_map_repo(repo, plan.replace("## Open decisions", f"{table}## Open decisions"))
    notes = repo / "docs" / "plan" / "handoffs"
    notes.mkdir(parents=True, exist_ok=True)
    parts = (
        "What was decided, and why",
        "What failed",
        "What is verified, and what is not",
        "First action for whoever continues",
    )
    (notes / "02.1-parser.md").write_text("".join(f"## {part}\n\nNothing.\n\n" for part in parts))
    (notes / "02.2-writer.md").write_text("## What failed\n\nTODO\n")
    done = tool("plan_map.py", repo, "build")
    assert done.returncode == 0, done.stderr
    text = page.read_text()
    assert "2.1: The parser reads a file" in text and "handoffs/02.1-parser.md" in text
    assert "Waits for 2.1. State: no finished handoff note" in text

    head = "| Waits for |\n| --- | --- | --- | --- | --- | --- |"
    whole = (repo / "docs" / "plan" / "PLAN.md").read_text()
    chain = head.replace("|\n", "| Used by | Lost without it |\n") + " --- | --- |"
    new = whole.replace(head, chain).replace(
        "`src/a` | — |", "`src/a` | — | 2.2 | No text to use |"
    )
    new = new.replace("`src/b` | 2.1 |", "`src/b` | 2.1 | Method, 2 | No file |")
    (repo / "docs" / "plan" / "PLAN.md").write_text(new)
    done = tool("plan_map.py", repo, "build")
    assert done.returncode == 0, done.stderr
    assert "Used by ticket 2.2. Without it: No text to use." in page.read_text()
    (repo / "docs" / "plan" / "PLAN.md").write_text(new.replace("| 2.2 | No", "| 2.7 | No"))
    done = tool("plan_map.py", repo, "check")
    assert done.returncode == 1 and "ticket 2.1 is used by '2.7', which is no row" in done.stderr
    (repo / "docs" / "plan" / "PLAN.md").write_text(whole)

    bad = page.parent.parent / "plan" / "PLAN.md"
    bad.write_text(bad.read_text().replace("| 2.1 |\n\n", "| 2.9 |\n\n"))
    done = tool("plan_map.py", repo, "build")
    assert done.returncode == 1 and "waits for ticket 2.9" in done.stderr
    assert not page.exists()


def test_plan_map_escapes_the_plan_and_keeps_its_placeholders_inert(repo: Path) -> None:
    plan = OVERVIEW_PLAN.replace(
        "The scorer ranks two inputs", "@@DATA@@ <b>bold</b> <!--<script> @@SVG@@"
    )
    page = plan_map_repo(repo, plan)
    (repo / "CLAUDE.md").write_text("## The end goal\n\n> A <i>ranks</i> @@WAITING@@ B.\n")
    assert tool("plan_map.py", repo, "build").returncode == 0
    text = page.read_text()
    assert "<b>bold</b>" not in text and "<i>ranks</i>" not in text
    assert text.count("<script") == 2 and text.count("<svg") == 1
    assert text.count('<div class="wait">') == 1


def test_plan_map_keeps_a_dropped_row_dropped_whatever_its_verdict(repo: Path) -> None:
    plan = OVERVIEW_PLAN.replace("| none | closed | — | — |", "| none | dropped | — | — |")
    page = plan_map_repo(repo, plan)
    (repo / "docs" / "plan" / "steps").mkdir()
    accepted = LOCKED_RECORD.replace("Plan reviewed by: —", "Plan reviewed by: t 2026-12-02")
    put_record(repo, "01-loader.md", accepted)
    assert tool("plan_map.py", repo, "build").returncode == 0
    assert node_state(page.read_text(), 1) == "dropped"


def test_plan_map_reads_proposed_steps_written_as_prose_or_struck_through(repo: Path) -> None:
    prose = OVERVIEW_PLAN.replace(
        "## Open decisions", "## Proposed steps\n\nNone at present.\n\n## Open decisions"
    )
    page = plan_map_repo(repo, prose)
    assert tool("plan_map.py", repo, "build").returncode == 0
    assert "proposed change" not in page.read_text()
    decided = OVERVIEW_PLAN.replace(
        "## Open decisions",
        "## Proposed steps\n\n| Proposed | By | Reason |\n| --- | --- | --- |\n"
        "| ~~Add row 4~~ (accepted 2026-12-01) | agent | x |\n\n## Open decisions",
    )
    page = plan_map_repo(repo, decided)
    assert tool("plan_map.py", repo, "build").returncode == 0
    assert "proposed change" not in page.read_text()


def test_plan_map_names_a_row_listed_twice_without_calling_it_missing(repo: Path) -> None:
    plan_map_repo(repo, OVERVIEW_PLAN.replace("| 3 |\n", "| 3, 3 |\n", 1))
    checked = tool("plan_map.py", repo, "check")
    assert checked.returncode == 1 and "lists row 3 twice" in checked.stderr
    assert "row 3 is in no part" not in checked.stderr


def test_plan_map_refuses_a_goal_it_cannot_find(repo: Path) -> None:
    page = plan_map_repo(repo)
    (repo / "CLAUDE.md").write_text("## The end goal\n\nThe method ranks A above B.\n")
    built = tool("plan_map.py", repo, "build")
    assert built.returncode == 1 and "states no end goal" in built.stderr
    assert not page.exists()


def test_plan_map_names_the_template_example_after_an_update(repo: Path) -> None:
    """An update adds the template's example part to an older plan; the reason says so."""
    example = (
        "| Working skeleton | A broken commit fails CI, and one unit runs from input to ledger "
        "row | 1, 2 |"
    )
    plan = OVERVIEW_PLAN.replace(
        "| Skeleton | One unit runs from input to ledger row | 1, 2 |\n"
        "| Method | The method beats the baseline | 3 |",
        example,
    )
    page = plan_map_repo(repo, plan)
    built = tool("plan_map.py", repo, "build")
    assert built.returncode == 1 and "row 3 is in no part" in built.stderr
    assert "still holds the template's example part" in built.stderr
    assert "Add it to the part" not in built.stderr
    assert not page.exists()


def test_plan_map_deletes_the_earlier_page_when_the_tool_itself_fails(
    repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """A copy of the tool without its page template fails while rendering."""
    copy = tmp_path_factory.mktemp("tools")
    for name in ("plan_map.py", "plan_steps.py", "step_record.py", "approvals.py", "unslop.py"):
        shutil.copy(ROOT / "tools" / name, copy / name)
    page = plan_map_repo(repo)
    built = subprocess.run(
        [PYTHON, str(copy / "plan_map.py"), "--root", str(repo), "build"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert built.returncode == 1 and "The tool failed on this plan" in built.stderr
    assert not page.exists()


# -- tools/plan_steps.py: the plan page, the research map and the report read one plan ----

STEPS_HEAD = (
    "| # | Step | Done when | Tier | Tests | Resource | Status | Branch / PR | Blocked by |\n"
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
)
LOAD_ROW = "| 1 | Load | `pytest` passes | standard | unit | none | open | — | — |\n"
SCORE_ROW = "| 2 | Score | `pytest` passes | standard | unit | none | open | — | 1 |\n"
ROW_3 = "| 3 | Hidden | `pytest` passes | standard | unit | none | closed | — | 2 |\n"
REORDERED = (
    "| # | Status | Step | Done when | Tier | Tests | Resource | Branch / PR | Blocked by |\n"
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
    "| 1 | open | Load | `pytest` passes | standard | unit | none | — | — |\n"
    "| 2 | open | Score | `pytest` passes | standard | unit | none | — | 1 |\n"
)


def steps_plan(steps: str, more: str = "") -> str:
    """Return a plan whose one part holds rows 1 and 2, with *steps* as its Steps section."""
    return (
        "# Global plan\n\nStatus: draft\n\n## Overview\n\n"
        "| Part | What it settles | Rows |\n| --- | --- | --- |\n| Skeleton | It runs | 1, 2 |\n\n"
        f"## Steps\n\n{steps}\n{more}"
    )


def rows_read_by_each_tool(repo: Path) -> list[dict[int, tuple[str, str]]]:
    """Return the number, the step and the status of every row, as each of the three reads it."""
    by_plan_page = {n: (r.step, r.status) for n, r in plan_map.PlanOverview(repo).rows.items()}
    by_report = {r.number: (r.step, r.status) for r in report.Plan(repo).rows()}
    research = notebook.ResearchMap(repo)
    by_map = {n: (s.title.split(". ", 1)[1], s.state) for n, s in research.steps.items()}
    return [by_plan_page, by_report, by_map]


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("steps", "second_step"),
    [
        (STEPS_HEAD + LOAD_ROW + SCORE_ROW, "Score"),
        (STEPS_HEAD + LOAD_ROW + SCORE_ROW.replace("Score", "Score a \\| b"), "Score a | b"),
        (STEPS_HEAD + LOAD_ROW + "  " + SCORE_ROW, "Score"),
        (STEPS_HEAD + LOAD_ROW + SCORE_ROW.rstrip().rstrip("|") + "\n", "Score"),
        (REORDERED, "Score"),
        (STEPS_HEAD + LOAD_ROW + "\n### Later rows\n\n" + SCORE_ROW, "Score"),
        (STEPS_HEAD + LOAD_ROW + SCORE_ROW + "<!--\n" + ROW_3 + "-->\n", "Score"),
        (STEPS_HEAD + LOAD_ROW + SCORE_ROW + "```\n" + ROW_3 + "```\n", "Score"),
    ],
    ids=[
        "plain",
        "escaped-pipe",
        "indented",
        "no-trailing-pipe",
        "reordered",
        "subheading",
        "row-in-a-comment",
        "row-in-a-code-fence",
    ],
)
def test_the_three_tools_read_the_same_rows_from_one_steps_table(
    repo: Path, steps: str, second_step: str
) -> None:
    """The plan page, the report and the research map show every row as the plan states it."""
    (repo / "docs" / "plan" / "PLAN.md").write_text(steps_plan(steps))
    expected = {1: ("Load", "open"), 2: (second_step, "open")}
    assert rows_read_by_each_tool(repo) == [expected, expected, expected]


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("plan", "reason"),
    [
        (
            steps_plan(STEPS_HEAD + LOAD_ROW, "## Steps\n\n" + STEPS_HEAD + SCORE_ROW),
            "'## Steps' sections",
        ),
        (
            steps_plan(STEPS_HEAD + LOAD_ROW + SCORE_ROW + "| 3 | Short | x |\n"),
            "has 3 cells and its header has 9",
        ),
    ],
    ids=["second-steps-section", "short-row"],
)
def test_the_three_tools_name_a_steps_table_they_cannot_read(
    repo: Path, plan: str, reason: str
) -> None:
    """No tool shows a plan with a row left out, and each one says why."""
    plan_map_repo(repo, plan)
    for name in ("plan_map.py", "report.py", "notebook.py"):
        checked = tool(name, repo, "check")
        assert checked.returncode == 1, name
        assert reason in checked.stdout + checked.stderr, name
    assert tool("notebook.py", repo, "build").returncode == 0
    assert html.escape(reason) in (repo / "docs" / "notebook" / "index.html").read_text()


ACCEPTED_RECORD = LOCKED_RECORD.replace("Plan reviewed by: —", "Plan reviewed by: t")
RESULT_LINE = "- The loader returned 3 rows; the log is `runs/one/loader.log`.\n"


@pytest.mark.parametrize(
    ("record", "row_status", "state", "label"),
    [
        (None, "closed", "closed", "row 1 · closed"),
        (
            LOCKED_RECORD.replace("Status: approved 2026-12-01", "Status: draft").replace(
                "Verdict: confirmed", "Verdict: —"
            ),
            "closed",
            "inprogress",
            "row 1 · closed · record draft",
        ),
        (
            LOCKED_RECORD.replace(RESULT_LINE, "").replace("Verdict: confirmed", "Verdict: —"),
            "closed",
            "inprogress",
            "row 1 · closed · record open",
        ),
        (
            LOCKED_RECORD.replace("## Consequence for the plan\n\nNone.\n", ""),
            "closed",
            "inprogress",
            "row 1 · closed · confirmed, not yet accepted",
        ),
        (LOCKED_RECORD, "closed", "awaiting", "row 1 · closed · confirmed, to accept"),
        (ACCEPTED_RECORD, "closed", "confirmed", "row 1 · closed · confirmed"),
        (ACCEPTED_RECORD, "dropped", "dropped", "row 1 · dropped · confirmed"),
    ],
    ids=[
        "no-record",
        "draft",
        "open",
        "awaiting-analysis",
        "awaiting-acceptance",
        "accepted",
        "dropped-row",
    ],
)
def test_the_plan_page_and_the_research_map_colour_a_row_alike(
    repo: Path, record: str | None, row_status: str, state: str, label: str
) -> None:
    """A verdict colours a row only after a person has accepted its record (5.8, row 7).

    A row that the plan marks closed while its record is still in work is not drawn as
    closed, and the label says which of the two the colour comes from.
    """
    plan = OVERVIEW_PLAN.replace("| none | closed |", f"| none | {row_status} |", 1)
    plan_page = plan_map_repo(repo, plan)
    (repo / "docs" / "plan" / "steps").mkdir()
    if record is not None:
        put_record(repo, "01-loader.md", record)
    built = tool("plan_map.py", repo, "build")
    assert built.returncode == 0, built.stderr
    assert tool("notebook.py", repo, "build").returncode == 0
    research = (repo / "docs" / "notebook" / "index.html").read_text()
    found = re.search(r'<g class="node step s-([a-z]+)" data-id="step-1"', research)
    assert found, "row 1 has no node on the research map"
    assert node_state(plan_page.read_text(), 1) == state
    assert found.group(1) == state
    assert html.escape(label) in plan_page.read_text()
    assert page_data(research)["step-1"]["label"] == label
    for page in (research, plan_page.read_text()):
        assert ">closed, or a result you accepted" in page
        assert "confirmed or worked" not in page


@pytest.mark.adversarial
def test_the_research_map_names_each_record_it_cannot_place_and_draws_no_node_for_it(
    repo: Path,
) -> None:
    """A misnamed record and a record of a row the plan does not have are named, not drawn."""
    plan_map_repo(repo)
    steps = repo / "docs" / "plan" / "steps"
    steps.mkdir()
    unfinished = MAP_RECORD.split("## Result")[0] + "## Result\n\n## Analysis\n\n## Amendments\n"
    (steps / "loader.md").write_text(unfinished)
    (steps / "07-extra.md").write_text(unfinished)
    reasons = ("loader.md is not named as a step record is", "belongs to row 7, which Steps")
    for name in ("plan_map.py", "notebook.py"):
        checked = tool(name, repo, "check")
        assert checked.returncode == 1, name
        assert all(reason in checked.stderr for reason in reasons), name
    assert tool("notebook.py", repo, "build").returncode == 0
    page = (repo / "docs" / "notebook" / "index.html").read_text()
    assert 'data-id="step-7"' not in page
    assert all(reason in page for reason in reasons)


@pytest.mark.adversarial
def test_the_research_map_keeps_an_html_comment_in_the_plan_inert(repo: Path) -> None:
    """A ``<!--`` in the page data would change how the browser reads the script block."""
    plan = MAP_PLAN.replace("The loader reads one file", "The loader <!-- reads </script>")
    (repo / "docs" / "plan" / "PLAN.md").write_text(plan)
    assert tool("notebook.py", repo, "build").returncode == 0
    page = (repo / "docs" / "notebook" / "index.html").read_text()
    data = page.split('<script id="data" type="application/json">', 1)[1].split("</script>")[0]
    assert "<" not in data
    assert json.loads(data)["step-1"]["title"] == "1. The loader <!-- reads </script>"


def page_data(page: str) -> dict[str, dict[str, object]]:
    """Return the panel data of every node of a research map page."""
    data = page.split('<script id="data" type="application/json">', 1)[1].split("</script>")[0]
    found: dict[str, dict[str, object]] = json.loads(data)
    return found


@pytest.mark.adversarial
def test_the_research_map_keeps_a_placeholder_in_the_goal_or_a_cell_inert(repo: Path) -> None:
    """Text that looks like a placeholder of the page is shown as text, never filled in."""
    (repo / "CLAUDE.md").write_text("## The end goal\n\n> The goal @@SUMMARY@@ stays.\n")
    plan = MAP_PLAN.replace("The loader reads one file", "The loader @@DATA@@ @@GOAL@@")
    (repo / "docs" / "plan" / "PLAN.md").write_text(plan)
    assert tool("notebook.py", repo, "build").returncode == 0
    page = (repo / "docs" / "notebook" / "index.html").read_text()
    assert "<strong>End goal.</strong> The goal @@SUMMARY@@ stays.</p>" in page
    assert page.count('<script id="data"') == 1
    assert page.count('"id": "step-1"') == 1
    assert page_data(page)["step-1"]["title"] == "1. The loader @@DATA@@ @@GOAL@@"


ROW_WITHOUT_PIPE = "2 | Score | `pytest` passes | standard | unit | none | open | — | 1 |\n"


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("plan", "reason"),
    [
        (steps_plan(STEPS_HEAD + LOAD_ROW + ROW_WITHOUT_PIPE), "leading '|'"),
        (
            steps_plan(STEPS_HEAD + LOAD_ROW + SCORE_ROW).replace(
                "## Steps\n", "## Steps (revised)\n"
            ),
            "outside '## Steps'",
        ),
        (
            steps_plan(STEPS_HEAD + LOAD_ROW, "## Later\n\n" + STEPS_HEAD + SCORE_ROW),
            "outside '## Steps'",
        ),
    ],
    ids=["row-without-leading-pipe", "renamed-section", "rows-under-another-heading"],
)
def test_no_tool_passes_a_plan_whose_rows_it_does_not_read(
    repo: Path, plan: str, reason: str
) -> None:
    """A row that no tool reads would leave the report's denominator short in silence (4.5)."""
    plan_map_repo(repo, plan)
    for name in ("plan_map.py", "report.py", "notebook.py"):
        checked = tool(name, repo, "check")
        assert checked.returncode == 1, name
        assert reason in checked.stdout + checked.stderr, name
    assert "map" not in tool("report.py", repo, "check").stdout


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "plan",
    [steps_plan(STEPS_HEAD), steps_plan("No table yet.\n"), None],
    ids=["empty-table", "no-table", "no-plan"],
)
def test_the_research_map_names_a_record_that_the_plan_has_no_row_for(
    repo: Path, plan: str | None
) -> None:
    """A record that the map cannot place is named, whatever the plan lacks."""
    if plan is not None:
        (repo / "docs" / "plan" / "PLAN.md").write_text(plan)
    (repo / "docs" / "plan" / "steps").mkdir()
    put_record(repo, "01-loader.md", ACCEPTED_RECORD)
    checked = tool("notebook.py", repo, "check")
    assert checked.returncode == 1
    assert "01-loader.md belongs to row 1" in checked.stderr
    assert tool("notebook.py", repo, "build").returncode == 0
    page = (repo / "docs" / "notebook" / "index.html").read_text()
    assert "01-loader.md belongs to row 1" in page
    assert 'data-id="step-1"' not in page


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("plan", "record", "reason"),
    [
        (
            MAP_PLAN,
            ACCEPTED_RECORD.replace("returns 3 rows.", "returns 4 rows."),
            "its registration differs from the one that was approved",
        ),
        (
            MAP_PLAN,
            MAP_RECORD.replace("Status: approved 2026-12-01", "Status: draft"),
            "nobody approved its registration",
        ),
        (MAP_PLAN.replace("| none | closed |", "| none | done |", 1), ACCEPTED_RECORD, "'done'"),
        (
            MAP_PLAN.replace("| none | closed | — | — |", "| none | closed | — | row 0 |"),
            ACCEPTED_RECORD,
            "not a list of row numbers",
        ),
    ],
    ids=["registration-edited", "verdict-without-approval", "bad-status", "bad-blocked-by"],
)
def test_the_research_map_draws_no_node_for_a_row_it_names_as_a_problem(
    repo: Path, plan: str, record: str, reason: str
) -> None:
    """The page never colours a row that its own list of problems says it cannot show."""
    (repo / "docs" / "plan" / "PLAN.md").write_text(plan)
    (repo / "docs" / "plan" / "steps").mkdir()
    put_record(repo, "01-loader.md", record)
    assert tool("notebook.py", repo, "build").returncode == 0
    page = (repo / "docs" / "notebook" / "index.html").read_text()
    assert reason in html.unescape(page)
    assert 'data-id="step-1"' not in page
    assert 'data-id="step-2"' in page


@pytest.mark.adversarial
def test_the_research_map_counts_every_row_and_names_why_a_record_has_no_place(
    repo: Path,
) -> None:
    """A record of an unreadable row is not said to have no row, and the count says 2 rows."""
    plan_map_repo(repo, steps_plan(STEPS_HEAD + LOAD_ROW + "| 2 | Short | x |\n"))
    (repo / "docs" / "plan" / "steps").mkdir()
    put_record(repo, "02-score.md", ACCEPTED_RECORD)
    checked = tool("notebook.py", repo, "check")
    assert "02-score.md belongs to row 2, whose line in Steps cannot be read" in checked.stderr
    assert "which Steps does not have" not in checked.stderr
    assert tool("notebook.py", repo, "build").returncode == 0
    page = (repo / "docs" / "notebook" / "index.html").read_text()
    assert "The plan has 2 rows, and the map shows 1 of them" in page
    assert "planned steps" not in page


def test_the_plan_page_does_not_call_a_table_with_a_missing_column_empty(repo: Path) -> None:
    """A missing column is named once, and the rows under it are not said to be absent."""
    plan_map_repo(repo, OVERVIEW_PLAN.replace("| Done when |", "| Done |"))
    checked = tool("plan_map.py", repo, "check")
    assert checked.returncode == 1
    assert "has no column 'done when'" in checked.stderr
    assert "holds no row" not in checked.stderr


# -- tools/report.py: the report that a run hands to the user (sequencing.md 5.11) --------


def finished(
    repo: Path, verdict: str = "confirmed", analysis: str = "A1 held.", body: str = PLAN_ROW
) -> Path:
    """Return a locked record of row 3 that holds a result, an analysis and a consequence."""
    write_plan(repo, body=body)
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0
    record = repo / RECORD
    replace(
        record,
        "## Result\n",
        "## Result\n\n11 of 12 systems within 0.5 kcal/mol.\n\nReported values: none\n",
    )
    replace(record, "Verdict: —", f"Verdict: {verdict}\n\n{analysis}")
    replace(record, "## Consequence for the plan\n", "## Consequence for the plan\n\nRow 4.\n")
    return record


def plan_with_status(repo: Path, status: str) -> None:
    """Write a plan whose row 3 carries *status* in the Steps table."""
    steps = (
        "## Steps\n\n"
        "| # | Step | Done when | Tier | Tests | Resource | Status | Branch / PR | Blocked by |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
        f"| 3 | The scorer runs | the test passes | standard | unit | none | {status} | — | — |\n\n"
    )
    write_plan(repo, body=steps + PLAN_ROW)


def test_report_states_the_expectation_the_result_and_the_verdict_together(repo: Path) -> None:
    """The report adds adjacency, and every sentence of it comes from a record (5.11)."""
    (repo / "CLAUDE.md").write_text("# Project\n\n> State X is reached below cost Y.\n\n## Rules\n")
    (repo / "docs" / "plan" / "queue.md").write_text(
        "# Task queue\n\n"
        "| Id | Task | Found in | Blocks | Status |\n"
        "| --- | --- | --- | --- | --- |\n"
    )
    finished(repo)
    plan_with_status(repo, "in progress")
    assert tool("report.py", repo, "check").returncode == 0
    assert tool("report.py", repo, "write").returncode == 0

    written = next((repo / "docs" / "reports").glob("*-run.md")).read_text()
    assert "State X is reached below cost Y." in written
    assert "1 of 1 rows produced a result" in written
    for heading in ("## Summary", "## Assumptions", "## Findings", "## Next steps"):
        assert heading in written
    finding = written.split("## Findings", 1)[1]
    assert "At least 10 of the 12 systems" in finding  # the expectation, as it was locked
    assert "11 of 12 systems within 0.5" in finding  # the result
    assert "Verdict: **confirmed**" in finding
    assert "<!--" not in written  # a template comment never reaches the report


@pytest.mark.adversarial
def test_report_refuses_a_verdict_whose_record_holds_no_result(repo: Path) -> None:
    """A verdict with nothing to be a reading of (5.11)."""
    record = finished(repo)
    replace(record, "\n11 of 12 systems within 0.5 kcal/mol.\n\nReported values: none\n", "\n")
    refused = tool("report.py", repo, "check")
    assert refused.returncode == 1
    assert "nothing for the verdict to be a reading of" in refused.stdout
    assert not (repo / "docs" / "reports").exists()


@pytest.mark.adversarial
def test_report_refuses_confirmed_over_an_assumption_that_did_not_hold(repo: Path) -> None:
    """A result read against a prediction that had stopped applying (5.11, 5.10)."""
    finished(repo, verdict="confirmed", analysis="A1 is not held: the unit was kJ/mol.")
    refused = tool("report.py", repo, "check")
    assert refused.returncode == 1
    assert "records A1 as not held" in refused.stdout


COVERED_ROW = PLAN_ROW.replace(
    "False when the header states another unit.\n",
    "False when the header states another unit.\n"
    "A2. Every system finishes within the budget. Covered by the expectation: a system that\n"
    "does not finish counts as outside 0.5 kcal/mol, so the count still decides.\n",
)


def test_report_accepts_confirmed_when_the_failed_assumption_was_covered(repo: Path) -> None:
    """An assumption that the expectation anticipated before the work is not a stop (5.10)."""
    finished(repo, analysis="A2 is not held: one system ran out of time.", body=COVERED_ROW)
    assert tool("report.py", repo, "check").returncode == 0
    assert tool("report.py", repo, "write").returncode == 0
    written = next((repo / "docs" / "reports").glob("*-run.md")).read_text()
    assert "A2 not held, covered by the expectation" in written


@pytest.mark.adversarial
def test_report_refuses_confirmed_when_only_another_assumption_was_covered(repo: Path) -> None:
    """Covering A2 says nothing about A1, so A1 failing still refuses (5.10, 4.6)."""
    finished(repo, analysis="A1 is not held: the unit was kJ/mol.", body=COVERED_ROW)
    refused = tool("report.py", repo, "check")
    assert refused.returncode == 1
    assert "records A1 as not held" in refused.stdout


@pytest.mark.adversarial
def test_report_refuses_a_plan_row_that_changed_under_a_locked_record(repo: Path) -> None:
    """The expectation the report would print is not the one that was approved (5.11)."""
    finished(repo)
    plan = repo / "docs" / "plan" / "PLAN.md"
    plan.write_text(plan.read_text().replace("At least 10 of the 12", "At least 6 of the 12"))
    refused = tool("report.py", repo, "check")
    assert refused.returncode == 1
    assert "the plan row that locked it has changed" in refused.stdout


@pytest.mark.adversarial
def test_report_refuses_a_row_that_ran_with_no_record(repo: Path) -> None:
    """A row the report would leave out in silence (5.11, 4.5)."""
    plan_with_status(repo, "closed")
    refused = tool("report.py", repo, "check")
    assert refused.returncode == 1
    assert "has no step record" in refused.stdout

    plan_with_status(repo, "open")
    assert tool("report.py", repo, "check").returncode == 0


@pytest.mark.adversarial
def test_report_reads_every_row_of_a_steps_table_split_by_a_blank_line(repo: Path) -> None:
    """A blank line inside the table must not shorten the denominator in silence (4.5)."""
    head = (
        "## Steps\n\n"
        "| # | Step | Done when | Tier | Tests | Resource | Status | Branch / PR | Blocked by |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
    )
    row = "| {n} | Step {n} | the test passes | standard | unit | none | open | — | — |\n"
    steps = head + row.format(n=1) + row.format(n=2) + "\n" + row.format(n=3) + "\n"
    write_plan(repo, body=steps + "## Open decisions\n\nNone.\n\n" + PLAN_ROW)
    assert tool("report.py", repo, "write").returncode == 0
    written = next((repo / "docs" / "reports").glob("*-run.md")).read_text()
    assert "0 of 3 rows produced a result" in written

    twice = head + row.format(n=1) + row.format(n=2) + row.format(n=2) + "\n"
    write_plan(repo, body=twice + PLAN_ROW)
    refused = tool("report.py", repo, "check")
    assert refused.returncode == 1
    assert "row 2 appears more than once" in refused.stdout


def test_report_counts_what_it_does_not_report(repo: Path) -> None:
    """Nothing missing is left out in silence; it is a count with its denominator (4.5)."""
    register(repo)
    assert tool("step_record.py", repo, "approve", "3", "--by", "A. Author").returncode == 0
    assert tool("report.py", repo, "write").returncode == 0
    written = next((repo / "docs" / "reports").glob("*-run.md")).read_text()
    assert "0 of 0 rows produced a result" in written
    assert "1 record(s) are still in work" in written
    assert "No step of this run produced a result." in written


def test_report_counts_a_result_that_matches_no_plan_row_outside_the_denominator(
    repo: Path,
) -> None:
    """A record with no row of its own never makes the headline read `1 of 0` (4.5, 3.1)."""
    finished(repo)  # row 3 has a registration, and the plan has no Steps table
    assert tool("report.py", repo, "write").returncode == 0
    written = next((repo / "docs" / "reports").glob("*-run.md")).read_text()
    assert "0 of 0 rows produced a result" in written
    assert "1 record(s) with a result match no row of the plan: step 03" in written
    assert "### Step 03" in written


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (
            lambda text: re.sub(r"^Status: approved.*$", "Status: draft", text, flags=re.M),
            "nobody approved its registration",
        ),
        (
            lambda text: text.replace("At least 10 of the 12", "At least 9 of the 12", 1),
            "its registration differs from the one that was approved",
        ),
        (None, "Row 3 has two step records"),
    ],
    ids=["verdict-without-approval", "registration-edited", "two-records"],
)
def test_report_refuses_a_record_that_the_plan_pages_refuse(
    repo: Path, change: Callable[[str], str] | None, reason: str
) -> None:
    """The report pairs records with rows as the plan page does (5.11)."""
    path = finished(repo)
    if change is None:
        (path.parent / "03-other.md").write_text(path.read_text())
    else:
        path.write_text(change(path.read_text()))
    refused = tool("report.py", repo, "check")
    assert refused.returncode == 1
    assert reason in refused.stdout
    assert tool("report.py", repo, "write").returncode == 1


REPORT_HEAD = "## Steps\n\n" + STEPS_HEAD
SCORER_ROW = "| 3 | The scorer runs | the test passes | standard | unit | none | open | — | — |\n"
NEXT_ROW = (
    "| 4 | The ranking is reported | the test passes | standard | unit | none | open | — | {} |\n"
)


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("steps", "more"),
    [
        (REPORT_HEAD + SCORER_ROW + NEXT_ROW.format("3 (CI)"), ""),
        (REPORT_HEAD + SCORER_ROW + NEXT_ROW.format("row 3"), ""),
        (REPORT_HEAD + SCORER_ROW + NEXT_ROW.format("after row 3"), ""),
        (REPORT_HEAD + SCORER_ROW + NEXT_ROW.format("9"), ""),
        (
            REPORT_HEAD + SCORER_ROW + NEXT_ROW.format("3"),
            "\n### Notes\n\n| Note | Detail |\n| --- | --- |\n| a | b |\n",
        ),
        (
            REPORT_HEAD + SCORER_ROW + NEXT_ROW.format("3"),
            "\n### Row 4 — The ranking\n\n#### What each outcome will mean\n\n"
            "| Outcome | What it means | Consequence for the plan |\n| --- | --- | --- |\n"
            "| As expected | It ranks | Row 5 starts |\n",
        ),
        (
            (REPORT_HEAD + SCORER_ROW + NEXT_ROW.format("3"))
            .replace(" Done when |", "")
            .replace(" the test passes |", ""),
            "",
        ),
        (
            (REPORT_HEAD + SCORER_ROW + NEXT_ROW.format("3"))
            .replace(" Blocked by |", "")
            .replace(" — | 3 |", " — |")
            .replace(" — | — |\n", " — |\n"),
            "",
        ),
        (
            REPORT_HEAD + SCORER_ROW + NEXT_ROW.format("3"),
            "\n## Notes\n\n```\n## Steps\n\n" + STEPS_HEAD + SCORER_ROW + "```\n",
        ),
        (REPORT_HEAD + SCORER_ROW + NEXT_ROW.format("3"), "\n## Steps\n\n"),
    ],
    ids=[
        "blocked-by-with-a-note",
        "blocked-by-row-n",
        "blocked-by-after-row-n",
        "blocked-by-an-unknown-row",
        "notes-table-inside-steps",
        "registration-table-inside-steps",
        "no-done-when-column",
        "no-blocked-by-column",
        "steps-heading-in-a-code-fence",
        "empty-second-steps-heading",
    ],
)
def test_report_writes_a_plan_whose_rows_it_reads_whatever_the_plan_page_needs(
    repo: Path, steps: str, more: str
) -> None:
    """The report refuses only what changes the row count, a status or a pairing (5.11).

    It runs in pre-commit and in CI, so a refusal over a cell that changes no word of the
    report would block every commit.
    """
    write_plan(repo, body=steps + more + "\n" + PLAN_ROW)
    checked = tool("report.py", repo, "check")
    assert checked.returncode == 0, checked.stdout
    assert [row.number for row in report.Plan(repo).rows()] == [3, 4]


@pytest.mark.parametrize(
    "more",
    ["\n## Notes\n\n```\n## Steps\n\n" + STEPS_HEAD + "```\n", "\n## Steps\n\n"],
    ids=["steps-heading-in-a-code-fence", "empty-second-steps-heading"],
)
def test_plan_map_draws_a_plan_with_a_steps_heading_that_holds_no_rows(
    repo: Path, more: str
) -> None:
    """A heading in a code fence, or one with nothing under it, adds no row and no refusal."""
    plan_map_repo(repo, OVERVIEW_PLAN + more)
    built = tool("plan_map.py", repo, "build")
    assert built.returncode == 0, built.stderr


def test_report_states_an_empty_steps_table_as_it_is(repo: Path) -> None:
    """An empty table is not called absent, and a missing one is not called empty."""
    write_plan(repo, body=REPORT_HEAD + "\n" + PLAN_ROW)
    assert tool("report.py", repo, "write").returncode == 0
    written = next((repo / "docs" / "reports").glob("*-run.md")).read_text()
    assert "'## Steps' in `docs/plan/PLAN.md` holds no row" in written
    assert "holds no Steps table" not in written


# -- round three: the report never leaves a row out in silence ----------------------------

NOTES = "\n### Notes\n\n| Note | Detail |\n| --- | --- |\n| a | b |\n\n"
ROW_2_IN_PROGRESS = SCORE_ROW.replace("| open |", "| in progress |")


def plan_rows_and_check(
    repo: Path, plan: str
) -> tuple[list[int], subprocess.CompletedProcess[str]]:
    """Write *plan* and return the rows that the report counts and its check."""
    (repo / "docs" / "plan" / "PLAN.md").write_text(plan)
    return [row.number for row in report.Plan(repo).rows()], tool("report.py", repo, "check")


@pytest.mark.adversarial
def test_report_counts_a_row_that_follows_another_table_inside_steps(repo: Path) -> None:
    """A table run ends at a blank line, so a row after a notes table is a row again (N1)."""
    rows, checked = plan_rows_and_check(
        repo, steps_plan(STEPS_HEAD + LOAD_ROW + NOTES + ROW_2_IN_PROGRESS)
    )
    assert rows == [1, 2]
    assert checked.returncode == 1 and "row 2 of docs/plan/PLAN.md says" in checked.stdout

    rows, checked = plan_rows_and_check(
        repo, steps_plan(STEPS_HEAD + LOAD_ROW + SCORE_ROW + NOTES + ROW_2_IN_PROGRESS)
    )
    assert checked.returncode == 1 and "row 2 appears more than once" in checked.stdout


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "plan",
    [
        "# Plan\n\n## Inventory\n\n```\nnot closed\n\n" + steps_plan(STEPS_HEAD + LOAD_ROW),
        "# Plan\n\n## Inventory\n\n~~~~\nclosed by a shorter fence\n~~~\n\n"
        + steps_plan(STEPS_HEAD + LOAD_ROW),
        "# Plan\n\n<!--\nnot closed\n\n" + steps_plan(STEPS_HEAD + LOAD_ROW),
    ],
    ids=["unclosed-fence", "fence-closed-by-a-shorter-one", "unclosed-comment"],
)
def test_report_names_a_fence_or_comment_that_is_never_closed(repo: Path, plan: str) -> None:
    """An unclosed fence or comment is a problem, and it hides no row (N2)."""
    rows, checked = plan_rows_and_check(repo, plan)
    assert rows == [1]
    assert checked.returncode == 1 and "never closed" in checked.stdout
    assert "holds no Steps table" not in checked.stdout


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "prose",
    ["```python3 tools/x.py``` runs it.\n\n", "Never use `<!--` in a cell.\n\n"],
    ids=["backticks-in-an-info-string", "comment-opener-in-a-code-span"],
)
def test_prose_in_steps_hides_no_row(repo: Path, prose: str) -> None:
    """Text that only looks like a fence or a comment opener hides nothing (N3, N6)."""
    plan = steps_plan(prose + STEPS_HEAD + LOAD_ROW + SCORE_ROW, "\n<!-- a real comment -->\n")
    rows, checked = plan_rows_and_check(repo, plan)
    assert rows == [1, 2]
    assert checked.returncode == 0, checked.stdout


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "table",
    [
        "## Risks\n\n| # | Risk | Status |\n| --- | --- | --- |\n| 1 | Late data | open |\n",
        "## Open decisions\n\n| # | Decision | Blocks step | Status |\n"
        "| --- | --- | --- | --- |\n| 1 | Which baseline | 2 | open |\n",
    ],
    ids=["risks", "open-decisions"],
)
def test_report_accepts_a_numbered_table_that_is_not_a_table_of_steps(
    repo: Path, table: str
) -> None:
    """Only a table with the columns of a step is a table of steps (N4)."""
    rows, checked = plan_rows_and_check(repo, steps_plan(STEPS_HEAD + LOAD_ROW, "\n" + table))
    assert rows == [1]
    assert checked.returncode == 0, checked.stdout


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("hidden", "line"),
    [
        ("<!--\n" + SCORE_ROW + "-->\n", 17),
        ("```\n" + SCORE_ROW + "```\n", 17),
        ("\n> " + SCORE_ROW, 17),
    ],
    ids=["comment", "code-fence", "quoted"],
)
def test_report_names_each_numbered_line_of_steps_that_it_does_not_count(
    repo: Path, hidden: str, line: int
) -> None:
    """The report counts every line of Steps that looks like a row, read without masking."""
    rows, checked = plan_rows_and_check(repo, steps_plan(STEPS_HEAD + LOAD_ROW + hidden))
    assert rows == [1]
    assert checked.returncode == 1
    assert f"line {line} looks like a row of Steps, and the report does not count it" in (
        checked.stdout
    )


def test_research_map_counts_the_rows_it_shows(repo: Path) -> None:
    """The count of the plan's rows is never smaller than the rows the map shows (N5)."""
    (repo / "docs" / "plan" / "PLAN.md").write_text(
        steps_plan(STEPS_HEAD + LOAD_ROW + NOTES + SCORE_ROW)
    )
    assert tool("notebook.py", repo, "build").returncode == 0
    page = (repo / "docs" / "notebook" / "index.html").read_text()
    assert "The plan has 2 rows, and the map shows 2 of them" in page


def test_research_map_says_why_a_record_of_a_readable_row_has_no_node(repo: Path) -> None:
    """A row that the pages cannot show for a missing column is not called unreadable (N6)."""
    head = "| # | Step | Tier | Status |\n| --- | --- | --- | --- |\n"
    (repo / "docs" / "plan" / "PLAN.md").write_text(
        steps_plan(head + "| 1 | Load | standard | open |\n")
    )
    (repo / "docs" / "plan" / "steps").mkdir()
    put_record(repo, "01-loader.md", ACCEPTED_RECORD)
    checked = tool("notebook.py", repo, "check")
    assert "cannot be read" not in checked.stderr
    assert "01-loader.md belongs to row 1, which the pages cannot show" in checked.stderr


def test_research_map_names_an_empty_steps_table(repo: Path) -> None:
    """With no row and no record, the empty table is still named."""
    (repo / "docs" / "plan" / "PLAN.md").write_text(steps_plan(STEPS_HEAD))
    checked = tool("notebook.py", repo, "check")
    assert checked.returncode == 1
    assert "'## Steps' holds no row" in checked.stderr


def test_report_refuses_a_status_outside_the_four(repo: Path) -> None:
    """A status the report cannot read would decide in silence whether the row ran."""
    rows, checked = plan_rows_and_check(
        repo, steps_plan(STEPS_HEAD + LOAD_ROW.replace("| open |", "| done |"))
    )
    assert rows == [1]
    assert checked.returncode == 1 and "the status 'done'" in checked.stdout


# -- the plan map in plain words: the At a glance section ------------------------------------


def _panels(page: Path) -> dict[str, Any]:
    data = re.search(r'<script id="data"[^>]*>(.*?)</script>', page.read_text(), re.S)
    assert data, "the page holds no panel data"
    return dict(json.loads(data[1]))


def _node_text(page: Path) -> str:
    return " ".join(re.findall(r"<tspan[^>]*>([^<]*)</tspan>", page.read_text()))


def test_plan_map_draws_every_node_from_the_plain_lines(repo: Path) -> None:
    page = plan_map_repo(repo)
    assert tool("plan_map.py", repo, "build").returncode == 0
    text = page.read_text()
    assert "<strong>TL;DR.</strong> We read one file, rank two inputs" in text
    nodes = _node_text(page)
    assert "Read one input file" in nodes and "Step 1 · " in nodes
    # The technical sentence of the plan row and its command stay off the nodes.
    assert "The loader reads one file" not in nodes and "pytest" not in nodes
    row3 = _panels(page)["row-3"]
    assert row3["title"] == "Step 3: Test the method against the baseline"
    shown = dict(row3["sections"])
    assert shown["Why it is needed"] == "This is the question"
    assert shown["How it helps the goal"] == "It answers the goal"
    assert shown["Waits for"] == [
        "Step 1: Read one input file (closed)",
        "Step 2: Rank two inputs (open)",
    ]
    folded = dict(row3["details"])
    assert folded["Done when"] == "`pytest` passes"
    assert folded["The plan row"] == "The method beats the baseline"
    assert "Details for the agent" in text


def test_plan_map_titles_an_optional_step_as_optional(repo: Path) -> None:
    plan = OVERVIEW_PLAN.replace(
        "| It answers the goal | needed |", "| It answers the goal | optional |"
    )
    page = plan_map_repo(repo, plan)
    assert tool("plan_map.py", repo, "build").returncode == 0
    assert "Optional: Test the method against the baseline" in _node_text(page)
    assert _panels(page)["row-3"]["title"].startswith("Step 3: Optional: ")


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ("## At a glance", "## Gist", "no '## At a glance' section"),
        ("TL;DR: We read", "We read", "no line that starts with 'TL;DR'"),
        ("| 3 | Test the method", "| 9 | Test the method", "row 9, which Steps does not have"),
        ("| 2 | Rank two inputs |", "| 1 | Rank two inputs |", "two lines for row 1"),
        ("| It answers the goal | needed |", "| It answers the goal | maybe |",
         "must be 'needed' or 'optional'"),
        ("| It shows the scoring works |", "|  |", "'why it is needed' empty"),
        ("| Read one input file |", "| Run `load.py` on one file |", "code or a file path"),
        ("| Read one input file |", "| Read docs/data/input.csv |", "code or a file path"),
    ],
)  # fmt: skip
def test_plan_map_refuses_plain_lines_that_the_reader_cannot_use(
    repo: Path, old: str, new: str, reason: str
) -> None:
    assert old in OVERVIEW_PLAN
    page = plan_map_repo(repo, OVERVIEW_PLAN.replace(old, new, 1))
    built = tool("plan_map.py", repo, "build")
    assert built.returncode == 1 and reason in built.stderr, built.stderr
    assert not page.exists()


@pytest.mark.parametrize(
    ("old", "new", "rule", "shown"),
    [
        ("| Read one input file |", "| Leverage one input file |", "a gesture instead of a claim",
         "Leverage one input file"),
        ("TL;DR: We read", "TL;DR: In today's fast-paced world we read",
         "padding that delays the point", "fast-paced world we read"),
    ],
)  # fmt: skip
def test_plan_map_builds_with_an_unslop_error_and_prints_it_as_a_note(
    repo: Path, old: str, new: str, rule: str, shown: str
) -> None:
    """The unslop check is a writing guideline, so its finding never stops the map."""
    assert old in OVERVIEW_PLAN
    page = plan_map_repo(repo, OVERVIEW_PLAN.replace(old, new, 1))
    checked = tool("plan_map.py", repo, "check")
    assert checked.returncode == 0, checked.stderr
    assert "NOTE docs/plan/PLAN.md" in checked.stdout and rule in checked.stdout
    built = tool("plan_map.py", repo, "build")
    assert built.returncode == 0, built.stderr
    assert rule in built.stdout and "every row is on the map" in built.stdout
    assert shown in page.read_text()


def test_plan_map_refuses_a_row_with_no_plain_line(repo: Path) -> None:
    plan = OVERVIEW_PLAN.replace("| 3 | Test the method against the baseline |", "| x |", 1)
    plan = re.sub(r"\| x \|[^\n]*\n", "", plan)
    plan_map_repo(repo, plan)
    checked = tool("plan_map.py", repo, "check")
    assert checked.returncode == 1
    assert "row 3 has no line in '## At a glance'" in checked.stderr


# -- tools/local_ci.py: the CI steps on this machine, for a project without a remote ------

LOCAL_WORKFLOW = """\
name: CI
on:
  pull_request:
  push:
    branches: [main]
jobs:
  checks:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      # A comment: with a colon.
      - name: The value is right
        run: grep -q "a: 1" docs/plan/frozen/x.yaml
      - name: Only for a pull request
        if: github.event_name == 'pull_request'
        run: exit 9 # ${{ github.base_ref }}
      - name: Two lines
        if: github.event_name != 'pull_request'
        run: |
          test ! -e untracked.txt
          echo "seen: $CI"
"""


def local_workflow(repo: Path, text: str = LOCAL_WORKFLOW) -> None:
    path = repo / ".github" / "workflows" / "ci.yml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    git(repo, "add", ".github")
    git(repo, "commit", "-qm", "ci")


def test_local_ci_passes_and_then_fails_on_a_broken_commit(repo: Path) -> None:
    local_workflow(repo)
    (repo / "untracked.txt").write_text("not part of the commit\n")
    done = tool("local_ci.py", repo)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "seen: true" in done.stdout and ": passed" in done.stdout
    assert "1 change(s) are not committed" in done.stdout
    assert "Only for a pull request" not in done.stdout

    (repo / "docs" / "plan" / "frozen" / "x.yaml").write_text("a: 2\n")
    assert tool("local_ci.py", repo).returncode == 0  # the break is not committed yet
    git(repo, "commit", "-qam", "break one thing")
    done = tool("local_ci.py", repo)
    assert done.returncode == 1
    assert "FAILED at 'The value is right', exit code 1" in done.stdout
    assert "Two lines" not in done.stdout


def test_local_ci_lists_what_it_does_not_run(repo: Path) -> None:
    local_workflow(repo)
    done = tool("local_ci.py", repo, "--list")
    assert done.returncode == 0
    assert "not run  actions/checkout@v4 (it sets up the CI machine)" in done.stdout
    assert "not run  Only for a pull request (only a pull request has it)" in done.stdout
    assert "run      Two lines" in done.stdout


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ("!= 'pull_request'", "== 'schedule'", "is not known"),
        ("grep -q", "echo ${{ secrets.X }}; grep -q", "a value that only CI has"),
        (
            "        run: grep",
            "        continue-on-error: true\n        run: grep",
            "is not applied",
        ),
        ("    runs-on:", "    env:\n      A: b\n    runs-on:", "'env' is not applied"),
        ("        run: |\n", "        run: >\n", "a folded command is not read"),
        ("    steps:", "    stages:", "no step to run"),
    ],
)
def test_local_ci_refuses_a_workflow_that_it_cannot_run_as_ci_would(
    repo: Path, old: str, new: str, reason: str
) -> None:
    assert old in LOCAL_WORKFLOW
    local_workflow(repo, LOCAL_WORKFLOW.replace(old, new))
    done = tool("local_ci.py", repo)
    assert done.returncode == 2 and reason in done.stderr, done.stdout + done.stderr


@pytest.mark.adversarial
def test_local_ci_refuses_a_missing_or_empty_workflow(repo: Path) -> None:
    done = tool("local_ci.py", repo)
    assert done.returncode == 2 and "it cannot be read" in done.stderr
    local_workflow(repo, "name: CI\n")
    done = tool("local_ci.py", repo)
    assert done.returncode == 2 and "no step to run" in done.stderr


# -- tools/outer_folder.py: a session that is opened in the folder around the project -----


def outer_project(outer: Path, name: str = "project") -> Path:
    """Make a project with the skills, the hooks and the tools of this repository."""
    project = outer / name
    for folder in (".claude", "tools"):
        shutil.copytree(ROOT / folder, project / folder, ignore=shutil.ignore_patterns("*cache*"))
    (project / "docs" / "plan").mkdir(parents=True)
    (project / "docs" / "plan" / "PLAN.md").write_text("# Global plan\n\nStatus: draft\n")
    (project / "src" / "pkg").mkdir(parents=True)
    git(project, "init", "-q")
    return project


def outer_tool(project: Path, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PYTHON, str(project / "tools" / "outer_folder.py"), *args],
        cwd=project.parent,
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        check=False,
    )


def outer_denies(outer: Path, tool_name: str, **tool_input: str) -> bool:
    """Run the PreToolUse hooks of the outer settings as Claude Code runs them."""
    settings = json.loads((outer / ".claude" / "settings.json").read_text())
    event = {"tool_name": tool_name, "tool_input": tool_input, "cwd": str(outer)}
    denied = False
    for group in settings["hooks"]["PreToolUse"]:
        if tool_name not in group["matcher"].split("|"):
            continue
        for hook in group["hooks"]:
            assert "args" not in hook
            done = subprocess.run(
                ["sh", "-c", hook["command"]],
                input=json.dumps(event),
                cwd=outer,
                env={**os.environ, "CLAUDE_PROJECT_DIR": str(outer)},
                capture_output=True,
                text=True,
                check=False,
            )
            failed = done.returncode not in (0, 2) and hook.get("onFailure") == "block"
            denied |= failed or done.returncode == 2
            denied |= '"permissionDecision": "deny"' in done.stdout
    return denied


def test_the_outer_folder_gets_guards_that_protect_only_the_project(tmp_path: Path) -> None:
    project = outer_project(tmp_path, "my project")
    assert outer_tool(project, "check").returncode == 1
    done = outer_tool(project, "install")
    assert done.returncode == 0, done.stdout
    assert outer_tool(project, "check").returncode == 0
    assert "wrote" not in outer_tool(project, "install").stdout

    code = {"file_path": "my project/src/pkg/a.py", "content": "X = 1\n"}
    assert outer_denies(tmp_path, "Write", **code)
    assert outer_denies(tmp_path, "Write", file_path=str(project / "src/pkg/a.py"), content="X")
    approve = 'cd "my project" && python3 tools/step_record.py approve 1 --by A'
    assert outer_denies(tmp_path, "Bash", command=approve)
    assert not outer_denies(tmp_path, "Write", file_path="private/src/a.py", content="X = 1\n")
    assert not outer_denies(tmp_path, "Write", file_path="my project/docs/a.md", content="a\n")
    shutil.rmtree(project)
    assert not outer_denies(tmp_path, "Write", file_path="private/a.py", content="X = 1\n")


def blocking_hooks(settings: Path) -> int:
    """Count the hooks of a settings file that block the call when they fail."""
    hooks = json.loads(settings.read_text())["hooks"]
    return sum(
        hook.get("onFailure") == "block"
        for groups in hooks.values()
        for group in groups
        for hook in group["hooks"]
    )


@pytest.mark.adversarial
def test_the_guards_of_the_outer_folder_block_when_they_cannot_run(tmp_path: Path) -> None:
    """A guard that did not run has not shown that the call is safe (4.6)."""
    project = outer_project(tmp_path)
    assert outer_tool(project, "install").returncode == 0
    wanted = blocking_hooks(project / ".claude" / "settings.json")
    assert blocking_hooks(tmp_path / ".claude" / "settings.json") == wanted > 0

    harmless = {"file_path": "project/notes.txt", "content": "x\n"}
    assert not outer_denies(tmp_path, "Write", **harmless)
    with (project / ".claude" / "hooks" / "_common.py").open("a") as broken:
        broken.write("\nimport a_module_that_does_not_exist\n")
    assert outer_denies(tmp_path, "Write", **harmless)


def test_a_starter_names_the_skill_of_the_project_and_copies_nothing(tmp_path: Path) -> None:
    project = outer_project(tmp_path)
    assert outer_tool(project, "install").returncode == 0
    skills = tmp_path / ".claude" / "skills"
    assert {p.name for p in skills.iterdir()} == {"onboard", "plan-project", "work", "notebook"}
    for folder in skills.iterdir():
        text = (folder / "SKILL.md").read_text()
        assert text.startswith(f"---\nname: {folder.name}\ndescription: ")
        assert f"PROJECT/.claude/skills/{folder.name}/SKILL.md" in text
        assert len(text.splitlines()) < 50
    listed = json.loads((tmp_path / ".claude" / "research-projects.json").read_text())
    assert list(listed["projects"]) == ["project"]


def test_the_settings_of_the_user_are_kept_and_come_back(tmp_path: Path) -> None:
    own = {
        "model": "x",
        "permissions": {"allow": ["Read"], "deny": ["Bash(git add -A*)", "Bash(rm *)"]},
        "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo mine"}]}]},
    }
    path = tmp_path / ".claude" / "settings.json"
    path.parent.mkdir()
    path.write_text(json.dumps(own))
    first, second = outer_project(tmp_path, "a"), outer_project(tmp_path, "b")
    for project in (first, second, first):
        assert outer_tool(project, "install").returncode == 0
    for project in (first, second):
        assert outer_tool(project, "check").returncode == 0, outer_tool(project, "check").stdout
    both = json.loads(path.read_text())
    assert both["model"] == "x" and both["permissions"]["allow"] == ["Read"]
    assert both["permissions"]["deny"].count("Bash(git add -A*)") == 1
    assert {"Read(./a/.env)", "Read(./b/.env)"} <= set(both["permissions"]["deny"])
    assert both["hooks"]["Stop"][0] == own["hooks"]["Stop"][0]  # type: ignore[index]

    assert outer_tool(first, "remove").returncode == 0
    assert outer_tool(second, "check").returncode == 0
    assert "/a/" not in path.read_text() and "./a/" not in path.read_text()
    assert outer_tool(second, "remove").returncode == 0
    assert json.loads(path.read_text()) == own
    assert not (tmp_path / ".claude" / "research-projects.json").exists()
    assert not list((tmp_path / ".claude" / "skills").iterdir())


@pytest.mark.adversarial
def test_the_outer_folder_is_left_alone_when_it_cannot_be_set_up(tmp_path: Path) -> None:
    project = outer_project(tmp_path)

    def refused(reason: str, *args: str, **env: str) -> None:
        before = {p: p.read_bytes() for p in (tmp_path / ".claude").rglob("*") if p.is_file()}
        done = outer_tool(project, "install", *args, **env)
        assert done.returncode == 1 and reason in done.stdout, done.stdout
        after = {p: p.read_bytes() for p in (tmp_path / ".claude").rglob("*") if p.is_file()}
        assert before == after

    refused("your home folder", HOME=str(tmp_path))
    refused("does not hold the project", "--outer", str(project / "docs"))
    mine = tmp_path / ".claude" / "skills" / "work" / "SKILL.md"
    mine.parent.mkdir(parents=True)
    mine.write_text("my own skill\n")
    refused("a skill of your own")
    mine.unlink()
    settings = tmp_path / ".claude" / "settings.json"
    for text, reason in (
        ("{ // a comment\n}", "cannot be read"),
        ("[]", "does not hold a JSON object"),
        ('{"hooks": []}', "is not an object"),
    ):
        settings.write_text(text)
        refused(reason)
    settings.unlink()
    odd = outer_project(tmp_path, "it$(x)")
    done = outer_tool(odd, "install")
    assert done.returncode == 1 and "a character that a command cannot carry" in done.stdout
    shutil.rmtree(project / ".git")
    (project / ".git").write_text("gitdir: elsewhere\n")
    refused("a linked worktree")


def test_each_agent_of_the_project_is_a_subagent_type_in_the_outer_folder(tmp_path: Path) -> None:
    project = outer_project(tmp_path)
    assert outer_tool(project, "install").returncode == 0
    agents = tmp_path / ".claude" / "agents"
    own = sorted(p.stem for p in (project / ".claude" / "agents").glob("*.md"))
    assert sorted(p.stem for p in agents.glob("*.md")) == own
    for name in own:
        source = (project / ".claude" / "agents" / f"{name}.md").read_text()
        pointer = (agents / f"{name}.md").read_text()
        assert pointer.startswith(f"---\nname: {name}\ndescription: ")
        fields = [
            re.findall(r"^(?:description|tools|background): .+$", text, flags=re.MULTILINE)
            for text in (source, pointer)
        ]
        assert fields[0] == fields[1] and fields[0][0].startswith("description: ")
        assert f"PROJECT/.claude/agents/{name}.md" in pointer
        assert len(pointer.splitlines()) < 30
    assert outer_tool(project, "check").returncode == 0

    (agents / "roadmap-critic.md").write_text("changed\n")
    assert outer_tool(project, "check").returncode == 1
    assert outer_tool(project, "install").returncode == 1
    (agents / "roadmap-critic.md").unlink()
    assert outer_tool(project, "install").returncode == 0
    assert outer_tool(project, "remove").returncode == 0
    assert not list(agents.glob("*.md"))


@pytest.mark.adversarial
def test_an_agent_of_the_user_in_the_outer_folder_is_left_alone(tmp_path: Path) -> None:
    project = outer_project(tmp_path)
    mine = tmp_path / ".claude" / "agents" / "plan-critic.md"
    mine.parent.mkdir(parents=True)
    mine.write_text("---\nname: plan-critic\ndescription: mine\ntools: Read\n---\nMine.\n")
    done = outer_tool(project, "install")
    assert done.returncode == 1 and "an agent of your own" in done.stdout, done.stdout
    assert not (tmp_path / ".claude" / "settings.json").exists()
    assert mine.read_text().endswith("Mine.\n")
    other = tmp_path / ".claude" / "agents" / "my-helper.md"
    other.write_text("---\nname: my-helper\ndescription: mine\ntools: Read\n---\n")
    mine.unlink()
    assert outer_tool(project, "install").returncode == 0
    assert outer_tool(project, "remove").returncode == 0
    assert other.is_file()


def test_a_tool_finds_its_project_from_any_folder(tmp_path: Path) -> None:
    project = outer_project(tmp_path)
    (project / "memory").mkdir()
    for name, args, written in (
        (
            "runs.py",
            ["plan", "Rank", "--step", "1", "--where", "here", "--cost", "1 minute"],
            "memory/runs.jsonl",
        ),
        (
            "feedback.py",
            ["add", "Short", "--topic", "length", "--quote", "short"],
            "memory/feedback.jsonl",
        ),
    ):
        done = subprocess.run(
            [PYTHON, str(project / "tools" / name), *args],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, done.stdout + done.stderr
        assert (project / written).is_file()
    assert {p.name for p in tmp_path.iterdir()} == {"project"}


# -- the plan map as a tree: folding, counts by state, dead ends and restarts ----------------


def sized_plan(rows: int) -> str:
    """Return a plan of *rows* open rows in two parts, each with a plain line."""
    glance = "".join(
        f"| {n} | Do part {n} of the work | It is on the path | It helps | needed |\n"
        for n in range(1, rows + 1)
    )
    steps = "".join(
        f"| {n} | Step {n} runs | `pytest` passes | standard | unit | none | open | — | — |\n"
        for n in range(1, rows + 1)
    )
    half = rows // 2
    return (
        "# Global plan\n\nStatus: draft\nApproved by: —\n\n## At a glance\n\n"
        "TL;DR: We do the work in two parts.\n\n"
        "| Row | In plain words | Why it is needed | How it helps | Needed or optional |\n"
        f"| --- | --- | --- | --- | --- |\n{glance}\n## Overview\n\n"
        "| Part | What it settles | Rows |\n| --- | --- | --- |\n"
        f"| First | The first half | 1-{half} |\n| Second | The second half | {half + 1}-{rows} |\n"
        "\n## Steps\n\n"
        "| # | Step | Done when | Tier | Tests | Resource | Status | Branch / PR | Blocked by |\n"
        f"| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n{steps}"
    )


def part_node(page: str, part: int) -> str:
    """Return the SVG of one part node of the plan page."""
    found = re.search(rf'<g class="node part s-part" data-id="part-{part}".*?</g></g>', page)
    assert found, f"part {part} has no node"
    return found.group(0)


@pytest.mark.parametrize(("rows", "folded"), [(plan_map.FOLD_ABOVE, "0"), (13, "1"), (40, "1")])
def test_plan_map_folds_a_large_plan_and_keeps_every_row(
    repo: Path, rows: int, folded: str
) -> None:
    """Above the threshold the parts start folded, and every row is still on the page."""
    assert plan_map.FOLD_ABOVE == 12
    page = plan_map_repo(repo, sized_plan(rows))
    built = tool("plan_map.py", repo, "build")
    assert built.returncode == 0, built.stderr
    text = page.read_text()
    assert f'data-fold="{folded}"' in text
    assert len(set(re.findall(r'data-id="row-(\d+)"', text))) == rows
    assert set(_panels(page)) >= {f"row-{n}" for n in range(1, rows + 1)}
    for n in range(1, rows + 1):
        part = 1 if n <= rows // 2 else 2
        assert re.search(rf'data-id="row-{n}" data-part="part-{part}"', text)
    note = "so each part starts folded" if folded == "1" else "Click a part to fold"
    assert note in text
    assert 'id="unfold"' in text and 'id="fold"' in text


def test_plan_map_counts_the_steps_of_each_part_by_state(repo: Path) -> None:
    plan = OVERVIEW_PLAN.replace("| none | open | — | 1 |", "| none | dropped | — | 1 |")
    page = plan_map_repo(repo, plan)
    (repo / "docs" / "plan" / "steps").mkdir()
    accepted = LOCKED_RECORD.replace("Plan reviewed by: —", "Plan reviewed by: t 2026-12-02")
    put_record(repo, "01-loader.md", accepted)
    assert tool("plan_map.py", repo, "build").returncode == 0
    text = page.read_text()
    first, second = part_node(text, 1), part_node(text, 2)
    assert "2 steps: 1 finished, 1 dropped" in first
    assert "<title>1 finished</title>" in first and "<title>1 dropped</title>" in first
    assert 'class="n">2</tspan>' in first
    assert "1 steps: 1 open" in second and "<title>1 open</title>" in second
    assert dict(_panels(page)["part-1"]["sections"])["Steps by state"] == "1 finished, 1 dropped"


@pytest.mark.adversarial
def test_plan_map_refuses_a_count_that_leaves_out_a_row(repo: Path) -> None:
    """The counts of a part are checked: a state that no group holds stops the page."""
    plan_map_repo(repo)
    overview = plan_map.PlanOverview(repo)
    mind_map = plan_map.MindMap(overview)
    overview.rows[1].status = "finished somehow"
    with pytest.raises(plan_map.PlanMapError, match="which no count holds"):
        mind_map.tally(overview.parts[0])


@pytest.mark.parametrize(
    ("analysis", "amendment", "state", "said"),
    [
        ("Reaches the end goal: no, because it cannot read the format", "", "deadend", "No."),
        ("Reaches the end goal: yes", "", "contradicted", "Yes"),
        ("", "", "contradicted", "Not re-evaluated"),
        (
            "Reaches the end goal: yes",
            "- 2026-12-05: Reaches the end goal: no, row 3 failed",
            "deadend",
            "No.",
        ),
        (
            "Reaches the end goal: no",
            "- 2026-12-06: Reaches the end goal: yes, row 4 routes round it",
            "contradicted",
            "Yes",
        ),
        ("<!-- Reaches the end goal: no -->", "", "contradicted", "Not re-evaluated"),
    ],
)
def test_plan_map_colors_a_dead_end_from_the_accepted_record(
    repo: Path, analysis: str, amendment: str, state: str, said: str
) -> None:
    page = plan_map_repo(repo)
    (repo / "docs" / "plan" / "steps").mkdir()
    record = LOCKED_RECORD.replace("Verdict: confirmed", f"Verdict: contradicted\n\n{analysis}")
    path = put_record(repo, "01-loader.md", record)
    assert tool("plan_map.py", repo, "build").returncode == 0
    # Until a person accepts the record, the row waits on the user, dead end or not.
    assert node_state(page.read_text(), 1) == "awaiting"

    accepted = record.replace("Plan reviewed by: —", "Plan reviewed by: t 2026-12-02")
    put_record(repo, path.name, accepted + amendment + "\n")
    assert tool("plan_map.py", repo, "build").returncode == 0
    if "Reaches the end goal: yes" in amendment:
        # An entry under Amendments is text that anybody can write, so it reopens no dead end
        # until the user signs that the branch leads to the end goal again (route 5).
        assert node_state(page.read_text(), 1) == "deadend"
        reason = ("--reason", "Row 4 routes round it")
        signed = tool("approve.py", repo, "--by", USER, "reaches", "1", *reason)
        assert signed.returncode == 0, signed.stdout
        assert tool("plan_map.py", repo, "build").returncode == 0
    text = page.read_text()
    assert node_state(text, 1) == state
    assert ('class="stop"' in text) is (state == "deadend")
    assert ("· dead end" in text) is (state == "deadend")
    assert dict(_panels(page)["row-1"]["sections"])["Reaches the end goal"].startswith(said)
    assert "dead end: finished, and cannot reach the end goal" in text

    assert tool("notebook.py", repo, "build").returncode == 0
    research = (repo / "docs" / "notebook" / "index.html").read_text()
    found = re.search(r'<g class="node step s-([a-z]+)" data-id="step-1"', research)
    assert found and found.group(1) == state


def test_plan_map_names_a_step_that_waits_for_a_dead_end(repo: Path) -> None:
    page = plan_map_repo(repo)
    (repo / "docs" / "plan" / "steps").mkdir()
    dead = LOCKED_RECORD.replace(
        "Verdict: confirmed", "Verdict: contradicted\n\nReaches the end goal: no"
    ).replace("Plan reviewed by: —", "Plan reviewed by: t 2026-12-02")
    put_record(repo, "01-loader.md", dead)
    assert tool("plan_map.py", repo, "build").returncode == 0
    text = page.read_text()
    assert "Step 2 waits for step 1, which is a dead end." in text
    assert "Step 3 waits for step 1, which is a dead end." in text
    assert 'class="edge ends" data-from="part-1" data-to="row-1"' in text


def test_plan_map_says_which_finished_steps_are_not_re_evaluated(repo: Path) -> None:
    page = plan_map_repo(repo)
    (repo / "docs" / "plan" / "steps").mkdir()
    accepted = LOCKED_RECORD.replace("Plan reviewed by: —", "Plan reviewed by: t 2026-12-02")
    put_record(repo, "01-loader.md", accepted)
    assert tool("plan_map.py", repo, "build").returncode == 0
    assert "1 finished step(s) (1) do not yet say whether they still lead" in page.read_text()

    said = accepted.replace("Verdict: confirmed", "Verdict: confirmed\n\nReaches the end goal: yes")
    put_record(repo, "01-loader.md", said)
    assert tool("plan_map.py", repo, "build").returncode == 0
    assert "do not yet say whether" not in page.read_text()


RESTART_ROW = (
    "| 4 | Restarts row 1: the loader reads the new format | `pytest` passes | standard | unit "
    "| none | open | — | — |"
)
RESTART_GLANCE = (
    "| 4 | Read the input in its new format | The scope changed | Later steps use it | needed |"
)


def restart_plan(row: str = RESTART_ROW) -> str:
    """Return the overview plan with a fourth row that restarts another."""
    return (
        OVERVIEW_PLAN.replace("| 3 | Test the method", f"{RESTART_GLANCE}\n| 3 | Test the method")
        .replace("ledger row | 1, 2 |", "ledger row | 1, 2, 4 |")
        .replace("| 1, 2 |\n\n## Open", f"| 1, 2 |\n{row}\n\n## Open")
    )


def test_plan_map_links_a_restart_row_to_the_step_it_restarts(repo: Path) -> None:
    page = plan_map_repo(repo, restart_plan())
    built = tool("plan_map.py", repo, "build")
    assert built.returncode == 0, built.stderr
    panels = _panels(page)
    assert dict(panels["row-4"]["sections"])["Restarts"] == ["Step 1: Read one input file (closed)"]
    assert dict(panels["row-1"]["sections"])["Restarted as"] == [
        "Step 4: Read the input in its new format (open)"
    ]
    assert page.read_text().count('class="mark"') == 2


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ("Restarts row 1:", "Restarts row 2:", "restarts row 2, which is open"),
        ("Restarts row 1:", "Restarts row 9:", "restarts row 9, which Steps does not have"),
        ("Restarts row 1:", "Restarts row 4:", "restarts itself"),
    ],
)
def test_plan_map_refuses_a_restart_it_cannot_place(
    repo: Path, old: str, new: str, reason: str
) -> None:
    page = plan_map_repo(repo, restart_plan(RESTART_ROW.replace(old, new)))
    checked = tool("plan_map.py", repo, "check")
    assert checked.returncode == 1 and reason in checked.stderr
    assert tool("plan_map.py", repo, "build").returncode == 1
    assert not page.exists()


def test_step_record_format_asks_whether_the_step_reaches_the_end_goal(repo: Path) -> None:
    record = register(repo)
    assert "Reaches the end goal: —" in record.read_text()
    assert read_record(record).reaches_goal == ""
    assert tool("step_record.py", repo, "approve", "3", "--by", "A. Author").returncode == 0
    replace(
        record,
        "## Result\n",
        "## Result\n\n9 of 12 within 0.5 (runs/a.txt).\n\nReported values: none\n",
    )
    replace(record, "Verdict: —", "Verdict: contradicted")
    replace(record, "## Amendments", "| 4 | change | 9 of 12 |\n\n## Amendments")
    replace(
        record, "Reaches the end goal: —", "Reaches the end goal: no, because 9 of 12 is too few"
    )
    read = read_record(record)
    assert (read.reaches_goal, read.reaches_goal_reason) == ("no", "because 9 of 12 is too few")
    accepted = tool("step_record.py", repo, "accept", "3", "--by", "A. Author")
    assert accepted.returncode == 0 and "NOTE" not in accepted.stdout
    assert tool("step_record.py", repo, "check").returncode == 0


def test_step_record_accept_notes_a_record_that_does_not_say(repo: Path) -> None:
    record = register(repo)
    assert tool("step_record.py", repo, "approve", "3", "--by", "A. Author").returncode == 0
    replace(
        record,
        "## Result\n",
        "## Result\n\n9 of 12 within 0.5 (runs/a.txt).\n\nReported values: none\n",
    )
    replace(record, "Verdict: —", "Verdict: confirmed")
    replace(record, "## Amendments", "| 4 | keep | 9 of 12 |\n\n## Amendments")
    accepted = tool("step_record.py", repo, "accept", "3", "--by", "A. Author")
    assert accepted.returncode == 0
    assert "does not say whether its step still leads to the end goal" in accepted.stdout


# -- checks that cannot fail and first-push failures, found by adopting a real folder ---------


@pytest.mark.adversarial
def test_the_archive_check_is_not_verified_when_there_is_no_archive(repo: Path) -> None:
    """An absent archive is not a clean one, so the check says that it checked nothing.

    A new project has no archive and its own checks pass; a cleanup that archives files asks
    for one with ``--require``, and then the check cannot pass without it.
    """
    done = tool("archive.py", repo, "check")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "not-verified" in done.stdout and "docs/archive/" in done.stdout
    required = tool("archive.py", repo, "check", "--require")
    assert required.returncode == 2, required.stdout + required.stderr
    assert "not-verified" in required.stdout


SUBSET_TESTS = "import pytest\n\n\ndef test_a():\n    pass\n\n\ndef test_b():\n    pass\n"


def subset_run(tmp_path: Path, tests: str, workers: int = 0) -> str:
    """Run pytest on *tests* with the subset count of this project and the CI expression.

    With *workers* above zero the run is split over that many processes, as CI runs it.
    """
    (tmp_path / "conftest.py").write_text(
        f"import sys\nsys.path.insert(0, {str(ROOT / 'tests')!r})\n"
        "from subset_count import SubsetCount\n\n\n"
        "def pytest_configure(config):\n"
        "    config.addinivalue_line('markers', 'compute: x')\n"
        "    config.addinivalue_line('markers', 'local_data: x')\n"
        "    config.pluginmanager.register(SubsetCount(config), 'subset-count')\n"
    )
    (tmp_path / "test_x.py").write_text(tests)
    split = ["-n", str(workers)] if workers else []
    done = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "no:cacheprovider",
            "-m",
            "not compute and not local_data",
            *split,
            str(tmp_path),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout


@pytest.mark.adversarial
def test_the_ci_safe_subset_shows_both_counts(tmp_path: Path) -> None:
    """A subset that equals the whole suite says so, rather than passing unseen (4.6)."""
    out = subset_run(tmp_path, SUBSET_TESTS)
    assert "selected 2 of 2 collected tests" in out, out
    assert "the subset is the whole suite" in out
    marked = SUBSET_TESTS + "\n\n@pytest.mark.compute\ndef test_c():\n    pass\n"
    out = subset_run(tmp_path, marked)
    assert "selected 2 of 3 collected tests" in out, out
    assert "the subset is the whole suite" not in out


@pytest.mark.adversarial
def test_the_counts_of_the_subset_hold_when_workers_split_the_run(tmp_path: Path) -> None:
    """CI runs the suite with -n, where only the workers see the counts (5.2).

    The split needs pytest-xdist, which this project depends on. Without it pytest refuses
    the argument, and this test fails rather than passing unseen.
    """
    out = subset_run(tmp_path, SUBSET_TESTS, workers=2)
    assert "selected 2 of 2 collected tests" in out, out
    assert "the subset is the whole suite" in out
    marked = SUBSET_TESTS + "\n\n@pytest.mark.compute\ndef test_c():\n    pass\n"
    out = subset_run(tmp_path, marked, workers=2)
    assert "selected 2 of 3 collected tests" in out, out


def test_no_done_condition_of_adopt_is_a_chain_that_stops_at_the_first_failure() -> None:
    """Each command of a done-condition is run and reported on its own."""
    skill = (ROOT / ".claude" / "skills" / "adopt" / "SKILL.md").read_text()
    blocks = re.findall(r"```bash\n(.*?)```", skill, flags=re.S)
    assert blocks
    for block in blocks:
        assert not re.search(r"^\s*&&", block, flags=re.M), block
    rule = (ROOT / "docs" / "rules" / "change-scope.md").read_text()
    assert "`&&`" in rule
    assert '"python3 tools/archive.py check --require"' in skill, "row 0 needs an archive"


@pytest.mark.adversarial
def test_the_feedback_summary_drops_no_short_term_note(feedback_repo: Path) -> None:
    """Every short-term note is listed, the oldest included, so none is asked again (6.9)."""
    for number in range(1, 13):
        added = feedback(
            feedback_repo,
            "add",
            f"Preference {number}",
            "--topic",
            f"topic {number}",
            "--quote",
            "q",
        )
        assert added.returncode == 0, added.stderr
    summary = feedback(feedback_repo, "summary").stdout
    assert "12 short-term notes" in summary
    for number in range(1, 13):
        assert f"F{number} [topic {number}]" in summary, number


def attempt_parents(repo: Path, steps: dict[str, str]) -> tuple[dict[str, list[str]], str]:
    """Return the node that each attempt hangs under, and the map's problems."""
    (repo / "CLAUDE.md").write_text("## The end goal\n\n> The scorer ranks A above B.\n")
    (repo / "docs" / "plan" / "PLAN.md").write_text(MAP_PLAN)
    lines = [
        json.dumps({"id": key, "step": label, "goal": "g", "outcome": "failed"})
        for key, label in steps.items()
    ]
    (repo / "memory" / "attempts.jsonl").write_text("\n".join(lines) + "\n")
    built = notebook.ResearchMap(repo)
    parents = {n.id.removeprefix("attempt-"): n.after for n in built.nodes() if n.kind == "attempt"}
    return parents, "\n".join(built.problems)


@pytest.mark.adversarial
def test_an_attempt_is_placed_by_its_row_and_never_by_a_digit_inside_its_label(
    repo: Path,
) -> None:
    """A step label is read as a row or a step branch; any other label goes under the goal."""
    parents, problems = attempt_parents(
        repo,
        {
            "a1": "2",
            "a2": "row 2",
            "a3": "step/2-scorer",
            "a4": "stage-1 replay",
            "a5": "spike",
            "a6": "7",
        },
    )
    assert parents["a1"] == parents["a2"] == parents["a3"] == ["step-2"]
    assert parents["a4"] == parents["a5"] == parents["a6"] == ["goal"]
    assert "a4" in problems and "stage-1 replay" in problems
    assert "a6" in problems and "a5" not in problems


@pytest.mark.adversarial
def test_the_plan_map_draws_a_plan_with_a_notes_table_inside_steps(repo: Path) -> None:
    """A table with its own header under Steps is no row, for the page as for the report."""
    plan = steps_plan(STEPS_HEAD + LOAD_ROW + NOTES + SCORE_ROW)
    plan_map_repo(repo, plan)
    for name in ("plan_map.py", "report.py"):
        checked = tool(name, repo, "check")
        assert "cells and its header" not in checked.stdout + checked.stderr, name


@pytest.mark.adversarial
def test_memory_validate_has_nothing_to_compare_at_a_base_without_the_record(
    tmp_path: Path,
) -> None:
    """A first push adds the record, so its base has none; that is said, and is no failure."""
    git(tmp_path, "init", "-q")
    (tmp_path / "README.md").write_text("x\n")
    git(tmp_path, "add", "README.md")
    git(tmp_path, "commit", "-qm", "base")
    git(tmp_path, "tag", "base")
    (tmp_path / "memory").mkdir()
    (tmp_path / "memory" / "attempts.jsonl").write_text("")
    done = tool("memory.py", tmp_path, "validate", "--require-base", "--base", "base")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "nothing to compare" in done.stdout
    done = tool("memory.py", tmp_path, "validate", "--require-base", "--base", "origin/absent")
    assert done.returncode == 1 and "could not run" in done.stderr


def ci_step(name: str) -> str:
    """Return the shell script of the CI step called *name*."""
    workflow = ROOT / ".github" / "workflows" / "ci.yml"
    text = (workflow if workflow.is_file() else workflow.with_suffix(".yml.jinja")).read_text()
    found = re.search(
        rf"- name: {re.escape(name)}\n(?:\s+if: .*\n)?\s+run: (\|\n((?:\s{{10}}.*\n)+)|.*\n)", text
    )
    assert found, name
    return textwrap.dedent(found.group(2)) if found.group(2) else found.group(1)


@pytest.mark.adversarial
def test_ci_says_in_plain_words_that_the_lock_file_is_not_committed(tmp_path: Path) -> None:
    """An untracked uv.lock fails with the reason, before uv is asked to check it."""
    git(tmp_path, "init", "-q")
    (tmp_path / "uv.lock").write_text("version = 1\n")
    done = subprocess.run(
        ["bash", "-e", "-c", ci_step("Lock file is committed and current")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 1, done.stdout + done.stderr
    assert "uv.lock is not committed" in done.stdout + done.stderr


STEPS_WITH_KINDS = """\
## Steps

| # | Step | Done when | Kind | Tier | Tests | Resource | Status | Branch / PR | Blocked by |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | CI runs the subset | `python3 tools/local_ci.py` passes | setup | — | the workflow \
| none | open | — | — |
| 3 | The scorer reproduces table 2 | `pytest tests/test_scorer.py` passes | {kind} \
| standard | tests | 30 minutes | open | — | 1 |

"""
SETUP_RECORD = "docs/plan/steps/01-ci.md"
CI_OUTPUT = "## Result\n\n```\n$ python3 tools/local_ci.py\nall checks passed\n```\n"


def write_kinds_plan(repo: Path, kind: str = "reportable") -> Path:
    """Write an approved plan with a setup row 1 and a registered row 3 of *kind*."""
    return write_plan(repo, body=STEPS_WITH_KINDS.format(kind=kind) + PLAN_ROW)


def test_a_setup_row_gets_a_short_record_that_the_agent_closes_with_done(repo: Path) -> None:
    """A setup row is finished by its done-condition, not by a person (change-scope.md 3.2)."""
    write_kinds_plan(repo)
    made = tool("step_record.py", repo, "new", "1", "ci", "--from-plan")
    assert made.returncode == 0, made.stdout
    record = read_record(repo / SETUP_RECORD)
    assert (record.kind, record.state) == ("setup", "open")
    assert record.part("Done when") and "### Investigation" not in record.text
    assert tool("step_record.py", repo, "check").returncode == 0

    refused = tool("step_record.py", repo, "done", "1")
    assert refused.returncode == 1 and "no fenced code block" in refused.stdout
    assert tool("step_record.py", repo, "accept", "1", "--by", "A. Author").returncode == 1

    replace(repo / SETUP_RECORD, "## Result\n", CI_OUTPUT)
    assert tool("step_record.py", repo, "done", "1").returncode == 0
    assert read_record(repo / SETUP_RECORD).state == "closed"
    assert tool("step_record.py", repo, "check").returncode == 0
    assert tool("step_record.py", repo, "done", "1").returncode == 1


@pytest.mark.adversarial
def test_a_setup_record_marked_done_by_hand_without_output_fails_check(repo: Path) -> None:
    """The Done line means that the output is in the record; a bare line is refused."""
    write_kinds_plan(repo)
    assert tool("step_record.py", repo, "new", "1", "ci", "--from-plan").returncode == 0
    before = read_record(repo / SETUP_RECORD)
    replace(repo / SETUP_RECORD, "Done: —", "Done: 2026-12-21")
    after = read_record(repo / SETUP_RECORD)
    assert step_record.agent_change(before, after, repo) is not None
    failed = tool("step_record.py", repo, "check")
    assert failed.returncode == 1 and "holds no fenced code block" in failed.stderr


@pytest.mark.adversarial
def test_done_refuses_the_record_of_a_reportable_row(repo: Path) -> None:
    """Only a setup record is closed by the agent; any other is accepted by a person."""
    write_kinds_plan(repo)
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0
    replace(repo / RECORD, "## Result\n", CI_OUTPUT)
    refused = tool("step_record.py", repo, "done", "3")
    assert refused.returncode == 1 and "reportable row" in refused.stdout


@pytest.mark.adversarial
@pytest.mark.parametrize("lighter", ["exploratory", "setup"])
def test_the_kind_of_an_approved_record_cannot_be_lightened(repo: Path, lighter: str) -> None:
    """The approval locks the kind, so a row cannot move to a lighter process afterwards."""
    write_kinds_plan(repo)
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0
    assert "Kind: reportable" in (repo / RECORD).read_text()
    replace(repo / RECORD, "Kind: reportable", f"Kind: {lighter}")
    failed = tool("step_record.py", repo, "check")
    assert failed.returncode == 1 and "docs/plan/steps/03-scorer.md" in failed.stderr
    assert "registration differs" in failed.stderr or "does not hold" in failed.stderr


@pytest.mark.adversarial
def test_a_setup_record_breaks_when_its_plan_row_changes_and_not_its_status(repo: Path) -> None:
    """The lock covers the step, the done-condition, the kind and the budget of the row."""
    plan = write_kinds_plan(repo)
    assert tool("step_record.py", repo, "new", "1", "ci", "--from-plan").returncode == 0
    text = plan.read_text()
    plan.write_text(text.replace("| none | open | — | — |", "| none | closed | — | — |"))
    assert tool("step_record.py", repo, "check").returncode == 0
    text = plan.read_text()
    plan.write_text(text.replace("| none | closed | — | — |", "| 1 hour | closed | — | — |"))
    failed = tool("step_record.py", repo, "check")
    assert failed.returncode == 1 and "locked by row 1" in failed.stderr


def test_a_plan_without_the_kind_column_creates_the_record_it_always_did(repo: Path) -> None:
    """A plan written before kinds existed keeps the full process for every row."""
    write_plan(repo)
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0
    record = read_record(repo / RECORD)
    assert "Kind:" not in record.text and record.kind == "reportable"


@pytest.mark.adversarial
def test_a_kind_outside_the_three_is_a_problem_of_the_plan(repo: Path) -> None:
    """A cell such as `chore` states no process, so no page shows the row as settled."""
    import plan_steps

    write_kinds_plan(repo, kind="chore")
    table = plan_steps.StepsTable.load(repo)
    assert any("the kind 'chore'" in problem for problem in table.problems)
    assert 3 in table.faulty and table.rows[1].kind == "setup"


def test_the_report_lists_setup_rows_apart_from_the_results(repo: Path) -> None:
    """A setup row's output is no finding, and the report never counts it as one (5.11)."""
    write_kinds_plan(repo)
    assert tool("step_record.py", repo, "new", "1", "ci", "--from-plan").returncode == 0
    replace(repo / SETUP_RECORD, "## Result\n", CI_OUTPUT)
    assert tool("step_record.py", repo, "done", "1").returncode == 0
    text = report.RunReport(repo).render()
    assert "1 setup row(s)" in text and "1 of them are done: step 01" in text
    assert "The plan holds 1 result rows" in text and "### Step 01" not in text


# -- the importance of a row (change-scope.md 3.2) ------------------------------------------

IMPORTANCE_ROW = """\
## Steps

| # | Step | Done when | Kind | Importance | Resource | Status | Touches | Blocked by |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3 | The step runs | `pytest` passes | {kind} | {cell} | 30 minutes | open | {touches} | — |

"""


def write_importance_plan(
    repo: Path, cell: str, kind: str = "exploratory", touches: str = "`src/plots`"
) -> Path:
    """Write an approved plan whose registered row 3 states *cell* as its importance."""
    body = IMPORTANCE_ROW.format(cell=cell, kind=kind, touches=touches)
    return write_plan(repo, body=body + PLAN_ROW)


def steps_table(repo: Path) -> Any:
    """Return the Steps table as every tool reads it."""
    import plan_steps

    return plan_steps.StepsTable.load(repo)


@pytest.mark.parametrize(
    ("cell", "label"),
    [
        ("marginal", "marginal"),
        ("**Marginal**", "marginal"),
        ("important", "important"),
        ("important, load-bearing", "important, load-bearing"),
        ("load-bearing", "important, load-bearing"),
        ("—", "important"),
        ("", "important"),
        ("not-verified", "important"),
    ],
)
def test_a_row_states_its_importance_and_a_missing_one_is_important(
    repo: Path, cell: str, label: str
) -> None:
    """Each value is read, and a cell that states nothing gets the fuller process."""
    write_importance_plan(repo, cell)
    row = steps_table(repo).rows[3]
    assert (row.importance_label, row.importance_problem) == (label, "")
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0


@pytest.mark.adversarial
@pytest.mark.parametrize("cell", ["margnal", "not marginal", "marginal, important", "trivial"])
def test_an_unknown_importance_is_named_and_never_read_as_marginal(repo: Path, cell: str) -> None:
    """A word that nobody defined states no process, so the row waits for a correction."""
    write_importance_plan(repo, cell)
    table = steps_table(repo)
    assert table.rows[3].importance == "important" and table.rows[3].load_bearing
    assert any(f"the importance '{cell}'" in problem for problem in table.problems)
    assert 3 in table.faulty
    refused = tool("step_record.py", repo, "new", "3", "scorer", "--from-plan")
    assert refused.returncode == 1 and f"the importance '{cell}'" in refused.stdout


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("cell", "kind", "touches", "reason"),
    [
        ("marginal", "reportable", "`src/plots`", "it is a reportable row"),
        ("marginal", "", "`src/plots`", "it states no known kind"),
        ("marginal, load-bearing", "exploratory", "`src/plots`", "marked load-bearing"),
        ("marginal", "exploratory", "`src/plots`, `tools/verify.py`", "it changes tools"),
        ("marginal", "exploratory", "`docs`", "it changes docs"),
        ("marginal", "setup", "`.github`", "it changes .github"),
        ("marginal", "exploratory", "`.`", "it changes the whole repository"),
        ("marginal", "exploratory", "not-verified", "states no folder"),
        ("marginal", "exploratory", "`src/../tools`", "it changes tools"),
        ("marginal", "exploratory", "`src/a/../../.claude//hooks/`", "it changes .claude/hooks"),
        ("marginal", "exploratory", "`src/..`", "it changes the whole repository"),
        ("marginal", "exploratory", "`Tools`", "it changes tools"),
        ("marginal", "exploratory", "`src/../../project/tools`", "outside the repository"),
        ("marginal", "setup", "`src/a`, `/data/shared`", "outside the repository"),
        ("marginal", "setup", "`~/project`", "outside the repository"),
    ],
)
def test_a_reportable_row_and_a_load_bearing_change_refuse_marginal(
    repo: Path, cell: str, kind: str, touches: str, reason: str
) -> None:
    """Work that a reported number rests on is never the work that nobody reviews."""
    write_importance_plan(repo, cell, kind, touches)
    assert reason in steps_table(repo).rows[3].importance_problem
    refused = tool("step_record.py", repo, "new", "3", "scorer", "--from-plan")
    assert refused.returncode == 1 and reason in refused.stdout
    assert not (repo / RECORD).exists()
    write_importance_plan(repo, "important", kind, touches)
    assert steps_table(repo).rows[3].importance_problem == ""


def test_a_plan_with_a_tier_column_reads_as_important_and_keeps_its_hashes(repo: Path) -> None:
    """No old tier turns into marginal, and the lock is the hash of the row text alone."""
    head = IMPORTANCE_ROW.replace("Importance", "Tier")
    for tier, bearing in (("standard", False), ("trivial", False), ("load-bearing", True)):
        body = head.format(cell=tier, kind="exploratory", touches="`src/plots`")
        write_plan(repo, body=body + PLAN_ROW)
        row = steps_table(repo).rows[3]
        assert (row.importance, row.load_bearing) == ("important", bearing)
        assert row.importance_problem == ""
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0
    block = step_record.plan_row(repo, 3)
    assert block is not None
    assert read_record(repo / RECORD).plan_lock == (3, step_record.plan_hash(block))
    write_importance_plan(repo, "important, load-bearing")
    assert tool("step_record.py", repo, "check").returncode == 0


@pytest.mark.adversarial
@pytest.mark.parametrize("kind", ["exploratory", "setup"])
def test_a_row_cannot_be_made_marginal_after_its_record_was_locked(repo: Path, kind: str) -> None:
    """The approval locks the importance downwards; more process is always allowed."""
    write_importance_plan(repo, "important", kind)
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0
    assert tool("step_record.py", repo, "check").returncode == 0
    write_importance_plan(repo, "marginal", kind)
    failed = tool("step_record.py", repo, "check")
    assert failed.returncode == 1 and "locked by row 3" in failed.stderr

    (repo / RECORD).unlink()
    refused = tool("step_record.py", repo, "new", "3", "scorer", "--from-plan")
    assert refused.returncode == 1, "the user approved the row as important"
    assert tool("step_record.py", repo, "approve", "row", "--row", "3").returncode == 0
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0
    assert tool("step_record.py", repo, "check").returncode == 0
    write_importance_plan(repo, "important", kind)
    assert tool("step_record.py", repo, "check").returncode == 0


# -- parallel rows: readiness, the cap and the Touches column (sequencing.md 5.1, 5.8) ------

PARALLEL_STEPS = """\
## Steps

| # | Step | Done when | Kind | Tier | Tests | Resource | Status | Branch / PR | Touches \
| Blocked by |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | CI runs the subset | `python3 tools/local_ci.py` passes | setup | — | the workflow \
| none | open | — | `.github` | — |
| 3 | Method A is measured | `pytest` passes | exploratory | standard | tests | 30 minutes \
| open | — | `src/method_a` | 1 |
| 4 | Method B is measured | `pytest` passes | exploratory | standard | tests | 30 minutes \
| open | — | `src/method_b` | 1 |
| 5 | The two methods are compared | `pytest` passes | reportable | standard | tests \
| 30 minutes | open | — | `src/compare` | 3, 4 |
| 6 | Method A gets a second setting | `pytest` passes | exploratory | standard | tests \
| 30 minutes | open | — | `src/method_a/settings` | 1 |
| 7 | Method C is measured | `pytest` passes | exploratory | standard | tests | 30 minutes \
| open | — | `src/method_c` | 1 |

"""
PARALLEL_ROWS = PLAN_ROW + "".join(
    PLAN_ROW.split("## Registrations\n\n")[1].replace("### Row 3", f"### Row {n}")
    for n in (4, 5, 6, 7)
)
STEPS = Path("docs/plan/steps")


def write_parallel_plan(repo: Path, cap: int | None = 3) -> Path:
    """Write an approved plan whose rows state Touches, and the cap of rows in work."""
    line = f"Rows in work at once: {cap}\n" if cap else ""
    (repo / "docs" / "plan" / "README.md").write_text(f"# Plan\n\n## Budget\n\n{line}")
    return write_plan(repo, body=PARALLEL_STEPS + PARALLEL_ROWS)


def finish_setup(repo: Path) -> None:
    """Close the setup row 1, so that the rows that wait for it are ready."""
    assert tool("step_record.py", repo, "new", "1", "ci", "--from-plan").returncode == 0
    replace(repo / SETUP_RECORD, "## Result\n", CI_OUTPUT)
    assert tool("step_record.py", repo, "done", "1").returncode == 0


def start(repo: Path, number: int) -> subprocess.CompletedProcess[str]:
    """Start row *number* from the plan, as `/work` does."""
    return tool("step_record.py", repo, "new", str(number), f"row{number}", "--from-plan")


def conclude(repo: Path, number: int, verdict: str) -> None:
    """Write a result, a verdict and a consequence into the record of row *number*."""
    path = repo / STEPS / f"{number:02d}-row{number}.md"
    replace(path, "## Result\n", "## Result\n\n10 of 12 within 0.5.\n")
    replace(path, "Verdict: —", f"Verdict: {verdict}")
    replace(path, "## Consequence for the plan\n", "## Consequence for the plan\n\nNone.\n")
    assert read_record(path).state == "awaiting acceptance"


def ready_rows(repo: Path) -> list[int]:
    """Return the rows that the plan reader calls ready, with the records attached."""
    import plan_steps

    table = plan_steps.StepsTable.load(repo)
    table.attach(step_record.StepRecords(repo).all())
    return [row.number for row in table.ready_rows()]


def test_the_touches_cell_is_read_as_folders_and_folders_overlap_by_containment() -> None:
    """`src` and `src/a` overlap; `src/a` and `src/ab` do not; an empty cell overlaps all."""
    import plan_steps

    assert plan_steps.folders("`src/a`, ./src/b/") == ("src/a", "src/b")
    assert plan_steps.folders("`src/a/../b`, src//c, ./src/.., ../data") == (
        "src/b",
        "src/c",
        "",
        "../data",
    )
    assert plan_steps.shared_folders(plan_steps.folders("src/../lib"), ("lib/a",)) == ["lib"]
    assert plan_steps.folders("none") == ()
    assert plan_steps.folders("—") is None and plan_steps.folders("not-verified") is None
    assert plan_steps.shared_folders(("src",), ("src/a",)) == ["src"]
    assert plan_steps.shared_folders(("src/a",), ("src/ab",)) == []
    assert plan_steps.shared_folders((), ("src/a",)) == []
    assert plan_steps.shared_folders(None, ()) != []
    assert plan_steps.shared_folders(("",), ("data",)) == ["the whole repository"]


def test_a_row_is_ready_when_every_row_it_waits_for_is_settled(repo: Path) -> None:
    """Closed, done, or a confirmed result that waits for acceptance settles a row (5.8)."""
    write_parallel_plan(repo)
    assert ready_rows(repo) == [1]
    finish_setup(repo)
    assert ready_rows(repo) == [3, 4, 6, 7]
    assert start(repo, 3).returncode == 0
    assert start(repo, 4).returncode == 0
    assert ready_rows(repo) == [6, 7]
    conclude(repo, 3, "confirmed")
    conclude(repo, 4, "undecided")
    assert 5 not in ready_rows(repo)
    replace(repo / STEPS / "04-row4.md", "Verdict: undecided", "Verdict: confirmed")
    assert 5 in ready_rows(repo)


@pytest.mark.adversarial
def test_from_plan_refuses_a_row_that_is_not_ready(repo: Path) -> None:
    """A row whose blocker is not settled does not start, whatever the cap allows."""
    write_parallel_plan(repo)
    refused = start(repo, 3)
    assert refused.returncode == 1, refused.stdout
    assert "row 3 waits for row 1" in refused.stdout
    assert not (repo / STEPS / "03-row3.md").exists()


def test_two_ready_rows_whose_folders_differ_run_at_once(repo: Path) -> None:
    """Rows 3 and 4 change different folders, so both are in work and `check` passes."""
    write_parallel_plan(repo)
    finish_setup(repo)
    assert start(repo, 3).returncode == 0
    second = start(repo, 4)
    assert second.returncode == 0, second.stdout
    assert tool("step_record.py", repo, "check").returncode == 0
    status = tool("step_record.py", repo, "status").stdout
    assert "In work: 03-row3.md, 04-row4.md" in status


@pytest.mark.adversarial
def test_from_plan_refuses_a_row_whose_folders_overlap_a_row_in_work(repo: Path) -> None:
    """Row 6 changes a folder inside row 3's, so it waits while row 3 is in work."""
    write_parallel_plan(repo)
    finish_setup(repo)
    assert start(repo, 3).returncode == 0
    refused = start(repo, 6)
    assert refused.returncode == 1, refused.stdout
    assert "row 6 and row 3" in refused.stdout and "both change src/method_a" in refused.stdout
    listed = tool("step_record.py", repo, "ready").stdout
    assert "row 7 (src/method_c): may start now" in listed
    assert "row 6 (src/method_a/settings): waits:" in listed
    assert start(repo, 7).returncode == 0


@pytest.mark.adversarial
def test_from_plan_refuses_a_row_past_the_cap(repo: Path) -> None:
    """The cap of docs/plan/README.md bounds the rows in work; without the line it is one."""
    write_parallel_plan(repo, cap=2)
    finish_setup(repo)
    assert start(repo, 3).returncode == 0
    assert start(repo, 4).returncode == 0
    refused = start(repo, 7)
    assert refused.returncode == 1 and "allows 2 at once" in refused.stdout

    (repo / STEPS / "04-row4.md").unlink()
    (repo / "docs" / "plan" / "README.md").write_text("# Plan\n")
    alone = start(repo, 4)
    assert alone.returncode == 1 and "states no line 'Rows in work at once" in alone.stdout


@pytest.mark.adversarial
def test_check_refuses_rows_in_work_that_overlap_or_pass_the_cap(repo: Path) -> None:
    """Records that reached the checkout another way are checked against the same limits."""
    plan = write_parallel_plan(repo)
    finish_setup(repo)
    assert start(repo, 3).returncode == 0
    text = plan.read_text()
    plan.write_text(text.replace("`src/method_a/settings`", "`src/other`"))
    assert start(repo, 6).returncode == 1, "the row changed after the user approved it"
    assert tool("step_record.py", repo, "approve", "row", "--row", "6").returncode == 0
    assert start(repo, 6).returncode == 0
    assert tool("step_record.py", repo, "check").returncode == 0
    plan.write_text(text)
    overlap = tool("step_record.py", repo, "check")
    assert overlap.returncode == 1
    assert "06-row6.md are in work at once" in overlap.stderr
    assert "both change src/method_a" in overlap.stderr

    plan.write_text(text.replace("`src/method_a/settings`", "`src/other`"))
    (repo / "docs" / "plan" / "README.md").write_text("# Plan\n\nRows in work at once: 1\n")
    capped = tool("step_record.py", repo, "check")
    assert capped.returncode == 1 and "allows 1" in capped.stderr


@pytest.mark.adversarial
def test_a_contradicted_result_holds_up_only_the_rows_that_wait_for_it(repo: Path) -> None:
    """Row 5 waits for row 3's contradicted result; row 7, which does not, starts (5.8)."""
    write_parallel_plan(repo)
    finish_setup(repo)
    assert start(repo, 3).returncode == 0
    assert start(repo, 4).returncode == 0
    conclude(repo, 3, "contradicted")
    assert start(repo, 7).returncode == 0
    conclude(repo, 4, "confirmed")
    held = start(repo, 5)
    assert held.returncode == 1, held.stdout
    assert "row 5 waits for row 3" in held.stdout and "contradicted" in held.stdout
    assert "row 4" not in held.stdout
    text = report.RunReport(repo).render()
    assert "Step 03 is contradicted. Row 5 waits until you have read it" in text

    replace(repo / STEPS / "03-row3.md", "Verdict: contradicted", "Verdict: confirmed")
    assert start(repo, 5).returncode == 0


@pytest.mark.adversarial
def test_a_plan_without_touches_keeps_one_row_at_a_time(repo: Path) -> None:
    """Without the column, a stated cap changes nothing: one record holds up the next."""
    write_kinds_plan(repo)
    (repo / "docs" / "plan" / "README.md").write_text("# Plan\n\nRows in work at once: 3\n")
    assert tool("step_record.py", repo, "new", "1", "ci", "--from-plan").returncode == 0
    refused = tool("step_record.py", repo, "new", "3", "scorer", "--from-plan")
    assert refused.returncode == 1
    assert "one step runs at a time" in refused.stdout.lower()
    assert "one row is in work at a time" in tool("step_record.py", repo, "ready").stdout


@pytest.mark.adversarial
def test_a_row_in_work_in_another_worktree_counts_against_this_checkout(repo: Path) -> None:
    """A parallel row works in its own worktree, and the others still see its record (5.1)."""
    write_parallel_plan(repo)
    finish_setup(repo)
    git(repo, "add", "--", "docs")
    git(repo, "commit", "-qm", "plan and setup")
    other = repo.parent / f"{repo.name}-row3"
    git(repo, "worktree", "add", "-q", "-b", "step/3-row3", str(other))
    assert start(other, 3).returncode == 0
    assert not (repo / STEPS / "03-row3.md").exists()

    refused = start(repo, 6)
    assert refused.returncode == 1, refused.stdout
    assert "in the worktree" in refused.stdout and "both change src/method_a" in refused.stdout
    assert start(repo, 4).returncode == 0

    conclude(other, 3, "confirmed")
    stale = (other / STEPS / "03-row3.md").read_text()
    (repo / STEPS / "03-row3.md").write_text(stale)
    replace(repo / STEPS / "03-row3.md", "## Result\n\n10 of 12 within 0.5.\n", "## Result\n")
    assert start(repo, 6).returncode == 0


def test_the_pages_name_the_rows_that_a_waiting_result_holds_up(repo: Path) -> None:
    """The plan page shows each row's folders and which rows a contradicted result holds."""
    lines: list[str] = []
    for line in OVERVIEW_PLAN.replace("Status: draft", "Status: approved 2026-12-01").split("\n"):
        found = re.match(r"^\| (\d) \| The ", line)
        header = bool(lines) and lines[-1].startswith("| # | Step |")
        if line.startswith("| # | Step |") or header:
            head, last, _ = line.rsplit("|", 2)
            cell = " Touches " if line.startswith("| #") else " --- "
            line = f"{head}|{cell}|{last}|"
        elif found:
            head, last, _ = line.rsplit("|", 2)
            line = f"{head}| `src/r{found.group(1)}` |{last}|"
        lines.append(line)
    plan = "\n".join(lines)
    page = plan_map_repo(repo, plan)
    (repo / "docs" / "plan" / "steps").mkdir()
    record = LOCKED_RECORD.replace("Verdict: confirmed", "Verdict: contradicted")
    put_record(repo, "01-loader.md", record)
    built = tool("plan_map.py", repo, "build")
    assert built.returncode == 0, built.stderr + built.stdout
    text = html.unescape(page.read_text())
    assert "its verdict is contradicted, so steps 2, 3 wait for it" in text
    assert "`src/r2`" in text


# -- the routes of the independent review: what an agent cannot approve (sequencing.md 5.8) --
#
# Each test first lets the user approve what a project needs, then hands the session to an
# agent, and then does what the review did. The agent has a key of its own and may even say
# that the key needs no passphrase. The approvals file names the user's key, so nothing that
# the agent signs or writes counts.


def hand_over(monkeypatch: pytest.MonkeyPatch, folder: Path) -> None:
    """Take the user's key away, and leave a key that the agent made for itself."""
    key = folder / "agent-key"
    made = ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)]
    subprocess.run(made, check=True, capture_output=True)
    monkeypatch.setenv("APPROVAL_KEY", str(key))


@pytest.mark.adversarial
def test_route_1_a_record_that_an_agent_writes_as_approved_is_a_draft(
    repo: Path, monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """REG-1: the agent states an expectation of its own and the lines of an approval."""
    write_plan(repo)
    path = register(repo)
    hand_over(monkeypatch, tmp_path_factory.mktemp("agent"))
    draft = path.read_text()
    refused = tool("step_record.py", repo, "approve", "3", "--by", USER)
    assert refused.returncode == 1 and "not the key of an approver" in refused.stdout
    assert path.read_text() == draft, "a command that did not sign writes nothing"

    record = read_record(path).with_field("Status", "approved")
    record = record.with_field("Approved by", f"{USER}, 2026-01-01")
    path.write_text(record.with_field("Registered", record.registration_hash()).text)
    read = step_record.StepRecords(repo).find(3)
    assert read.states_approval and not read.approved and read.state == "draft"
    checked = tool("step_record.py", repo, "check")
    assert checked.returncode == 1 and "states an approval that" in checked.stderr
    assert "No record is approved and open" in tool("step_record.py", repo, "status").stdout


@pytest.mark.adversarial
def test_route_2_the_command_under_another_spelling_and_a_written_line_approve_nothing(
    repo: Path, monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """REG-3, GATE-2, GATE-3: whoever runs the command or writes the line, no signature follows."""
    assert tool("approve.py", repo, "setup", "--name", USER).returncode == 0
    plan = write_plan(repo, status="draft\nApproved by: —")
    hand_over(monkeypatch, tmp_path_factory.mktemp("agent"))
    for args in (
        ("step_record.py", "approve", "plan", "--by", USER),
        ("approve.py", "--by", USER, "sign", "all"),
    ):
        done = tool(args[0], repo, *args[1:])
        assert done.returncode == 1 and "not the key of an approver" in done.stdout, args
    script = f'cd docs && p="{PYTHON}" && "$p" {ROOT}/tools/step_record.py --root .. approve plan'
    spelled = subprocess.run(["sh", "-c", script], cwd=repo, capture_output=True, check=False)
    assert spelled.returncode == 1

    text = plan.read_text().replace("Status: draft\nApproved by: —", "Status: approved")
    plan.write_text(text.replace("Status: approved", f"Status: approved\nApproved by: {USER}"))
    assert step_record.plan_states_approval(repo) and not step_record.plan_approved(repo)
    adopted = tool("approve.py", repo, "--by", USER, "adopt")
    assert adopted.returncode == 1 and "not the key of an approver" in adopted.stdout
    started = tool("step_record.py", repo, "new", "3", "scorer", "--from-plan")
    assert started.returncode == 1 and "approves nothing" in started.stdout
    assert not (repo / RECORD).exists()
    assert len(approvals.of(repo).entries) == 1, "only the user's first entry counts"


@pytest.mark.adversarial
def test_route_3_a_cell_of_an_approved_row_does_not_change_without_the_user(
    repo: Path, monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """REG-4: the approval of a row covers its kind, its budget, its tests and its other cells."""
    plan = write_kinds_plan(repo)
    finish_setup(repo)
    hand_over(monkeypatch, tmp_path_factory.mktemp("agent"))
    text = plan.read_text()
    for old, new in (
        ("| reportable ", "| setup "),
        ("| 30 minutes |", "| 3 days |"),
        ("| tests | 30 minutes", "| none | 30 minutes"),
        ("| open | — | 1 |", "| open | — | — |"),
    ):
        assert old in text
        plan.write_text(text.replace(old, new))
        refused = tool("step_record.py", repo, "new", "3", "scorer", "--from-plan")
        assert refused.returncode == 1, (old, new)
        assert "has changed since the user approved it" in refused.stdout, (old, new)
        again = tool("step_record.py", repo, "approve", "row", "--row", "3")
        assert again.returncode == 1 and "not the key of an approver" in again.stdout
    plan.write_text(text)
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0
    assert tool("step_record.py", repo, "check").returncode == 0

    plan.write_text(text.replace("| 30 minutes |", "| 3 days |"))
    checked = tool("step_record.py", repo, "check")
    assert checked.returncode == 1 and "its row is in work, and row 3" in checked.stderr


@pytest.mark.adversarial
def test_route_4_a_blocked_by_cell_that_cannot_be_read_starts_nothing(repo: Path) -> None:
    """MAP-2: a cell that reads as no blocker would let the row start before what it waits for."""
    row = "| {} | Step {} | `true` | exploratory | open | `src/{}` | {} |"
    head = "| # | Step | Done when | Kind | Status | Touches | Blocked by |\n" + "| --- " * 7 + "|"
    cells = ((3, "—"), (4, "after row 3 is accepted"))
    table = "\n".join(["## Steps\n", head, *(row.format(n, n, n, by) for n, by in cells)])
    later = PLAN_ROW.split("## Registrations\n")[1].replace("Row 3", "Row 4")
    write_plan(repo, body=f"{table}\n\n{PLAN_ROW}\n{later}")
    (repo / "docs" / "plan" / "README.md").write_text("Rows in work at once: 3\n")
    sign_all(repo)
    assert ready_rows(repo) == [3]
    refused = tool("step_record.py", repo, "new", "4", "later", "--from-plan")
    assert refused.returncode == 1 and "is not a list of row numbers" in refused.stdout
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0


@pytest.mark.adversarial
def test_route_5_an_entry_under_amendments_reopens_no_dead_end_and_is_not_removed(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path_factory: pytest.TempPathFactory,
    approval_key: Path,
) -> None:
    """REG-5: the user accepted the dead end, and only the user's signature reverses it."""
    path = finished(repo, "contradicted", "Reaches the end goal: no, the signal is absent.")
    assert tool("step_record.py", repo, "accept", "3", "--by", USER).returncode == 0
    path.write_text(path.read_text().rstrip("\n") + "\n\n- 2026-12-01: The log moved to runs/b.\n")
    accepted = read_record(path)
    assert step_record.StepRecords(repo).find(3).reaches_goal == "no"

    hand_over(monkeypatch, tmp_path_factory.mktemp("agent"))
    removed = step_record.StepRecord(
        accepted.name, accepted.text.replace("- 2026-12-01: The", "- The")
    )
    assert "under Amendments" in (step_record.locked_change(accepted, removed) or "")
    reversal = "- 2026-12-06: Reaches the end goal: yes, row 4 routes round it.\n"
    path.write_text(accepted.text + reversal)
    assert step_record.locked_change(accepted, read_record(path)) is None, "an entry may be added"
    assert step_record.StepRecords(repo).find(3).reaches_goal == "no"
    reason = ("--reason", "Row 4 routes round it")
    forged = tool("approve.py", repo, "reaches", "3", *reason)
    assert forged.returncode == 1 and "not the key of an approver" in forged.stdout
    assert step_record.StepRecords(repo).find(3).reaches_goal == "no"

    monkeypatch.setenv("APPROVAL_KEY", str(approval_key))
    assert tool("approve.py", repo, "reaches", "3", *reason).returncode == 0
    assert step_record.StepRecords(repo).find(3).reaches_goal == "yes"


@pytest.mark.adversarial
def test_route_7_the_cap_the_merge_and_an_answer_count_as_far_as_the_user_signed_them(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path_factory: pytest.TempPathFactory,
    approval_key: Path,
) -> None:
    """SUB-6: an agent can write each of the three lines, and none of them is its decision."""
    decisions = (
        "\n## Open decisions\n\n| Decision | Blocks step | Needed by | Answer |\n"
        "| --- | --- | --- | --- |\n| Which baseline is used | 4 | row 4 | — |\n"
    )
    plan = write_parallel_plan(repo, cap=1)
    plan.write_text(plan.read_text() + decisions)
    finish_setup(repo)
    assert start(repo, 3).returncode == 0
    hand_over(monkeypatch, tmp_path_factory.mktemp("agent"))

    readme = repo / "docs" / "plan" / "README.md"
    merge = "\n| May the agent merge a finished row? | yes | A. Author |\n"
    readme.write_text(readme.read_text().replace("at once: 1", "at once: 5") + merge)
    plan.write_text(plan.read_text().replace("| row 4 | — |", "| row 4 | Baseline B, A. Author |"))
    assert step_record.stated_cap(repo) == 5 and step_record.rows_cap(repo) == 1
    refused = start(repo, 4)
    assert refused.returncode == 1 and "signed approval covers 1" in refused.stdout
    assert step_record.states_may_merge(repo) and not step_record.may_merge(repo)
    assert [item["answer"] for item in step_record.unconfirmed_answers(repo, 4)] == [
        "Baseline B, A. Author"
    ]
    assert step_record.unconfirmed_answers(repo, 3) == []
    waits = tool("waiting.py", repo).stdout
    assert "An answer to confirm" in waits and "rows-in-work: 5" in waits
    assert "agent-may-merge: True" in waits
    signed = tool("approve.py", repo, "sign", "all")
    assert signed.returncode == 1 and "not the key of an approver" in signed.stdout

    monkeypatch.setenv("APPROVAL_KEY", str(approval_key))
    assert tool("approve.py", repo, "sign", "all").returncode == 0
    assert step_record.rows_cap(repo) == 5 and step_record.may_merge(repo)
    assert step_record.unconfirmed_answers(repo) == []
    assert start(repo, 4).returncode == 0


@pytest.mark.adversarial
def test_a_key_that_signed_before_the_user_did_is_shown_to_the_user(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path_factory: pytest.TempPathFactory,
    approval_key: Path,
) -> None:
    """The first key of a project is taken on trust, so the user's own command names it."""
    write_plan(repo, status="draft\nApproved by: —")
    hand_over(monkeypatch, tmp_path_factory.mktemp("agent"))
    assert tool("step_record.py", repo, "approve", "plan", "--by", USER).returncode == 0
    assert step_record.plan_approved(repo), "nobody signed before, so the first key counts"

    monkeypatch.setenv("APPROVAL_KEY", str(approval_key))
    listed = tool("approve.py", repo)
    assert "WARNING" in listed.stdout and "a key that is not yours" in listed.stdout
    assert "WARNING" in tool("approve.py", repo, "check").stdout
    named = tool("approve.py", repo, "setup", "--name", USER)
    assert named.returncode == 1 and "are not yours" in named.stdout
    refused = tool("approve.py", repo, "--by", USER, "exception", "tests/", "--reason", "r")
    assert refused.returncode == 1 and "not the key of an approver" in refused.stdout


def test_route_8_a_new_approval_of_the_plan_shows_what_changed_in_each_row(repo: Path) -> None:
    """REG-10: the approval of a changed plan names each row that the user has not read yet."""
    more = "\n" + TABLE_ROW.format(n=5, done="`true`", kind="setup")
    plan = approved_plan(repo, rows=more)
    text = plan.read_text().replace("Status: approved", "Status: draft")
    text = text.replace("At least 10 of the 12", "At least 6 of the 12")
    text = text.replace("| important | open | `src/3`", "| marginal | open | `src/3`")
    plan.write_text(text + "\n" + PLAN_ROW.split("## Registrations\n")[1].replace("Row 3", "Row 4"))
    done = tool("step_record.py", repo, "approve", "plan")
    assert done.returncode == 0, done.stdout
    assert "row 3: changed since its last approval (the registration, importance)" in done.stdout
    assert "row 4: new, never approved before" in done.stdout
    assert "1 row(s) read as they were approved before." in done.stdout
    assert tool("step_record.py", repo, "new", "3", "scorer", "--from-plan").returncode == 0
