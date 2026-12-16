"""Compare the research map with its sources during a working session, with the hook and without.

Usage: python3 try_map.py <generated project with a plan and a built map>

The project is copied, and the copy is changed. After each action the script asks whether the
page on disk equals a page that is built at that moment.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RUNS = "tools/runs.py"
ACTIONS = [
    ("A run is planned", [RUNS, "plan", "Time the baseline", "--step", "1", "--where", "here", "--cost", "5 minutes"]),
    ("The run starts", [RUNS, "start", "R1"]),
    ("The run ends", [RUNS, "finish", "R1", "--outcome", "done", "--cost", "4 minutes", "--result", "It took 4 s.", "--evidence", "README.md"]),
    ("The plan changes", None),
    ("A question is answered, and no file changes", []),
]


def run(project: Path, *args: str) -> str:
    done = subprocess.run([sys.executable, *args], cwd=project, capture_output=True, text=True, check=True)
    return done.stdout


def hook(project: Path, event: str) -> str:
    """Run the command of the settings for update_map.py, as Claude Code runs it."""
    settings = json.loads((project / ".claude" / "settings.json").read_text())
    for group in settings["hooks"][event]:
        for entry in group["hooks"]:
            if any("update_map.py" in arg for arg in entry["args"]):
                args = [a.replace("${CLAUDE_PROJECT_DIR}", str(project)) for a in entry["args"]]
                done = subprocess.run(
                    [entry["command"], *args],
                    input=json.dumps({"hook_event_name": event, "tool_name": "Bash"}),
                    env={**os.environ, "CLAUDE_PROJECT_DIR": str(project)},
                    capture_output=True,
                    text=True,
                    check=True,
                )
                return done.stdout
    raise SystemExit(f"the settings hold no update_map.py under {event}")


def current(project: Path) -> bool:
    run(project, "tools/notebook.py", "build", "--out", "docs/notebook/fresh.html")
    fresh = project / "docs" / "notebook" / "fresh.html"
    same = fresh.read_text() == (project / "docs" / "notebook" / "index.html").read_text()
    fresh.unlink()
    return same


def session(source: Path, with_hook: bool) -> list[str]:
    results = []
    with tempfile.TemporaryDirectory() as folder:
        project = Path(folder).resolve() / "project"
        shutil.copytree(source, project, ignore=shutil.ignore_patterns(".venv"))
        (project / ".local").mkdir(exist_ok=True)
        (project / ".local" / "notebook.json").write_text('{"artifact": "made-up"}')
        for name in ("plan_map.py", "notebook.py"):
            run(project, f"tools/{name}", "build")
        if with_hook:
            hook(project, "PostToolUse")
            hook(project, "Stop")
        for _, action in ACTIONS:
            if action is None:
                plan = project / "docs" / "plan" / "PLAN.md"
                plan.write_text(plan.read_text().replace("| open |", "| in progress |", 1))
            elif action:
                run(project, *action)
            text = ""
            if with_hook:
                start = time.perf_counter()
                hook(project, "PostToolUse")
                text = f" ({time.perf_counter() - start:.2f} s)"
            text = ("current" if current(project) else "BEHIND") + text
            if with_hook:
                text += ", publish asked" if "block" in hook(project, "Stop") else ", nothing asked"
            results.append(text)
    return results


def main() -> None:
    source = Path(sys.argv[1]).resolve()
    print("| After | Without the hook | With the hook |\n| --- | --- | --- |")
    for (name, _), old, new in zip(ACTIONS, session(source, False), session(source, True)):
        print(f"| {name} | {old} | {new} |")


if __name__ == "__main__":
    main()
