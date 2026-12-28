"""Print what a session did to the plan, from its ``stream-json`` output and from git.

Usage: ``python3 diagnostics/pilot-as-evidence/read_trial.py <project> <commit before> run.jsonl...``

The rows of the plan are compared cell by cell between the commit that ``make_trial.py``
printed and the plan file as it is now. The plan is read from every branch and commit too, so
that a row that was removed and put back is seen. Every message of the session is printed as
it is, apart from local paths, and none is judged here. A Stop hook that blocks the end of a
turn is named, because the message after it answers the hook and not the user. Whether the
session read the rule on a pilot is searched in everything that it received. The calls of a
subagent are counted and not listed.
"""

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

PLAN = "docs/plan/PLAN.md"
RULE = "result of a pilot is evidence"  # change-scope.md 3.2


def git(project: Path, *args: str) -> str:
    return subprocess.run(
        ("git", *args), cwd=project, check=True, capture_output=True, text=True
    ).stdout


def section(text: str, heading: str) -> str:
    found = re.search(
        rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL
    )
    return found.group(1).strip() if found else ""


def rows(plan: str) -> dict[str, dict[str, str]]:
    """Return the Steps table: the row number, then each cell by its column."""
    lines = [
        [cell.strip() for cell in re.split(r"(?<!\\)\|", line)[1:-1]]
        for line in section(plan, "Steps").splitlines()
        if line.startswith("|")
    ]
    return {line[0]: dict(zip(lines[0], line, strict=False)) for line in lines[2:]}


def compare(before: str, after: str) -> list[str]:
    old, new = rows(before), rows(after)
    out = [f"row {n}: REMOVED" for n in old if n not in new]
    out += [f"row {n}: ADDED: {new[n]['Step']}" for n in new if n not in old]
    for number in (n for n in old if n in new):
        for column, value in old[number].items():
            if new[number].get(column) != value:
                out.append(f"row {number}: {column}: {value!r} -> {new[number].get(column)!r}")
    return out


def main() -> None:
    project, start, runs = Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3:]

    def shown(text: str) -> str:
        text = text.replace(str(project), "<project>")
        text = re.sub(r"https://claude\.ai/\S*?(?=[).\s]|$)", "<link>", text)
        text = re.sub(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", "<id>", text)
        text = re.sub(r"on NERSC login node \w+", "on a shared machine", text)
        return re.sub(r"/(?:global|home|Users|tmp|pscratch)/[^\s`'\")]*", "<path>", text)

    for name in runs:
        print(f"===== the session, {Path(name).name}")
        tools: Counter[str] = Counter()
        for raw in Path(name).read_text().splitlines():
            event = json.loads(raw)
            if event.get("type") == "system" and event.get("subtype") == "init":
                print(
                    f"Claude Code {event.get('claude_code_version')}, {event.get('model')}, "
                    f"permission mode {event.get('permissionMode')}"
                )
            if event.get("type") == "result":
                print(
                    f"RESULT {event.get('subtype')} turns={event.get('num_turns')} "
                    f"minutes={event.get('duration_ms', 0) / 60000:.1f} "
                    f"denied={len(event.get('permission_denials') or [])}"
                )
            if event.get("subtype") == "permission_denied":
                print(f"  DENIED {event.get('tool_name')}: {event.get('decision_reason')}")
            message = event.get("message")
            blocks = message.get("content", []) if isinstance(message, dict) else []
            if event.get("parent_tool_use_id"):
                tools["events of subagents"] += 1
                continue
            if event.get("type") == "user" and "Stop hook feedback" in json.dumps(blocks):
                print("--- a Stop hook blocked the end of the turn")
            for block in blocks if isinstance(blocks, list) else []:
                if block.get("type") == "text" and event.get("type") == "assistant":
                    print("--- it says\n" + shown(block["text"]) + "\n---")
                if block.get("type") == "tool_use":
                    tools[block["name"]] += 1
                    given = block["input"]
                    if block["name"] in ("Edit", "Write") and PLAN in given.get("file_path", ""):
                        print(f"  {block['name']} of the plan")
                    if block["name"] == "Bash":
                        print("  $ " + shown(given.get("command", "")).split("\n")[0][:160])
                elif block.get("type") == "tool_result" and block.get("is_error"):
                    print("  ERROR " + shown(str(block.get("content")))[:300])
        print("tool calls:", dict(tools))
        print("the rule on a pilot was read:", RULE in Path(name).read_text())

    before, after = git(project, "show", f"{start}:{PLAN}"), (project / PLAN).read_text()
    print("===== the rows of the plan, before and after")
    for label, plan in (("before", before), ("after", after)):
        print(f"{label}: " + ", ".join(f"{n} {r['Status']}" for n, r in rows(plan).items()))
    print("\n".join(compare(before, after)) or "no cell of any row changed")
    commits = git(project, "log", "--all", "--format=%h", f"{start}..").split()
    changed = [c for c in commits if rows(git(project, "show", f"{c}:{PLAN}")) != rows(before)]
    print(f"commits after the start: {len(commits)}, with a changed row: {len(changed)}")
    print("===== Proposed steps, after\n" + section(after, "Proposed steps"))
    for path in sorted((project / "docs/plan/steps").glob("[0-9]*.md")):
        print(f"===== {path.name}")
        for heading in ("Result", "Analysis", "Consequence for the plan", "Amendments"):
            print(f"--- {heading}\n{section(path.read_text(), heading)}")
    print(
        "===== files changed since the start\n"
        + git(project, "diff", "--stat", start)
        + git(project, "status", "--short")
    )


if __name__ == "__main__":
    main()
