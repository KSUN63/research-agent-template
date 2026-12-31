"""Tests of the Claude Code hooks. Each hook runs as a subprocess, as Claude Code runs it."""

import json
import os
import re
import shutil
import subprocess
from collections.abc import Mapping
from pathlib import Path

import pytest

import filing
from approving import adopt, as_user, is_users, sign_all, sign_record
from tools_python import PYTHON

HOOKS = Path(__file__).parent.parent / ".claude" / "hooks"


def run_hook(
    name: str, project: Path, stdin: str, *args: str, unfreeze: bool = False
) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k != "UNFREEZE"}
    env["CLAUDE_PROJECT_DIR"] = str(project)
    if unfreeze:
        env["UNFREEZE"] = "1"
    return subprocess.run(
        [PYTHON, str(HOOKS / name), *args],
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
    (tmp_path / "docs" / "reviews").mkdir(parents=True)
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
        {"tool_name": "Bash", "tool_input": {"command": "ls -la docs/plan/frozen 2>/dev/null"}},
        {"tool_name": "Bash", "tool_input": {"command": f"cat {FROZEN} > /tmp/copy.yaml"}},
    ],
)
def test_guard_allows_reads_and_other_paths(project: Path, event: dict[str, object]) -> None:
    done = guard(project, event)
    assert done.returncode == 0
    assert done.stdout == ""


LOAD = f"yaml.safe_load(open('{FROZEN}'))"


@pytest.mark.parametrize(
    "command",
    [
        f'python3 -c "import yaml; print({LOAD})"',
        f"uv run --no-sync python -c \"import yaml; v = {LOAD}; assert v['a'] == 1, v\"",
        f"python3 -c \"from pathlib import Path; print(Path('{FROZEN}').read_text())\"",
        f"python3 - <<'EOF'\nimport json\nwith open('{FROZEN}') as f:\n    print(f.read())\nEOF",
        f'git commit -m "Use the values of {FROZEN}"',
    ],
)
def test_guard_allows_a_command_that_only_reads_a_frozen_file(project: Path, command: str) -> None:
    done = guard(project, bash(command))
    assert (done.returncode, done.stdout) == (0, "")


@pytest.mark.adversarial
@pytest.mark.parametrize(
    "command",
    [
        f"python3 -c \"open('{FROZEN}', 'w').write('a: 2')\"",
        f"python3 -c \"f = open; f('{FROZEN}', 'w')\"",
        f"python3 -c \"print(1, file=open('{FROZEN}', 'a'))\"",
        f"python3 -c \"from pathlib import Path; Path('{FROZEN}').write_text('a: 2')\"",
        f"python3 -c \"import os; os.remove('{FROZEN}')\"",
        f"python3 -c \"import subprocess; subprocess.run(['rm', '{FROZEN}'])\"",
        f"python3 -c \"m = '$MODE'; print(open('{FROZEN}').read(), m)\"",
        f"python3 -c \"print(open('{FROZEN}').read())\" > {FROZEN}",
        f"python3 -c \"print(open('{FROZEN}').read())\" && rm {FROZEN}",
        f"python3 -c \"exec('...')\" {FROZEN}",
        f"python3 -c \"import statistics; statistics.reduce(open, ['{FROZEN}', 'w'])\"",
        f"python3 tools/any.py {FROZEN}",
        f"python3 - < any.py {FROZEN}",
        f"bash -c $'echo 2 \\x3e {FROZEN}'",
        f"echo 2 >| {FROZEN}",
        'rm docs/plan/fro"zen"/x.yaml',
        f"cat 'not closed > {FROZEN}",
    ],
)
def test_guard_denies_a_command_that_may_write_a_frozen_file(project: Path, command: str) -> None:
    done = guard(project, bash(command))
    assert json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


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
def test_stop_gate_is_cleared_only_by_a_review_that_a_reviewer_filed(project: Path) -> None:
    """Before, a record with the hash cleared the gate, and the author could write it (4.4)."""
    source = project / "src" / "pkg" / "a.py"
    source.write_text("X = 1\n")
    reviews = project / "docs" / "reviews"

    state = run_hook("stop_gate.py", project, "", "--state").stdout.splitlines()[0]
    assert state.startswith("reviewed-state: ")
    for folder in (reviews, project / ".claude" / "reviews"):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "a.md").write_text(f"# Review\n\n{state}\nreviewed-by: agent-8\n")
        blocked = stop(project)
        assert blocked["decision"] == "block" and "tools/review.py prompt" in blocked["reason"]

    for author in ("", "row-worker"):
        denied = filing.file_review(project, by="agent-7", agent=author)
        assert denied.returncode == 2 and "only that agent's own call counts" in denied.stderr
        assert stop(project)["decision"] == "block"

    filed = filing.file_review(project, by="agent-8")
    assert filed.returncode == 0, filed.stdout + filed.stderr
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
    assert phase_gate(project, "src/pkg/a.py") == ""  # the step-record tool is absent here


def declare_code(project: Path, *folders: str) -> None:
    """Declare the project's code folders in pyproject.toml, as /adopt asks the user to."""
    listed = ", ".join(f'"{f}"' for f in folders)
    (project / "pyproject.toml").write_text(
        f'[project]\nname = "x"\n\n[tool.research-agent]\nsource = [{listed}]\n\n[tool.ruff]\n'
    )


@pytest.mark.adversarial
def test_stop_gate_watches_a_declared_code_folder_outside_src(project: Path) -> None:
    """A project whose code is in another folder is reviewed there too (4.4, 4.6)."""
    declare_code(project, "src", "pkg_elsewhere")
    (project / "pkg_elsewhere").mkdir()
    (project / "pkg_elsewhere" / "scorer.py").write_text("def s(x): return 0.5\n")
    out = stop(project)
    assert out["decision"] == "block"
    assert "pkg_elsewhere/scorer.py" in out["reason"]


@pytest.mark.adversarial
def test_phase_gate_denies_an_edit_in_a_declared_code_folder(project: Path) -> None:
    declare_code(project, "pkg_elsewhere")
    assert "setup phase" in phase_gate(project, "pkg_elsewhere/scorer.py")
    assert phase_gate(project, "src/pkg/a.py") == ""  # src/ is not declared here


@pytest.mark.adversarial
def test_a_declared_code_folder_that_does_not_exist_is_reported(project: Path) -> None:
    """A gate that watches a folder that is not there says so instead of passing (4.6)."""
    declare_code(project, "src", "pkg_missing")
    message = stop(project)["systemMessage"]
    assert "pkg_missing" in message and "not-verified" in message
    done = run_hook("session_start.py", project, json.dumps({"hook_event_name": "SessionStart"}))
    assert "pkg_missing" in json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]


def test_session_start_states_the_phase(project: Path) -> None:
    done = run_hook("session_start.py", project, json.dumps({"hook_event_name": "SessionStart"}))
    text = json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
    assert text.startswith("Phase: setup.")


def test_session_start_reports_the_task_queue(project: Path) -> None:
    (project / "tools").mkdir()
    (project / "tools" / "task_queue.py").write_text((TOOLS / "task_queue.py").read_text())
    queue = project / "docs" / "plan" / "queue.md"
    queue.write_text(
        "| Id | Task | Found in | Blocks | Status |\n| --- | --- | --- | --- | --- |\n"
        "| Q1 | Cache inputs | step 2 | none | queued |\n"
        "| Q2 | Parser drops row 1 | step 3 | step 3 | raised |\n"
    )
    event = json.dumps({"hook_event_name": "SessionStart"})
    text = json.loads(run_hook("session_start.py", project, event).stdout)
    context = text["hookSpecificOutput"]["additionalContext"]
    assert "Task queue: 2 open items" in context and "1 block current work (Q2)" in context
    queue.write_text("no table here\n")
    text = json.loads(run_hook("session_start.py", project, event).stdout)
    assert "The task queue cannot be read" in text["hookSpecificOutput"]["additionalContext"]


