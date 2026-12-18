#!/usr/bin/env python3
"""PostToolUse and Stop: keep the research map in step with the files that it shows.

After each tool call that may have changed a file, the hook compares a hash of the plan, the
step records, the attempts and the runs with the hash at the last build, and builds both pages
again when they differ. The map must exist: the first build belongs to ``/onboard``, or to
``/plan-project`` in a project set up before ``/onboard`` drew the path.

A hook cannot publish. When the project has a published map (``.local/notebook.json``) and the
pages differ from those of the last request, the Stop event blocks once and asks the agent to
publish them. It asks once for each state of the pages.

The map protects no result, so this hook fails open.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from _common import BadEvent, context, emit, git, project_dir, read_event, state_of

MARKER = Path(".claude") / ".map_state"
PAGES = ["docs/notebook/index.html", "docs/notebook/plan.html"]
PUBLISHED = Path(".local") / "notebook.json"
STEPS = "docs/plan/steps"
SOURCES = [
    "CLAUDE.md",
    "docs/plan/PLAN.md",
    "docs/plan/README.md",
    "memory/attempts.jsonl",
    "memory/runs.jsonl",
]


def read_json(path: Path) -> dict[str, Any]:
    """Return the object that *path* holds, or an empty one when it holds none."""
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def build(root: Path) -> str:
    """Build both pages, and return what the tools could not show."""
    problems = []
    for name in ("plan_map.py", "notebook.py"):  # the research map links to the plan page
        command = [sys.executable, str(root / "tools" / name), "--root", str(root), "build"]
        try:
            done = subprocess.run(
                command, cwd=root, capture_output=True, text=True, timeout=10, check=False
            )
        except (OSError, subprocess.SubprocessError) as exc:
            problems.append(f"{name} did not run: {exc!r}")
            continue
        if done.stderr.strip():
            problems.append(done.stderr.strip()[:800])
    return "\n".join(problems)


def main() -> None:
    try:
        event = read_event()
    except BadEvent:
        return
    root = project_dir(event)
    if not (root / PAGES[0]).is_file():
        return
    steps = [p.relative_to(root).as_posix() for p in (root / STEPS).glob("*.md")]
    marker = read_json(root / MARKER)
    sources = state_of(root, [*SOURCES, *steps])
    stopping = event.get("hook_event_name") == "Stop"

    if marker.get("sources") != sources:
        before = state_of(root, PAGES)
        marker["problems"] = build(root)
        marker["sources"] = sources
        (root / MARKER).write_text(json.dumps(marker), encoding="utf-8")
        committed = git(root, "status", "--porcelain", "--", *SOURCES, STEPS) == ""
        if not stopping and committed and state_of(root, PAGES) != before:
            context(
                "PostToolUse",
                "The research map was built again after its sources were committed. Commit "
                "docs/notebook/ too, so that the working tree is clean before a run.",
            )

    pages = state_of(root, PAGES)
    if not stopping or event.get("stop_hook_active") or marker.get("asked") == pages:
        return
    if not read_json(root / PUBLISHED).get("artifact"):
        return
    marker["asked"] = pages
    (root / MARKER).write_text(json.dumps(marker), encoding="utf-8")
    problems = marker.get("problems")
    emit(
        {
            "decision": "block",
            "reason": "The research map changed, and the user reads its published copy. Publish "
            "both pages to the Artifact that .local/notebook.json names, as /notebook section 2 "
            "states, and tell the user in one line. When this version is already published, or "
            "this session has no tool that publishes, finish without it and say which. This "
            "hook asks once for each version."
            + (f"\n\nThe build reported this, for the user:\n{problems}" if problems else ""),
        }
    )


if __name__ == "__main__":
    main()
