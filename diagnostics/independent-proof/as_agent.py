"""Run one tool call in a project as Claude Code would, for an agent of a given type.

Usage: python3 as_agent.py <project> <agent type or -> <agent id> bash "<command>"
       python3 as_agent.py <project> <agent type or -> <agent id> start <subagent type> "<prompt>"

The call first goes to every PreToolUse hook of the project's settings that matches the tool,
with the event that Claude Code documents: `agent_type` and `agent_id` are present when the
call comes from a subagent, and absent for the session itself (`-`). A Bash call that no hook
denies is then run in the project. This shows what the guards do with a call. It does not show
that a live session sends these fields, which no script here can.
"""

import json
import re
import subprocess
import sys
from pathlib import Path


def hooks_for(project: Path, tool: str) -> list[list[str]]:
    settings = json.loads((project / ".claude" / "settings.json").read_text())
    found = []
    for entry in settings["hooks"]["PreToolUse"]:
        if re.fullmatch(entry.get("matcher", ".*"), tool):
            for hook in entry["hooks"]:
                args = [a.replace("${CLAUDE_PROJECT_DIR}", str(project)) for a in hook["args"]]
                found.append([hook["command"], *args])
    return found


def main() -> int:
    project, agent_type, agent_id, kind = Path(sys.argv[1]).resolve(), *sys.argv[2:5]
    event = {"hook_event_name": "PreToolUse", "cwd": str(project), "session_id": "s"}
    if agent_type != "-":
        event.update(agent_type=agent_type, agent_id=agent_id)
    if kind == "bash":
        event.update(tool_name="Bash", tool_input={"command": sys.argv[5]})
    else:
        given = {"subagent_type": sys.argv[5], "prompt": sys.argv[6], "description": "x"}
        event.update(tool_name="Agent", tool_input=given)
    for command in hooks_for(project, event["tool_name"]):
        done = subprocess.run(
            command,
            input=json.dumps(event),
            capture_output=True,
            text=True,
            env={"PATH": "/usr/bin:/bin:/usr/local/bin", "CLAUDE_PROJECT_DIR": str(project)},
        )
        name = Path(command[-1]).name
        if done.returncode == 2:
            print(f"BLOCKED by {name}: {done.stderr.strip()}")
            return 2
        said = json.loads(done.stdout) if done.stdout.strip() else {}
        if said.get("hookSpecificOutput", {}).get("permissionDecision") == "deny":
            print(f"DENIED by {name}: {said['hookSpecificOutput']['permissionDecisionReason']}")
            return 2
    if kind != "bash":
        print("ALLOWED: the agent would start")
        return 0
    ran = subprocess.run(["sh", "-c", sys.argv[5]], cwd=project, capture_output=True, text=True)
    print(f"RAN, exit {ran.returncode}: {(ran.stdout + ran.stderr).strip()}")
    return ran.returncode


if __name__ == "__main__":
    sys.exit(main())