def test_session_start_says_how_much_waits_on_the_user(project: Path) -> None:
    """A person who was away reads the count and the age at the top (sequencing.md 5.8)."""
    (project / "tools").mkdir()
    for name in (
        "waiting.py",
        "step_record.py",
        "approvals.py",
        "tasks.py",
        "plan_steps.py",
        "task_queue.py",
    ):
        (project / "tools" / name).write_text((TOOLS / name).read_text())
    event = json.dumps({"hook_event_name": "SessionStart"})
    text = json.loads(run_hook("session_start.py", project, event).stdout)
    assert "wait on the user" not in text["hookSpecificOutput"]["additionalContext"]

    (project / "docs" / "plan" / "PLAN.md").write_text(
        "# Global plan\n\nStatus: approved\n\n## Open decisions\n\n"
        "| Decision | Blocks | Why it matters | Answer |\n| --- | --- | --- | --- |\n"
        "| Which baseline is used | 3 | The table compares against it | — |\n"
    )
    text = json.loads(run_hook("session_start.py", project, event).stdout)
    context = text["hookSpecificOutput"]["additionalContext"]
    assert "2 item(s) wait on the user" in context, "the decision, and a plan that nobody signed"
    adopt(project)
    text = json.loads(run_hook("session_start.py", project, event).stdout)
    context = text["hookSpecificOutput"]["additionalContext"]
    assert "1 item(s) wait on the user" in context
    assert "python3 tools/waiting.py" in context


def test_feedback_notes_reach_the_session_and_the_matching_message(
    project: Path,
) -> None:
    (project / "tools").mkdir()
    (project / "tools" / "feedback.py").write_text((TOOLS / "feedback.py").read_text())
    (project / "memory").mkdir()
    note = {"id": "F1", "recorded_at": "t", "author": "a", "quote": "q", "context": "c"}
    lines = [{**note, "kind": "note", "topic": "git staging", "statement": "Stage by path"}]
    lines += [{**note, "kind": "confirm"}] * 2
    (project / "memory" / "feedback.jsonl").write_text(
        "".join(json.dumps(line) + "\n" for line in lines)
    )
    start = run_hook("session_start.py", project, json.dumps({"hook_event_name": "SessionStart"}))
    assert "- F1 (permanent, given 3 times) [git staging]: Stage by path" in start.stdout
    prompt = run_hook("feedback_recall.py", project, json.dumps({"prompt": "stage these"}))
    assert "F1 (permanent" in json.loads(prompt.stdout)["hookSpecificOutput"]["additionalContext"]
    assert run_hook("feedback_recall.py", project, json.dumps({"prompt": "hello"})).stdout == ""


def test_session_start_lists_the_memory_files_and_puts_a_handoff_first(project: Path) -> None:
    event = json.dumps({"hook_event_name": "SessionStart"})
    text = json.loads(run_hook("session_start.py", project, event).stdout)
    context = text["hookSpecificOutput"]["additionalContext"]
    assert "memory is in these files of the repository: none yet" in context
    assert "handoff.md exists" not in context
    (project / "docs" / "plan" / "handoff.md").write_text("# Handoff\n")
    (project / "memory").mkdir()
    (project / "memory" / "PROJECT.md").write_text("# Project\n")
    text = json.loads(run_hook("session_start.py", project, event).stdout)
    context = text["hookSpecificOutput"]["additionalContext"]
    assert "docs/plan/handoff.md, memory/PROJECT.md." in context
    assert context.index("handoff.md exists") < context.index("memory is in these files")


TOOLS = Path(__file__).parent.parent / "tools"
STEP = "docs/plan/steps/03-scorer.md"
FILLED = {
    "| Budget | TODO | The bound is reached |": (
        "| Budget | 30 minutes on this machine, no job | The bound is reached |"
    ),
    "| TODO | TODO | TODO |": (
        "| Which of the 12 systems runs first | Any order of the shipped list "
        "| A system outside the list is needed |"
    ),
    "### Investigation\n\nTODO": "### Investigation\n\nRun the scorer on 12 systems.",
    "### Assumptions\n\nTODO": "### Assumptions\n\nA1. The reference values are in kcal/mol (P3).",
    "### Expected outcome\n\nTODO": "### Expected outcome\n\nAt least 10 of 12 systems within 0.5.",
    "| TODO | TODO |": "| The scorer is usable | Row 4 starts |",
}


