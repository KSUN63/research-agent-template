"""Approve a plan through the question prompt, with two projects in one outer folder.

Usage: python3 try_approval.py <generated project with a draft plan>

Two copies of the project are put into one outer folder, which `tools/outer_folder.py` sets up.
The hooks are started with the commands from the settings of the outer folder, as Claude Code
starts them. No real question prompt is shown: the script sends the events that it would send.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def send(outer: Path, event: dict[str, object]) -> str:
    """Run every hook of the outer settings that matches the event, and return the output."""
    settings = json.loads((outer / ".claude" / "settings.json").read_text())
    output = ""
    for group in settings["hooks"][event["hook_event_name"]]:
        if str(event["tool_name"]) not in group.get("matcher", "").split("|"):
            continue
        for hook in group["hooks"]:
            done = subprocess.run(
                ["sh", "-c", hook["command"]],
                input=json.dumps({**event, "cwd": str(outer)}),
                env={**os.environ, "CLAUDE_PROJECT_DIR": str(outer)},
                capture_output=True,
                text=True,
                check=True,
            )
            output += done.stdout
    return output


def prompt(outer: Path, text: str, chosen: str) -> str:
    labels = ("Approve the plan", "Change something", "Not yet")
    questions = [{"question": text, "options": [{"label": x} for x in labels]}]
    common = {"tool_name": "AskUserQuestion", "tool_input": {"questions": questions}}
    common["tool_use_id"] = "p1"
    before = send(outer, {"hook_event_name": "PreToolUse", **common})
    if '"deny"' in before:
        return "question refused"
    response = {"questions": questions, "answers": {text: chosen}}
    after = send(outer, {"hook_event_name": "PostToolUse", **common, "tool_response": response})
    return json.loads(after)["hookSpecificOutput"]["additionalContext"] if after else "nothing said"


def main() -> None:
    source = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as folder:
        outer = Path(folder).resolve()
        for name in ("first", "second"):
            shutil.copytree(source, outer / name, ignore=shutil.ignore_patterns(".venv"))
            tool = [sys.executable, "tools/outer_folder.py", "install"]
            subprocess.run(tool, cwd=outer / name, check=True, capture_output=True)
            git = ["git", "config", "user.name", "T. User"]
            subprocess.run(git, cwd=outer / name, check=True)
        text = "Do you approve the plan of first and the resources that it uses?"
        print("| The agent asks | The user chooses | The agent is told | first | second |")
        print("| --- | --- | --- | --- | --- |")
        for asked, chosen in (
            ("Is the plan good?", "Approve the plan"),
            (text, "Not yet"),
            (text, "Approve the plan"),
            (text, "Approve the plan"),
        ):
            told = prompt(outer, asked, chosen)
            states = []
            for name in ("first", "second"):
                plan = (outer / name / "docs" / "plan" / "PLAN.md").read_text()
                states.append(plan.split("Status: ", 1)[1].split("\n", 1)[0])
            print(f"| {asked} | {chosen} | {told} | {states[0]} | {states[1]} |")


if __name__ == "__main__":
    main()
