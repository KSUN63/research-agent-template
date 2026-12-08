"""Diagnostic tests of the memory index and the handoff line of the SessionStart hook.

Run from the repository root:

    uvx pytest diagnostics/memory-separation/test_memory_index.py -q
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[2] / "template" / ".claude" / "hooks" / "session_start.py"


def start(project: Path) -> str:
    done = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps({"hook_event_name": "SessionStart"}),
        cwd=project,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(project)},
        capture_output=True,
        text=True,
        check=True,
    )
    return str(json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"])


@pytest.fixture
def project(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "docs" / "plan").mkdir(parents=True)
    return tmp_path


def test_an_empty_project_says_that_no_memory_exists_yet(project: Path) -> None:
    context = start(project)
    assert "memory is in these files of the repository: none yet." in context
    assert "handoff.md exists" not in context


def test_the_index_lists_only_the_files_that_exist_in_a_fixed_order(project: Path) -> None:
    (project / "CLAUDE.md").write_text("# x\n\n## The end goal\n\n> Goal G holds.\n")
    (project / "docs" / "plan" / "adoption.md").write_text("# Adoption\n")
    (project / "memory").mkdir()
    (project / "memory" / "feedback.jsonl").write_text("")
    context = start(project)
    assert (
        "memory is in these files of the repository: CLAUDE.md, docs/plan/adoption.md, "
        "memory/feedback.jsonl." in context
    )
    assert "End goal of this project: Goal G holds." in context


def test_a_handoff_is_announced_before_the_rest_and_disappears_with_the_file(
    project: Path,
) -> None:
    handoff = project / "docs" / "plan" / "handoff.md"
    handoff.write_text("# Handoff\n")
    context = start(project)
    assert context.index("handoff.md exists") < context.index("Review records so far")
    assert context.index("Phase:") < context.index("handoff.md exists")
    handoff.unlink()
    assert "handoff.md exists" not in start(project)