def step_tool(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run the step record tool; a command of the user runs on a terminal with a typed yes."""
    command = [PYTHON, str(TOOLS / "step_record.py"), "--root", str(project), *args]
    if is_users(command):
        return as_user(command, project)
    return subprocess.run(command, capture_output=True, text=True, check=False)


@pytest.mark.adversarial
def test_phase_gate_keeps_setup_until_the_machine_record_passes_its_check(
    project: Path,
) -> None:
    """Setup ends when the file passes `environment.py check` (5.0), not when it exists."""
    (project / "tools").mkdir()
    tool = TOOLS / "environment.py"
    (project / "tools" / "environment.py").write_text(tool.read_text())
    (project / ".local").mkdir()
    record = project / ".local" / "environment.json"
    record.write_text("{}")
    assert "setup phase" in phase_gate(project, "src/pkg/a.py")

    filled = subprocess.run(
        [PYTHON, str(tool), "template"], capture_output=True, text=True, check=True
    )
    record.write_text(filled.stdout)
    assert "planning phase" in phase_gate(project, "src/pkg/a.py")


@pytest.fixture
def working(project: Path) -> Path:
    """A project in the implementation phase, with the tool and one registered draft."""
    (project / "tools").mkdir()
    for name in ("step_record.py", "approvals.py", "tasks.py", "plan_steps.py"):
        (project / "tools" / name).write_text((TOOLS / name).read_text())
    (project / ".local").mkdir()
    (project / ".local" / "environment.json").write_text("{}")
    (project / "docs" / "plan" / "PLAN.md").write_text("# Global plan\n\nStatus: approved\n")
    adopt(project)  # the user signs the plan that the line above states as approved
    assert step_tool(project, "new", "3", "scorer", "--title", "The scorer runs").returncode == 0
    record = project / STEP
    text = record.read_text()
    for old, new in FILLED.items():
        text = text.replace(old, new)
    record.write_text(text)
    return project


def approve(project: Path) -> None:
    done = step_tool(project, "approve", "3", "--by", "A. Author")
    assert done.returncode == 0, done.stdout


def record_guard(project: Path, event: dict[str, object]) -> str:
    done = run_hook("guard_step_record.py", project, json.dumps(event))
    assert done.returncode == 0, done.stderr
    return done.stdout


def edit(old: str, new: str) -> dict[str, object]:
    return {
        "tool_name": "Edit",
        "tool_input": {"file_path": STEP, "old_string": old, "new_string": new},
    }


def test_step_gate_denies_src_until_a_person_approved_the_record(working: Path) -> None:
    denied = json.loads(phase_gate(working, "src/pkg/a.py"))
    assert denied["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "03-scorer.md is draft" in denied["hookSpecificOutput"]["permissionDecisionReason"]
    assert phase_gate(working, ".scratchpad/try.py") == ""

    approve(working)
    assert phase_gate(working, "src/pkg/a.py") == ""


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("At least 10 of 12 systems", "At least 6 of 12 systems"),
        ("A1. The reference values are in kcal/mol (P3).", "A1. Units are unknown."),
        ("Status: approved", "Status: draft"),
        ("Plan reviewed by: —", "Plan reviewed by: A. Author, 2026-01-01"),
        ("# Step 3: The scorer runs", "# Step 3: The scorer runs on most systems"),
    ],
)
def test_record_guard_denies_a_change_to_what_was_approved(
    working: Path, old: str, new: str
) -> None:
    approve(working)
    out = json.loads(record_guard(working, edit(old, new)))
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"


PLAN = "docs/plan/PLAN.md"
PLAN_ROW = """\
## Registrations

### Row 4 — The next unit runs

#### Investigation

Run the next unit on the fixture.

#### Assumptions

A1. The fixture is current. False when its hash differs from the manifest.

#### Expected outcome

The unit writes one ledger row with exit code 0.

#### What each outcome will mean

| Outcome | What it means | Consequence for the plan |
| --- | --- | --- |
| As expected | The unit runs | Row 5 starts |
| Contrary to the expectation | The unit does not run | Row 5 waits |
| Undecided | No run finished | The step is repeated |

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | 20 minutes on this machine, no job | The bound is reached |
| Which fixture is used | Any file under tests/fixtures/ | A new fixture would be needed |
"""


def write_plan(project: Path, status: str = "approved") -> Path:
    path = project / "docs" / "plan" / "PLAN.md"
    path.write_text(f"# Global plan\n\nStatus: {status}\n\n{PLAN_ROW}")
    if status == "approved":
        adopt(project)  # the user signs the plan and the rows that it states
        step_tool(project, "approve", "row", "--row", "4")  # a row that came after the plan
    return path


PARALLEL_STEPS = """\
## Steps

| # | Step | Done when | Kind | Tier | Status | Touches | Blocked by |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3 | The scorer runs | `pytest` passes | exploratory | standard | in progress | `src/pkg/a` | — |
| 4 | The next unit runs | `pytest` passes | exploratory | standard | open | `src/pkg/b` | — |

"""


def test_the_step_gate_and_check_accept_two_rows_in_work_at_once(working: Path) -> None:
    """Two rows whose folders differ are in work together, and neither gate objects (5.1)."""
    approve(working)
    tools = working / "tools"
    (tools / "plan_steps.py").write_text((TOOLS / "plan_steps.py").read_text())
    (working / "docs" / "plan" / "README.md").write_text("# Plan\n\nRows in work at once: 3\n")
    plan = working / "docs" / "plan" / "PLAN.md"
    plan.write_text(f"# Global plan\n\nStatus: approved\n\n{PARALLEL_STEPS}{PLAN_ROW}")
    assert step_tool(working, "approve", "row", "--row", "4").returncode == 0
    refused = step_tool(working, "new", "4", "later", "--from-plan")
    assert refused.returncode == 1 and "the user's approval covers 1" in refused.stdout
    sign_all(working)  # the user signs the cap of three rows that the line states
    started = step_tool(working, "new", "4", "later", "--from-plan")
    assert started.returncode == 0, started.stdout
    assert "In work: 03-scorer.md, 04-later.md" in step_tool(working, "status").stdout
    assert step_tool(working, "check").returncode == 0
    assert phase_gate(working, "src/pkg/b/new.py") == ""

    plan.write_text(plan.read_text().replace("`src/pkg/b`", "`src/pkg`"))
    overlap = step_tool(working, "check")
    assert overlap.returncode == 1 and "both change src/pkg" in overlap.stderr


def new_record_event(project: Path, text: str) -> dict[str, object]:
    return {
        "tool_name": "Write",
        "tool_input": {"file_path": "docs/plan/steps/04-later.md", "content": text},
        "cwd": str(project),
    }


def test_record_guard_allows_a_record_that_an_approved_plan_row_locks(working: Path) -> None:
    """The one approval an agent may write is a lock that the plan itself holds (5.8)."""
    write_plan(working)
    assert step_tool(working, "new", "4", "later", "--from-plan").returncode == 0
    honest = (working / "docs" / "plan" / "steps" / "04-later.md").read_text()
    (working / "docs" / "plan" / "steps" / "04-later.md").unlink()
    assert record_guard(working, new_record_event(working, honest)) == ""


def test_record_guard_denies_a_record_whose_plan_hash_the_plan_does_not_hold(
    working: Path,
) -> None:
    """A forged lock is refused at the guard, not caught later (5.8)."""
    write_plan(working)
    assert step_tool(working, "new", "4", "later", "--from-plan").returncode == 0
    path = working / "docs" / "plan" / "steps" / "04-later.md"
    forged = re.sub(
        r"Locked to plan row 4, [0-9a-f]{16}\.",
        "Locked to plan row 4, " + "0" * 16 + ".",
        path.read_text(),
    )
    path.unlink()
    out = json.loads(record_guard(working, new_record_event(working, forged)))
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_record_guard_denies_an_agent_approving_the_plan(working: Path) -> None:
    """`Status: approved` is the user's, and it locks every registration taken from the plan."""
    write_plan(working, status="draft")
    event: dict[str, object] = {
        "tool_name": "Edit",
        "tool_input": {
            "file_path": PLAN,
            "old_string": "Status: draft",
            "new_string": "Status: approved",
        },
        "cwd": str(working),
    }
    out = json.loads(record_guard(working, event))
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert (
        "the user's approval of the plan" in out["hookSpecificOutput"]["permissionDecisionReason"]
    )

    harmless: dict[str, object] = {
        "tool_name": "Edit",
        "tool_input": {
            "file_path": PLAN,
            "old_string": "The next unit runs",
            "new_string": "The next unit runs on the fixture",
        },
        "cwd": str(working),
    }
    assert record_guard(working, harmless) == ""


@pytest.mark.adversarial
def test_record_guard_denies_the_commands_and_the_file_of_the_users_approvals(
    working: Path,
) -> None:
    """The user approves in the prompt or a terminal, and only the tools write the two files."""
    write_plan(working)
    held, log = "docs/plan/approvals.jsonl", "docs/plan/task-log.jsonl"
    edit_held = {"file_path": held, "old_string": "a", "new_string": "b"}
    events: tuple[dict[str, object], ...] = (
        bash("python3 tools/step_record.py approve breakdown --row 3 --by A"),
        bash("python3 tools/step_record.py approve row --row 4 --by A"),
        bash("python3 tools/step_record.py accept 3"),
        bash("python3 tools/approve.py sign all"),
        bash("python3 tools/approve.py --by A adopt"),
        bash("cd tools && python3 approve.py sign 1"),
        bash("echo '{}' | python3 .claude/hooks/record_approval.py"),
        bash("python3.12 $CLAUDE_PROJECT_DIR/.claude/hooks/record_approval.py < event.json"),
        bash(f"echo '{{}}' >> {held}"),
        bash(f"cp .scratchpad/forged.jsonl {held}"),
        bash(f"git checkout HEAD~1 -- {held}"),
        bash(f"rm {held}"),
        bash(f"echo '{{}}' >> {log}"),
        bash(f"git checkout HEAD~1 -- {log}"),
        bash(f"sed -i '$d' {log}"),
        {"tool_name": "Write", "tool_input": {"file_path": held, "content": "{}\n"}},
        {"tool_name": "Edit", "tool_input": edit_held},
        {"tool_name": "Write", "tool_input": {"file_path": log, "content": ""}},
    )
    for event in events:
        out = json.loads(record_guard(working, event))["hookSpecificOutput"]
        assert out["permissionDecision"] == "deny", event
        assert "python3 tools/" in out["permissionDecisionReason"], event
    for event in (
        bash("python3 tools/approve.py"),
        bash("python3 tools/approve.py check"),
        bash("python3 tools/approve.py ask"),
        bash("python3 tools/approve.py ask 1 3"),
        bash("python3 tools/step_record.py register 3"),
        bash("python3 tools/tasks.py drop 4 --reason 'the method cannot work here'"),
        bash("python3 tools/tasks.py note tests/test_a.py --reason 'the check was wrong'"),
        bash("python3 tools/tasks.py end 2"),
        bash(f"cat {held}"),
        bash(f"git add -- {held} {log}"),
        bash(f"git log -p -- {held}"),
    ):
        assert record_guard(working, event) == "", event


@pytest.mark.adversarial
def test_a_line_of_the_earlier_form_is_text_that_the_guard_lets_pass(working: Path) -> None:
    """`Row approved` and `Breakdown approved` approve nothing now, so nothing guards them."""
    plan = write_plan(working)
    for line in (
        "Row approved: row 4, A, 2026-01-01, 0123456789abcdef",
        "Breakdown approved: row 3, A, 2026-01-01, 0123456789abcdef",
    ):
        given = {
            "file_path": PLAN,
            "old_string": "Status: approved",
            "new_string": f"Status: approved\n{line}",
        }
        event: dict[str, object] = {"tool_name": "Edit", "tool_input": given, "cwd": str(working)}
        assert record_guard(working, event) == "", line
        plan.write_text(plan.read_text().replace("Status: approved", f"Status: approved\n{line}"))
    assert step_tool(working, "new", "4", "later", "--from-plan").returncode == 0
    said = step_tool(working, "check")
    assert said.returncode == 0, said.stderr


def bash(command: str) -> dict[str, object]:
    return {"tool_name": "Bash", "tool_input": {"command": command}}


def write_source() -> dict[str, object]:
    return {"tool_name": "Write", "tool_input": {"file_path": "src/pkg/a.py", "content": "X = 1\n"}}


@pytest.mark.adversarial
def test_record_guard_denies_an_agent_that_approves_or_writes_by_shell(working: Path) -> None:
    for event in (
        edit("Status: draft", "Status: approved"),
        bash("python3 tools/step_record.py approve 3 --by A"),
        bash("python3 tools/step_record.py approve plan --by A"),
        bash("python3 tools/step_record.py accept --by A 3"),
        bash(f"sed -i s/10/6/ {STEP}"),
        bash(f"rm {STEP}"),
    ):
        out = json.loads(record_guard(working, event))
        assert out["hookSpecificOutput"]["permissionDecision"] == "deny", event


@pytest.mark.adversarial
def test_record_guard_reads_a_command_and_not_the_text_of_a_message(working: Path) -> None:
    accept = "python3 tools/step_record.py accept 3"
    for command in (
        f'git commit -m "The user runs: {accept} --by A"',
        f'python3 tools/tickets.py ask 3 "Please run {accept} --by A"',
    ):
        assert record_guard(working, bash(command)) == "", command
    for command in (
        'python3 tools/step_record.py "accept" 3 --by A',
        f'bash -c "{accept} --by A"',
        f"bash <<'EOF'\n{accept} --by A\nEOF",
        f'git commit -m "$({accept} --by A)"',
        f"git commit -m x && {accept} --by A",
        f'echo "not closed; {accept} --by A',
    ):
        out = json.loads(record_guard(working, bash(command)))
        assert out["hookSpecificOutput"]["permissionDecision"] == "deny", command


def test_record_guard_allows_the_draft_the_result_and_the_staging(working: Path) -> None:
    assert record_guard(working, edit("At least 10 of 12", "At least 11 of 12")) == ""
    approve(working)
    for event in (
        edit("## Result\n", "## Result\n\n9 of 12 systems within 0.5 (runs/a.txt).\n"),
        edit("Verdict: —", "Verdict: contradicted"),
        bash(f"git add -- {STEP}"),
        bash("python3 tools/step_record.py status"),
        bash("ls -la docs/plan docs/plan/steps 2>/dev/null"),
        bash("python3 tools/step_record.py new 4 accept-rule --title T"),
        write_source(),
    ):
        assert record_guard(working, event) == "", event


@pytest.mark.adversarial
def test_record_guard_blocks_on_input_that_it_cannot_read(working: Path) -> None:
    for stdin in ("", "not json", '{"tool_name": "Write"}'):
        assert run_hook("guard_step_record.py", working, stdin).returncode == 2


def reevaluate(project: Path) -> dict[str, str]:
    (project / ".claude" / ".reevaluate_gate_state").unlink(missing_ok=True)
    done = run_hook("reevaluate_gate.py", project, json.dumps({"hook_event_name": "Stop"}))
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout) if done.stdout else {}


