"""Tests of the Claude Code hooks. Each hook runs as a subprocess, as Claude Code runs it."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).parent.parent / ".claude" / "hooks"


def run_hook(
    name: str, project: Path, stdin: str, *args: str, unfreeze: bool = False
) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k != "UNFREEZE"}
    env["CLAUDE_PROJECT_DIR"] = str(project)
    if unfreeze:
        env["UNFREEZE"] = "1"
    return subprocess.run(
        [sys.executable, str(HOOKS / name), *args],
        input=stdin,
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture
def project(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "docs" / "plan" / "frozen").mkdir(parents=True)
    (tmp_path / "docs" / "plan" / "frozen" / "x.yaml").write_text("a: 1\n")
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / ".claude" / "reviews").mkdir(parents=True)
    return tmp_path


def guard(project: Path, event: dict[str, object], **kw: bool) -> subprocess.CompletedProcess[str]:
    return run_hook("guard_frozen.py", project, json.dumps(event), **kw)


FROZEN = "docs/plan/frozen/x.yaml"


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "event",
    [
        {"tool_name": "Write", "tool_input": {"file_path": FROZEN}},
        {"tool_name": "Edit", "cwd": "src", "tool_input": {"file_path": f"../{FROZEN}"}},
        {"tool_name": "NotebookEdit", "tool_input": {"notebook_path": "docs/plan/frozen/n.ipynb"}},
        {"tool_name": "Bash", "tool_input": {"command": f"sed -i s/1/2/ {FROZEN}"}},
        {"tool_name": "Bash", "tool_input": {"command": f"cat x && echo 'a: 2' > {FROZEN}"}},
    ],
)
def test_guard_denies_every_route_to_a_frozen_file(project: Path, event: dict[str, object]) -> None:
    if "cwd" in event:
        event["cwd"] = str(project / str(event["cwd"]))
    done = guard(project, event)
    assert done.returncode == 0
    decision = json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"]
    assert decision == "deny"


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "stdin",
    [
        "",
        "not json",
        "[]",
        '{"tool_name": "Write"}',
        '{"tool_name": "Write", "tool_input": {"file_path": 7}}',
    ],
)
def test_guard_blocks_on_input_that_it_cannot_read(project: Path, stdin: str) -> None:
    done = run_hook("guard_frozen.py", project, stdin)
    assert done.returncode == 2
    assert "blocks" in done.stderr


@pytest.mark.parametrize(
    "event",
    [
        {"tool_name": "Write", "tool_input": {"file_path": "src/pkg/a.py"}},
        {"tool_name": "Bash", "tool_input": {"command": f"cat {FROZEN}"}},
        {"tool_name": "Bash", "tool_input": {"command": f"git diff -- {FROZEN}"}},
        {"tool_name": "Bash", "tool_input": {"command": "ls src"}},
    ],
)
def test_guard_allows_reads_and_other_paths(project: Path, event: dict[str, object]) -> None:
    done = guard(project, event)
    assert done.returncode == 0
    assert done.stdout == ""


def test_guard_allows_a_frozen_edit_when_a_person_set_unfreeze(project: Path) -> None:
    done = guard(
        project, {"tool_name": "Write", "tool_input": {"file_path": FROZEN}}, unfreeze=True
    )
    assert done.returncode == 0
    assert "permissionDecision" not in done.stdout
    assert "UNFREEZE=1" in json.loads(done.stdout)["systemMessage"]


def stop(project: Path) -> dict[str, str]:
    (project / ".claude" / ".stop_gate_state").unlink(missing_ok=True)
    done = run_hook("stop_gate.py", project, json.dumps({"hook_event_name": "Stop"}))
    assert done.returncode == 0
    return json.loads(done.stdout) if done.stdout else {}


@pytest.mark.adversarial
def test_stop_gate_blocks_an_untracked_file_before_the_first_commit(project: Path) -> None:
    assert stop(project) == {}
    (project / "src" / "pkg" / "new_scorer.py").write_text("def s(x): return 0.5\n")
    out = stop(project)
    assert out["decision"] == "block"
    assert "new_scorer.py" in out["reason"]


@pytest.mark.adversarial
def test_stop_gate_is_cleared_only_by_a_record_of_the_present_state(project: Path) -> None:
    source = project / "src" / "pkg" / "a.py"
    source.write_text("X = 1\n")
    reviews = project / ".claude" / "reviews"

    (reviews / "empty.md").write_text("")
    assert stop(project)["decision"] == "block"
    (reviews / "stale.md").write_text("reviewed-state: 0000000000000000\n")
    os.utime(reviews / "stale.md", (4102444800, 4102444800))  # dated in the year 2100
    assert stop(project)["decision"] == "block"

    state = run_hook("stop_gate.py", project, "", "--state").stdout.splitlines()[0]
    assert state.startswith("reviewed-state: ")
    (reviews / "a.md").write_text(f"# Review\n\n{state}\n")
    assert stop(project) == {}

    source.write_text("X = 2\n")
    assert stop(project)["decision"] == "block"


def test_stop_gate_blocks_once_per_state(project: Path) -> None:
    (project / "src" / "pkg" / "a.py").write_text("X = 1\n")
    assert stop(project)["decision"] == "block"
    again = run_hook("stop_gate.py", project, json.dumps({"hook_event_name": "Stop"}))
    assert "does not block again" in json.loads(again.stdout)["systemMessage"]


@pytest.mark.adversarial
def test_stop_gate_reports_not_verified_outside_a_repository(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("X = 1\n")
    done = run_hook("stop_gate.py", tmp_path, json.dumps({"hook_event_name": "Stop"}))
    assert "not-verified" in json.loads(done.stdout)["systemMessage"]


def test_session_start_counts_values_and_ignores_comments(project: Path) -> None:
    frozen = project / "docs" / "plan" / "frozen" / "x.yaml"
    frozen.write_text("# a TODO in a comment\na: TODO\nb: 1  # TODO later\nc:\n  - TODO\n")
    done = run_hook("session_start.py", project, json.dumps({"hook_event_name": "SessionStart"}))
    text = json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "docs/plan/frozen/x.yaml (2)" in text


def phase_gate(project: Path, path: str) -> str:
    event = {"tool_name": "Write", "tool_input": {"file_path": path}}
    done = run_hook("guard_phase.py", project, json.dumps(event))
    assert done.returncode == 0
    return done.stdout


def test_phase_gate_denies_src_until_setup_and_planning_are_complete(project: Path) -> None:
    assert "setup phase" in phase_gate(project, "src/pkg/a.py")
    assert phase_gate(project, ".scratchpad/try.py") == ""
    assert phase_gate(project, "docs/plan/PLAN.md") == ""

    (project / ".local").mkdir()
    (project / ".local" / "environment.json").write_text("{}")
    assert "planning phase" in phase_gate(project, "src/pkg/a.py")

    plan = project / "docs" / "plan" / "PLAN.md"
    plan.write_text("# Global plan\n\nStatus: draft\n")
    denied = json.loads(phase_gate(project, "src/pkg/a.py"))
    assert denied["hookSpecificOutput"]["permissionDecision"] == "deny"

    plan.write_text("# Global plan\n\nStatus: approved\nApproved by: A, 2026-01-01\n")
    assert phase_gate(project, "src/pkg/a.py") == ""


def test_session_start_states_the_phase(project: Path) -> None:
    done = run_hook("session_start.py", project, json.dumps({"hook_event_name": "SessionStart"}))
    text = json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
    assert text.startswith("Phase: setup.")