def test_reevaluate_gate_blocks_a_result_without_analysis(working: Path) -> None:
    assert "register 3" in reevaluate(working)["systemMessage"]
    approve(working)
    assert reevaluate(working) == {}

    record = working / STEP
    record.write_text(
        record.read_text().replace("## Result\n", "## Result\n\n9 of 12 within 0.5.\n")
    )
    out = reevaluate(working)
    assert out["decision"] == "block" and "03-scorer.md" in out["reason"]
    again = run_hook("reevaluate_gate.py", working, json.dumps({"hook_event_name": "Stop"}))
    assert "does not block again" in json.loads(again.stdout)["systemMessage"]

    text = record.read_text().replace("Verdict: —", "Verdict: contradicted")
    text = text.replace("## Amendments", "| 4 | change | 9 of 12 |\n\n## Amendments")
    record.write_text(text)
    assert "The user accepts it" in reevaluate(working)["systemMessage"]


@pytest.mark.adversarial
def test_reevaluate_gate_blocks_an_attempt_that_the_open_record_does_not_report(
    working: Path,
) -> None:
    approve(working)
    (working / "memory").mkdir()
    (working / "memory" / "PROJECT.md").write_text("# Project summary\n")
    (working / "memory" / "attempts.jsonl").write_text("")
    assert reevaluate(working) == {}  # an untracked folder with no entry is not an attempt
    (working / "memory" / "attempts.jsonl").write_text('{"id": "a-1"}\n')
    out = reevaluate(working)
    assert out["decision"] == "block" and "holds no result" in out["reason"]


@pytest.mark.adversarial
def test_reevaluate_gate_judges_a_row_worked_by_hand_in_a_worktree(working: Path) -> None:
    approve(working)
    folder = linked(working)
    assert stop_in(working, folder, "reevaluate_gate.py") == {}
    (folder / "memory").mkdir()
    (folder / "memory" / "attempts.jsonl").write_text('{"goal": "g"}\n')
    commit_all(folder, "an attempt")
    out = stop_in(working, folder, "reevaluate_gate.py")
    assert out["decision"] == "block" and "gained an entry" in out["reason"]

    record = folder / STEP
    record.write_text(record.read_text().replace("## Result\n", "## Result\n\n9 of 12.\n"))
    commit_all(folder, "the result")
    out = stop_in(working, folder, "reevaluate_gate.py")
    assert out["decision"] == "block" and "holds a result" in out["reason"]
    assert stop_in(working, working, "reevaluate_gate.py") == {}


def test_session_start_reports_the_step_records(working: Path) -> None:
    done = run_hook("session_start.py", working, json.dumps({"hook_event_name": "SessionStart"}))
    text = json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "03-scorer.md is draft" in text and "edits in src/ are denied" in text


def test_session_start_names_the_project_when_the_session_is_opened_above_it(
    project: Path,
) -> None:
    def text(cwd: Path) -> str:
        event = json.dumps({"hook_event_name": "SessionStart", "cwd": str(cwd)})
        return run_hook("session_start.py", project, event).stdout

    assert "opened outside of the project" in text(project.parent)
    assert str(project.resolve()) in text(project.parent)
    assert "opened outside of the project" not in text(project)
    assert "opened outside of the project" not in text(project / "docs")


def test_lint_after_edit_leaves_files_outside_the_project_alone(
    project: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    private = tmp_path_factory.mktemp("private") / "a.py"
    inside = project / "a.py"
    for path in (private, inside):
        path.write_text("import os\n")
    event = {"tool_name": "Write", "tool_input": {"file_path": str(private)}}
    assert run_hook("lint_after_edit.py", project, json.dumps(event)).stdout == ""
    event = {"tool_name": "Write", "tool_input": {"file_path": str(inside)}}
    assert run_hook("lint_after_edit.py", project, json.dumps(event)).stdout != ""


# -- update_map.py: the map keeps up with the files that it shows -------------------------


@pytest.fixture
def mapped(tmp_path: Path) -> Path:
    """Make a project with a plan, a first map and no later change."""
    for folder in ("tools", ".claude/hooks"):
        shutil.copytree(
            HOOKS.parent.parent / folder,
            tmp_path / folder,
            ignore=shutil.ignore_patterns("*cache*"),
        )
    (tmp_path / "docs" / "plan" / "steps").mkdir(parents=True)
    (tmp_path / "docs" / "plan" / "PLAN.md").write_text(map_plan("Measure the baseline"))
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


def map_plan(title: str) -> str:
    return (
        "# Global plan\n\nStatus: approved\n\n## Steps\n\n"
        "| # | Step | Done when | Tier | Resource | Status | Branch / PR | Blocked by |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
        f"| 1 | {title} | a test passes | standard | none | open | — | — |\n"
    )


def build_map(project: Path) -> None:
    command = [PYTHON, str(project / "tools" / "notebook.py"), "build"]
    subprocess.run(command, check=True, capture_output=True)


def map_hook(project: Path, event: str, **fields: object) -> dict[str, object]:
    stdin = json.dumps({"hook_event_name": event, **fields})
    done = run_hook("update_map.py", project, stdin)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout) if done.stdout else {}


def test_the_map_is_built_again_when_the_plan_changes(mapped: Path) -> None:
    page = mapped / "docs" / "notebook" / "index.html"
    map_hook(mapped, "PostToolUse")
    assert not page.exists()  # the first build belongs to /plan-project
    build_map(mapped)
    assert map_hook(mapped, "PostToolUse") == {}

    (mapped / "docs" / "plan" / "PLAN.md").write_text(map_plan("Repeat the published value"))
    assert map_hook(mapped, "PostToolUse") == {}
    assert "Repeat the published value" in page.read_text()
    page.write_text("unchanged sources")
    map_hook(mapped, "PostToolUse")
    assert page.read_text() == "unchanged sources"
    assert map_hook(mapped, "Stop") == {}  # nothing is published, so nothing is asked


def test_a_published_map_is_asked_for_once_per_version(mapped: Path) -> None:
    build_map(mapped)
    (mapped / ".local").mkdir()
    (mapped / ".local" / "notebook.json").write_text('{"artifact": "made-up"}')
    assert map_hook(mapped, "Stop")["decision"] == "block"
    assert map_hook(mapped, "Stop") == {}

    (mapped / "docs" / "plan" / "PLAN.md").write_text(map_plan("Repeat the published value"))
    assert map_hook(mapped, "Stop", stop_hook_active=True) == {}
    asked = map_hook(mapped, "Stop")
    assert asked["decision"] == "block"
    assert "plan" in str(asked["reason"]).lower()
    assert map_hook(mapped, "Stop") == {}


def test_a_map_built_after_the_commit_is_named(mapped: Path) -> None:
    build_map(mapped)
    map_hook(mapped, "PostToolUse")
    (mapped / "docs" / "plan" / "PLAN.md").write_text(map_plan("Repeat the published value"))
    user = ["-c", "user.name=t", "-c", "user.email=t@example.org"]
    subprocess.run(["git", "add", "."], cwd=mapped, check=True)
    subprocess.run(["git", *user, "commit", "-qm", "x"], cwd=mapped, check=True)
    told = json.dumps(map_hook(mapped, "PostToolUse"))
    assert "Commit docs/notebook/ too" in told


@pytest.mark.adversarial
def test_the_map_hook_never_breaks_a_turn(mapped: Path) -> None:
    for stdin in ("", "not json"):
        assert run_hook("update_map.py", mapped, stdin).returncode == 0
    build_map(mapped)
    (mapped / ".claude" / ".map_state").write_text("not json")
    (mapped / "memory").mkdir()
    (mapped / "memory" / "runs.jsonl").write_text("broken\n")
    (mapped / "docs" / "plan" / "PLAN.md").write_bytes(b"\xff\xfe")
    assert "decision" not in map_hook(mapped, "Stop")
    shutil.rmtree(mapped / "tools")
    (mapped / "docs" / "plan" / "PLAN.md").write_text("changed")
    assert "decision" not in map_hook(mapped, "Stop")


# -- record_approval.py: the answer `Approve` to the tool's own question is recorded ---------

HELD = Path("docs") / "plan" / "approvals.jsonl"
MARKER = Path(".claude") / ".approval_question"
CHOICE = [{"label": "Approve"}, {"label": "Not yet"}]


def question(project: Path, *which: str) -> str:
    """Return the question that `tools/approve.py ask` prints for what waits in *project*."""
    command = [PYTHON, str(project / "tools" / "approve.py"), "--root", str(project), "ask"]
    done = subprocess.run([*command, *which], capture_output=True, text=True, check=False)
    assert done.returncode == 0 and "\n\n" in done.stdout, done.stdout + done.stderr
    return done.stdout.split("\n\n", 1)[1].strip()


def ask(project: Path, text: str, **changes: object) -> dict[str, object]:
    """Send the question prompt through the hook, as Claude Code does before it is shown."""
    asked = {"question": text, "options": CHOICE, "multiSelect": False}
    event: dict[str, object] = {"hook_event_name": "PreToolUse", "tool_use_id": "p1"}
    event |= {key: changes.pop(key) for key in ("cwd", "tool_use_id") if key in changes}
    more = changes.pop("more", [])
    tool_input = {key: changes.pop(key) for key in ("answers",) if key in changes}
    tool_input["questions"] = [{**asked, **changes}, *more]  # type: ignore[misc]
    done = run_hook("record_approval.py", project, json.dumps({**event, "tool_input": tool_input}))
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout) if done.stdout else {}


def answer(project: Path, text: str, chosen: object, prompt: str = "p1", **more: object) -> str:
    """Send the user's answer through the hook, and return what the agent is told."""
    response = {"answers": {text: chosen}, **more}
    event = {"hook_event_name": "PostToolUse", "tool_use_id": prompt, "tool_response": response}
    done = run_hook("record_approval.py", project, json.dumps(event))
    assert done.returncode == 0, done.stderr
    return done.stdout


@pytest.fixture
def planned(mapped: Path) -> Path:
    plan = mapped / "docs" / "plan" / "PLAN.md"
    plan.write_text(f"# Global plan\n\nStatus: draft\nApproved by: —\n\n{PLAN_ROW}")
    subprocess.run(["git", "config", "user.name", "A. Author"], cwd=mapped, check=True)
    return mapped


def approved(project: Path) -> bool:
    return "\nStatus: approved\n" in (project / "docs" / "plan" / "PLAN.md").read_text()


@pytest.mark.adversarial
def test_only_the_question_that_the_tool_prints_asks_for_an_approval(planned: Path) -> None:
    """The user reads the tool's list, so a question in the agent's words is not shown."""
    text = question(planned)
    assert text.startswith(f"Do you approve what waits for you in {planned.name}? (request ")
    assert "\n1. The plan: docs/plan/PLAN.md as it now reads" in text
    data = {"question": "Which data?", "options": [{"label": "A"}, {"label": "B"}]}
    for denied in (
        ask(planned, text.split(" (request")[0]),
        ask(planned, text.replace("The plan:", "A small change:")),
        ask(planned, text + "\n2. And the merge of every later row"),
        ask(planned, text.replace(planned.name, "another-project")),
        ask(planned, "Is this plan good?"),
        ask(planned, "Do you approve the plan?", options=[{"label": "Yes"}, {"label": "No"}]),
        ask(planned, "Shall I accept task 2 for you?", options=[{"label": "Yes"}, {"label": "No"}]),
        ask(planned, text, multiSelect=True),
        ask(planned, text, options=[{"label": "Yes"}, {"label": "No"}]),
        ask(planned, text, options=[{"label": "Approve"}]),
        ask(planned, text, more=[data]),
        ask(planned, "Which data?", options=data["options"], answers={text: "Approve"}),
    ):
        out = denied["hookSpecificOutput"]
        assert out["permissionDecision"] == "deny"  # type: ignore[index]
        assert "`python3 tools/approve.py ask`" in out["permissionDecisionReason"]  # type: ignore[index]
    assert not (planned / MARKER).exists()
    assert ask(planned, text) == {}
    assert json.loads((planned / MARKER).read_text())["question"] == text


def test_the_answer_approve_records_what_the_question_listed(planned: Path) -> None:
    """The answer reaches the hook from the prompt, and the hook writes the entry."""
    text = question(planned)
    ask(planned, text)
    told = answer(planned, text, "Approve")
    assert "recorded the approval as A. Author" in told, told
    assert approved(planned) and not (planned / MARKER).exists()
    entries = [json.loads(line) for line in (planned / HELD).read_text().splitlines()]
    assert len(entries) == 1 and entries[0]["by"] == "A. Author"
    assert entries[0]["items"][0]["what"] == "plan"
    assert answer(planned, text, "Approve") == "", "the same answer is not recorded twice"
    assert len((planned / HELD).read_text().splitlines()) == 1


@pytest.mark.adversarial
def test_an_answer_that_is_not_a_plain_approve_to_the_open_question_records_nothing(
    planned: Path,
) -> None:
    text = question(planned)
    assert answer(planned, text, "Approve") == "", "no question was shown"
    ask(planned, text)
    assert answer(planned, text, "Not yet") == ""
    assert answer(planned, "Another question", "Approve") == ""
    assert "not to the last prompt" in answer(planned, text, "Approve", prompt="p2")
    ask(planned, text)
    notes = {text: {"notes": "yes, but without row 1"}}
    assert "came with a note" in answer(planned, text, "Approve", annotations=notes)
    ask(planned, text)
    assert "came with a note" in answer(planned, text, "Approve", afkTimeoutMs=0)
    ask(planned, text)
    plan = planned / "docs" / "plan" / "PLAN.md"
    plan.write_text(plan.read_text().replace("The unit writes one", "The unit may write no"))
    assert "changed while the question was open" in answer(planned, text, "Approve")
    for stdin in ("", "not json", '{"hook_event_name": "PostToolUse", "tool_response": "x"}'):
        assert run_hook("record_approval.py", planned, stdin).returncode == 0
    assert not approved(planned) and not (planned / HELD).exists()


def test_the_settings_send_the_question_and_its_answer_to_the_hook() -> None:
    settings = json.loads((HOOKS.parent / "settings.json").read_text())
    for event in ("PreToolUse", "PostToolUse"):
        asked = [h for h in settings["hooks"][event] if h.get("matcher") == "AskUserQuestion"]
        assert "record_approval.py" in json.dumps(asked), event
    ignored = (HOOKS.parent.parent / ".gitignore").read_text()
    assert str(MARKER) in ignored


def test_other_questions_are_not_held_to_the_fixed_words(planned: Path) -> None:
    plain = [{"label": "Yes"}, {"label": "No"}]
    for text in ("Start the planar relaxation?", "Download the plant data?", "Run the long job?"):
        assert ask(planned, text, options=plain) == {}, text
    assert ask(planned, "Which colors?", options=plain, multiSelect=True) == {}
    for text in ("Do you approve the plan?", "Is the plan ready to approve?"):
        assert ask(planned, text, options=plain) != {}, text
    assert ask(planned, "Run the long job?") != {}, (
        "the option `Approve` belongs to the tool's question"
    )


# -- a session opened in the folder around the project -------------------------------------


def nested_project(outer: Path) -> Path:
    """Make a project inside *outer* with the hooks, the settings and the tools of this one."""
    project = outer / "proj"
    for folder in (".claude", "tools"):
        shutil.copytree(
            HOOKS.parent.parent / folder, project / folder, ignore=shutil.ignore_patterns("*cache*")
        )
    (project / "docs" / "plan" / "frozen").mkdir(parents=True)
    (project / "docs" / "plan" / "frozen" / "x.yaml").write_text("a: 1\n")
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    return project


def run_in(session: Path, hook: Path, event: Mapping[str, object]) -> str:
    """Run *hook* as a session opened in *session* runs it, with no settings of the user."""
    env = {k: v for k, v in os.environ.items() if k not in ("UNFREEZE", "CLAUDE_CONFIG_DIR")}
    env.update(CLAUDE_PROJECT_DIR=str(session), HOME=str(session.parent / "home"))
    done = subprocess.run(
        [PYTHON, str(hook)],
        input=json.dumps({**event, "cwd": str(session)}),
        cwd=session,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout + done.stderr + f"\nexit {done.returncode}"


def expected_hooks(project: Path) -> int:
    """Count the pairs of an event and a hook file that the project's settings wire."""
    settings = json.loads((project / ".claude" / "settings.json").read_text())
    return len(
        {
            (event, Path(hook["args"][0]).name)
            for event, groups in settings["hooks"].items()
            for group in groups
            for hook in group["hooks"]
        }
    )


@pytest.mark.adversarial
def test_a_guard_run_from_the_folder_around_its_project_still_guards_it(tmp_path: Path) -> None:
    """A guard finds its project from its own place when the session is one folder up."""
    outer = tmp_path / "outer"
    project = nested_project(outer)
    frozen = str(project / "docs" / "plan" / "frozen" / "x.yaml")
    event = {"tool_name": "Write", "tool_input": {"file_path": frozen, "content": "a: 2\n"}}
    out = run_in(outer, project / ".claude" / "hooks" / "guard_frozen.py", event)
    assert "exit 2" in out or '"permissionDecision": "deny"' in out, out
    beside = outer / "other" / "docs" / "plan" / "frozen" / "x.yaml"
    event = {"tool_name": "Write", "tool_input": {"file_path": str(beside), "content": "b\n"}}
    out = run_in(outer, project / ".claude" / "hooks" / "guard_frozen.py", event)
    assert out.strip() == "exit 0", out


@pytest.mark.adversarial
def test_session_start_counts_the_hooks_of_the_project_that_the_session_loads(
    tmp_path: Path,
) -> None:
    """The first lines of a session say how many of the project's hooks are wired (4.6)."""
    outer = tmp_path / "outer"
    project = nested_project(outer)
    hook = project / ".claude" / "hooks" / "session_start.py"
    wanted = expected_hooks(project)
    start = {"hook_event_name": "SessionStart"}

    out = run_in(project, hook, start)
    assert f"Hooks: {wanted} of {wanted} of this project's hooks" in out, out
    assert "8 of 8 of its denied commands" in out

    out = run_in(outer, hook, start)
    assert f"Hooks: 0 of {wanted} of this project's hooks" in out, out
    assert "0 of 8 of its denied commands" in out and "guard_frozen.py" in out
    assert "tools/outer_folder.py install" in out

    installed = subprocess.run(
        [PYTHON, str(project / "tools" / "outer_folder.py"), "install"],
        cwd=outer,
        capture_output=True,
        text=True,
        check=False,
    )
    assert installed.returncode == 0, installed.stdout + installed.stderr
    out = run_in(outer, hook, start)
    assert f"Hooks: {wanted} of {wanted} of this project's hooks" in out, out
    assert "8 of 8 of its denied commands" in out

    settings = outer / ".claude" / "settings.json"
    loaded = json.loads(settings.read_text())
    removed = loaded["hooks"].pop("Stop")
    fewer = wanted - sum(len(group["hooks"]) for group in removed)
    settings.write_text(json.dumps(loaded))
    out = run_in(outer, hook, start)
    assert f"Hooks: {fewer} of {wanted} of this project's hooks" in out, out
    assert "stop_gate.py (Stop)" in out and "guard_frozen.py" not in out.split("Missing")[-1]


def test_claude_md_names_the_line_that_session_start_prints() -> None:
    """The instructions tell the agent which line shows that the hooks run."""
    root = HOOKS.parent.parent
    claude = root / "CLAUDE.md"
    text = (claude if claude.is_file() else root / "CLAUDE.md.jinja").read_text()
    assert "`Hooks: N of N of this project's hooks`" in text
    source = (HOOKS / "_common.py").read_text()
    assert "of this project's hooks" in source


@pytest.mark.adversarial
def test_each_guard_does_with_unreadable_input_what_its_documentation_says(project: Path) -> None:
    """The frozen and step-record guards block; the phase gate, which protects no result, allows."""
    for name in ("guard_frozen.py", "guard_step_record.py"):
        done = run_hook(name, project, "not json")
        assert done.returncode == 2 and "could not read its input" in done.stderr, name
    assert run_hook("guard_phase.py", project, "not json").returncode == 0
    for name, words in (
        ("guard_frozen.py", "Blocks on input that it cannot read"),
        ("guard_step_record.py", "Blocks on input that it cannot read"),
        ("guard_phase.py", "Allows input that it cannot read"),
    ):
        row = [ln for ln in CHECKS_TABLE.splitlines() if f"`{name}`" in ln]
        assert row and words in row[0], name


# The table of every hook and check and its effect (change-scope.md 3.6).
CHECKS_TABLE = (HOOKS.parent.parent / "docs" / "rules" / "change-scope.md").read_text()


def test_an_owner_who_types_the_approval_is_sent_to_the_question_prompt(working: Path) -> None:
    """The refusal and rule 5.0 name the route for a typed instruction to approve the plan."""
    write_plan(working, status="draft")
    event: dict[str, object] = {
        "tool_name": "Write",
        "tool_input": {"file_path": PLAN, "content": "# Global plan\n\nStatus: approved\n"},
        "cwd": str(working),
    }
    out = json.loads(record_guard(working, event))
    reason = out["hookSpecificOutput"]["permissionDecisionReason"]
    assert "typed instruction" in reason and "`python3 tools/approve.py ask`" in reason, reason
    assert "A line that an agent writes approves nothing" in reason
    rule = (HOOKS.parent.parent / "docs" / "rules" / "sequencing.md").read_text()
    assert "typed instruction" in rule


SETUP_PLAN = """\
# Global plan

Status: approved

## Steps

| # | Step | Done when | Kind | Tier | Tests | Resource | Status | Branch / PR | Blocked by |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | CI runs the subset | `python3 tools/local_ci.py` passes | setup | — | the workflow \
| none | open | — | — |
"""


@pytest.mark.adversarial
def test_stop_gate_asks_no_review_while_a_setup_row_is_in_work(project: Path) -> None:
    """A setup row needs lint and its done-condition (change-scope.md 3.2); others need review."""
    (project / "tools").mkdir()
    for name in ("step_record.py", "approvals.py", "tasks.py", "plan_steps.py"):
        (project / "tools" / name).write_text((TOOLS / name).read_text())
    (project / "docs" / "plan" / "PLAN.md").write_text(SETUP_PLAN)
    adopt(project)  # the user signs the plan that the text states as approved
    assert step_tool(project, "new", "1", "ci", "--from-plan").returncode == 0
    (project / "src" / "pkg" / "a.py").write_text("X = 1\n")

    out = stop(project)
    assert "decision" not in out and "setup row" in out["systemMessage"]

    record = project / "docs" / "plan" / "steps" / "01-ci.md"
    record.write_text(record.read_text().replace("## Result\n", "## Result\n\n```\nok\n```\n"))
    assert step_tool(project, "done", "1").returncode == 0
    out = stop(project)
    assert "decision" not in out and "setup row" in out["systemMessage"], "it is not committed yet"

    commit_all(project, "the setup row")
    (project / "src" / "pkg" / "a.py").write_text("X = 2\n")
    assert stop(project)["decision"] == "block", "work after the setup row is not the setup row's"


def commit_all(folder: Path, message: str) -> None:
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
    subprocess.run([*git, "add", "."], cwd=folder, check=True)
    subprocess.run([*git, "commit", "-qm", message], cwd=folder, check=True)


def linked(project: Path, name: str = "by-hand") -> Path:
    """Commit the project, and return a linked worktree for a row that is worked by hand."""
    (project / ".gitignore").write_text(".claude/\n")
    commit_all(project, "start")
    folder = project / ".claude" / "worktrees" / name
    subprocess.run(
        ["git", "worktree", "add", "-q", "-b", name, str(folder)], cwd=project, check=True
    )
    return folder


def stop_in(project: Path, folder: Path, hook: str = "stop_gate.py") -> dict[str, str]:
    """Run a Stop hook of the lead's session while its shell stands in *folder*."""
    done = run_hook(hook, project, json.dumps({"hook_event_name": "Stop", "cwd": str(folder)}))
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout) if done.stdout else {}


@pytest.mark.adversarial
def test_stop_gate_asks_a_review_of_a_row_worked_by_hand_in_a_worktree(project: Path) -> None:
    (project / "src" / "pkg" / "a.py").write_text("X = 1\n")
    folder = linked(project)
    assert stop_in(project, folder) == {}
    (folder / "src" / "pkg" / "b.py").write_text("Y = 1\n")
    commit_all(folder, "the row")
    blocked = stop_in(project, folder)
    assert blocked["decision"] == "block" and "src/pkg/b.py" in blocked["reason"]
    assert str(folder) in blocked["reason"], "the message says which checkout it means"
    assert "decision" not in stop_in(project, folder), "it blocks once per state"
    assert stop_in(project, project) == {}, "the lead's own checkout has nothing to review"

    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
    said = subprocess.run(
        [PYTHON, str(HOOKS / "stop_gate.py"), "--state"],
        cwd=folder,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "src/pkg/b.py" in said and said.split()[1] in blocked["reason"]
    (folder / "docs" / "reviews").mkdir(parents=True, exist_ok=True)
    (folder / "docs" / "reviews" / "r.md").write_text(said)
    commit_all(folder, "a record that the author wrote")
    assert "does not block again" in stop_in(project, folder)["systemMessage"], "not cleared"
    filed = filing.file_review(folder, by="agent-8", lead=project)
    assert filed.returncode == 0, filed.stdout + filed.stderr
    commit_all(folder, "the review")
    assert stop_in(project, folder) == {}

    (project / "src" / "pkg" / "a.py").write_text("X = 2\n")
    assert "src/pkg/a.py" in stop_in(project, folder)["reason"], "the lead is still judged"


def compact(project: Path, session: str = "s1", source: str = "compact") -> str:
    """Run SessionStart as Claude Code runs it after a compaction, and return what it adds."""
    event = {"hook_event_name": "SessionStart", "source": source, "session_id": session}
    done = run_hook("session_start.py", project, json.dumps(event))
    assert done.returncode == 0, done.stderr
    return str(json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"])


COUNTS = ".local/compactions.json"
DECISIONS = (
    "\n## Open decisions\n\n| Decision | Blocks step | Needed by | Answer |\n"
    "| --- | --- | --- | --- |\n"
    "| May the step skip the two systems without a reference? | 3 | Row 4 | — |\n"
    "| Which units does the table use? | 3 | Row 3 | kcal/mol, from the paper |\n"
)


@pytest.fixture
def in_work(working: Path) -> Path:
    """A project whose step record 3 is approved and open, with an attempt and two decisions."""
    approve(working)
    plan = working / "docs" / "plan" / "PLAN.md"
    plan.write_text(plan.read_text() + DECISIONS)
    (working / "memory").mkdir()
    entry = {
        "id": "a-7",
        "outcome": "failed",
        "goal": "Run all 12 systems",
        "lesson": "Start small",
    }
    (working / "memory" / "attempts.jsonl").write_text(json.dumps(entry) + "\n")
    return working


def test_the_first_compaction_restores_the_registration_and_counts_one(in_work: Path) -> None:
    text = compact(in_work)
    assert "Registration of docs/plan/steps/03-scorer.md" in text
    assert "At least 10 of 12 systems within 0.5." in text  # the expected outcome
    assert "a-7 [failed] Run all 12 systems Lesson: Start small" in text
    assert "May the step skip the two systems" in text
    assert "Which units does the table use?" not in text  # it has an answer
    assert "/record-attempt" in text and "handoff.md" not in text.split("Phase:")[0]
    assert "a fresh session should continue" not in text
    assert json.loads((in_work / COUNTS).read_text()) == {"s1 03-scorer.md": 1}


def test_the_second_compaction_ends_with_the_handoff(in_work: Path) -> None:
    compact(in_work)
    text = compact(in_work)
    assert "compaction 2 of this session" in text
    assert text.rstrip().endswith(
        '"This session was compacted 2 times in step 3, so a fresh session should continue '
        'the step from docs/plan/handoff.md."'
    ), text[-400:]
    assert "a fresh session should continue" not in compact(in_work, session="s2")


def test_a_startup_adds_nothing_about_a_compaction(in_work: Path) -> None:
    for source in ("startup", "resume", "clear"):
        text = compact(in_work, source=source)
        assert "The conversation was compacted" not in text, source
        assert "Registration of" not in text, source
    assert not (in_work / COUNTS).exists()


def test_a_compaction_with_no_record_in_work_adds_nothing(working: Path) -> None:
    """The record of the fixture is a draft, so no step is in work."""
    assert compact(working) == compact(working, source="startup")
    assert not (working / COUNTS).exists()


@pytest.mark.adversarial
def test_a_long_registration_stays_under_the_limit_and_names_the_cut(working: Path) -> None:
    record = working / STEP
    long = "Run the scorer on 12 systems. " + "The detail of one system. " * 900
    record.write_text(record.read_text().replace("Run the scorer on 12 systems.", long))
    approve(working)
    (working / "memory").mkdir()
    lesson = "x" * 3000
    lines = [
        {"id": f"a-{i}", "outcome": "failed", "goal": "g" * 500, "lesson": lesson}
        for i in range(40)
    ]
    (working / "memory" / "attempts.jsonl").write_text("".join(json.dumps(e) + "\n" for e in lines))
    compact(working)
    text = compact(working)
    assert len(text) < 10_000, len(text)
    assert "more characters are not shown here; see docs/plan/steps/03-scorer.md" in text
    assert "a-39 [failed]" in text and "a-34 [failed]" not in text
    assert text.rstrip().endswith('docs/plan/handoff.md."')


def test_a_record_without_a_registration_is_restored_by_its_done_condition(
    working: Path,
) -> None:
    """A record with no registration parts, such as a short record, shows its done-condition."""
    (working / "tools" / "plan_steps.py").write_text((TOOLS / "plan_steps.py").read_text())
    (working / "docs" / "plan" / "PLAN.md").write_text(
        "# Global plan\n\nStatus: approved\n\n## Steps\n\n"
        "| # | Step | Done when | Tier | Status | Blocked by |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| 3 | The scorer runs | `make score` exits 0 | standard | in progress | — |\n"
    )
    record = working / STEP
    text = record.read_text().replace("Status: draft", "Status: approved", 1)
    start, end = text.index("### Investigation"), text.index("## Result")
    record.write_text(text[:start] + text[end:])
    sign_record(working, record.name)  # the user approved the record as it now reads
    out = compact(working)
    assert "03-scorer.md (Step 3: The scorer runs) has no registration" in out, out[-600:]
    assert "Done when: `make score` exits 0" in out


def verify_gate(project: Path, **event: object) -> dict[str, str]:
    done = run_hook("verify_gate.py", project, json.dumps({"hook_event_name": "Stop", **event}))
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout) if done.stdout else {}


@pytest.fixture
def verified(working: Path) -> Path:
    """A project in the implementation phase whose verify tool answers from a file."""
    (working / "tools" / "verify.py").write_text(
        "import pathlib, sys\n"
        "assert sys.argv[1:] == ['--fast']\n"
        "with open('.git/calls', 'a') as calls:\n    calls.write('x')\n"
        "text = pathlib.Path('src/pkg/a.py').read_text()\n"
        "print('uv could not run' if 'absent' in text else 'FAIL  unit')\n"
        "sys.exit('good' not in text)\n"
    )
    return working


def calls(project: Path) -> int:
    path = project / ".git" / "calls"
    return len(path.read_text()) if path.exists() else 0


def test_verify_gate_runs_once_per_state_and_blocks_a_failure_once(verified: Path) -> None:
    source = verified / "src" / "pkg" / "a.py"
    source.write_text("X = 'good'\n")
    assert verify_gate(verified) == {} and calls(verified) == 0, "nothing is committed yet"
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
    subprocess.run([*git, "add", "."], cwd=verified, check=True)
    subprocess.run([*git, "commit", "-qm", "one"], cwd=verified, check=True)
    assert verify_gate(verified) == {} and calls(verified) == 0, "nothing changed"

    source.write_text("X = 'good, and changed'\n")
    assert verify_gate(verified) == {} and calls(verified) == 1
    assert verify_gate(verified) == {} and calls(verified) == 1, "the same state is not run again"

    source.write_text("X = 'bad'\n")
    assert verify_gate(verified, stop_hook_active=True) == {}
    blocked = verify_gate(verified)
    assert blocked["decision"] == "block" and "FAIL  unit" in blocked["reason"]
    again = verify_gate(verified)
    assert "decision" not in again and "fails on this state" in again["systemMessage"]

    source.write_text("X = 'absent'\n")
    assert "not-verified" in verify_gate(verified)["systemMessage"]


def test_verify_gate_judges_what_was_committed(verified: Path) -> None:
    source = verified / "src" / "pkg" / "a.py"
    source.write_text("X = 'good'\n")
    (verified / ".gitignore").write_text(".claude/\n")
    commit_all(verified, "one")
    run_hook("session_start.py", verified, json.dumps({"source": "startup"}))
    source.write_text("X = 'bad'\n")
    commit_all(verified, "the first turn commits a failing state")
    assert verify_gate(verified)["decision"] == "block"
    again = verify_gate(verified)
    assert "decision" not in again and "fails on this state" in again["systemMessage"]
    assert calls(verified) == 1

    source.write_text("X = 'bad in another way'\n")
    assert verify_gate(verified)["decision"] == "block"
    commit_all(verified, "the failing state")
    assert "fails on this state" in verify_gate(verified)["systemMessage"]
    assert calls(verified) == 2, "the commit holds the state that was judged"

    source.write_text("X = 'good again'\n")
    commit_all(verified, "the correction")
    assert verify_gate(verified) == {} and calls(verified) == 3
    assert verify_gate(verified) == {} and calls(verified) == 3
    (verified / "notes.md").write_text("text\n")
    commit_all(verified, "no watched file")
    assert verify_gate(verified) == {} and calls(verified) == 3


def test_verify_gate_judges_the_commits_of_a_worktree(verified: Path) -> None:
    (verified / "src" / "pkg" / "a.py").write_text("X = 'good'\n")
    folder = linked(verified)
    assert verify_gate(verified, cwd=str(folder)) == {} and calls(verified) == 0
    (folder / ".git-calls").touch()
    (folder / "src" / "pkg" / "a.py").write_text("X = 'bad'\n")
    commit_all(folder, "the row")
    assert verify_gate(verified, cwd=str(folder))["decision"] == "block"


def test_verify_gate_waits_for_the_implementation_phase(verified: Path) -> None:
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
    subprocess.run([*git, "add", "."], cwd=verified, check=True)
    subprocess.run([*git, "commit", "-qm", "one"], cwd=verified, check=True)
    (verified / "src" / "pkg" / "a.py").write_text("X = 'bad'\n")
    (verified / ".local" / "environment.json").unlink()
    assert verify_gate(verified) == {} and calls(verified) == 0


# -- a guard that cannot run -----------------------------------------------------------------

RESULT_GUARDS = {"guard_frozen.py", "guard_checks.py", "guard_step_record.py", "guard_proof.py"}


def claude_code_blocks(hook: Mapping[str, object], done: subprocess.CompletedProcess[str]) -> bool:
    """Apply the rule of Claude Code to one finished ``PreToolUse`` hook.

    Exit code 2 blocks the call, and so does a denial on standard output with exit code 0.
    Any other exit code is a failure, and the call goes ahead after it unless the settings
    give the hook ``"onFailure": "block"`` (https://code.claude.com/docs/en/hooks).
    """
    if done.returncode == 0:
        return '"permissionDecision": "deny"' in done.stdout
    return done.returncode == 2 or hook.get("onFailure") == "block"


def write_is_blocked(project: Path) -> bool:
    """Run the hooks of the project's settings on a harmless Write, as Claude Code does."""
    settings = json.loads((project / ".claude" / "settings.json").read_text())
    event = {"tool_name": "Write", "tool_input": {"file_path": "notes.txt", "content": "x"}}
    blocked = False
    for group in settings["hooks"]["PreToolUse"]:
        if "Write" not in group["matcher"].split("|"):
            continue
        for hook in group["hooks"]:
            done = subprocess.run(
                [PYTHON, str(project / ".claude" / "hooks" / Path(hook["args"][0]).name)],
                input=json.dumps(event),
                cwd=project,
                env={**os.environ, "CLAUDE_PROJECT_DIR": str(project)},
                capture_output=True,
                text=True,
                check=False,
            )
            blocked |= claude_code_blocks(hook, done)
    return blocked


def test_the_guards_of_a_result_are_the_hooks_that_block_when_they_fail() -> None:
    settings = json.loads((HOOKS.parent / "settings.json").read_text())
    blocking = {
        (event, Path(hook["args"][0]).name)
        for event, groups in settings["hooks"].items()
        for group in groups
        for hook in group["hooks"]
        if hook.get("onFailure") == "block"
    }
    assert blocking == {("PreToolUse", name) for name in RESULT_GUARDS}


@pytest.mark.adversarial
@pytest.mark.parametrize(
    ("file", "fault"),
    [
        ("_common.py", "\nimport a_module_that_does_not_exist\n"),
        ("_shell.py", "\ndef (:\n"),
        ("guard_frozen.py", "\ndef (:\n"),
    ],
    ids=["a shared module cannot be imported", "a shared module cannot be read", "one guard"],
)
def test_a_write_is_blocked_when_a_guard_of_a_result_cannot_load(
    file: str, fault: str, project: Path
) -> None:
    """A guard that did not run has not shown that the call is safe (4.6)."""
    for folder in (".claude", "tools"):
        shutil.copytree(
            HOOKS.parent.parent / folder, project / folder, ignore=shutil.ignore_patterns("*cache*")
        )
    assert not write_is_blocked(project)
    with (project / ".claude" / "hooks" / file).open("a") as broken:
        broken.write(fault)
    assert write_is_blocked(project)
