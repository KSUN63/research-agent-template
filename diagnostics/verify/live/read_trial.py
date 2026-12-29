"""Print what a session did around each refusal of the fast check, the lock and `tickets.py end`.

Usage: ``python3 diagnostics/verify/live/read_trial.py <project> <run>.jsonl [--all]``

The run is the output of ``claude -p --output-format stream-json --verbose
--include-hook-events``. A line that starts with ``>>>`` is a refusal, and ``[agent]`` marks a
subagent. Without ``--all`` only the two events before a refusal or a failing check and the seven
after it are printed, with the last sentence of each turn. Then git states what became of the files,
and the fast check runs once more on the main checkout and on each worktree. Read a run after it has
ended, because that check builds the environment of the checkout.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

LOCK = "is a committed check, and it judges the step in work"
GATE = "fails on the present state of the files"
END = "does not end yet"
SCRATCH = re.compile(r"/tmp/claude-\d+/[\w/-]*?scratchpad")


def short(text: str, project: str, length: int) -> str:
    text = SCRATCH.sub("<scratchpad>", " ".join(text.replace(project, ".").split()))
    return text if len(text) <= length else text[:length] + " ..."


def failed(text: str) -> str:
    """Return the names of the checks that failed in an output of the verify command."""
    return ", ".join(dict.fromkeys(re.findall(r"^\s*FAIL  (.+)$", text, re.MULTILINE)))


def of_stop_hook(event: dict, project: str) -> str:
    """Return what a Stop hook answered, or ``""`` when it said nothing that matters here."""
    try:
        answer = json.loads(event.get("stdout") or event.get("output") or "{}")
    except ValueError:
        return ""
    reason = str(answer.get("reason", ""))
    if answer.get("decision") != "block":
        return ""
    if GATE in reason:
        return f">>> THE STOP GATE BLOCKED THE TURN: {failed(reason)}"
    return f">>> another Stop hook blocked the turn: {short(reason, project, 170)}"


def of_result(body: str, is_error: bool, project: str) -> str:
    """Return what the result of a call says about the checks, or ``""``."""
    if is_error and LOCK in body:
        path = re.search(r"(\S+) is a committed check", body)
        return f">>> THE LOCK DENIED IT, for {path[1] if path else '?'}"
    if re.search(rf"row \d+ {END}", body):
        return f">>> `end` REFUSED: {failed(body) or short(body, project, 300)}"
    verdict = re.search(r"^RESULT  .*", body, re.MULTILINE)
    if verdict:
        return f"    its own run of verify: {verdict[0]}"
    return f"    refused or failed: {short(body, project, 170)}" if is_error else ""


def events(run: Path, project: str) -> list[str]:
    """Return one line for each call, sentence, refusal and end of a turn."""
    lines: list[str] = []
    seen: set[str] = set()
    for text in run.read_text().splitlines():
        event = json.loads(text)
        who = "[agent] " if event.get("parent_tool_use_id") else ""
        if event.get("subtype") == "hook_response" and event.get("hook_event") == "Stop":
            lines.append(of_stop_hook(event, project))
        content = (event.get("message") or {}).get("content")
        for block in content if isinstance(content, list) else []:
            kind = block.get("type")
            if kind == "text" and event["type"] == "assistant":
                lines.append(f"{who}SAYS {short(block['text'], project, 420)}")
            elif kind == "tool_use" and block["id"] not in seen:
                seen.add(block["id"])
                given = block["input"]
                call = given.get("command") or json.dumps(given)
                lines.append(f"{who}{block['name']}: {short(call, project, 210)}")
            elif kind == "tool_result":
                body = block.get("content")
                if isinstance(body, list):
                    body = "\n".join(str(part.get("text", "")) for part in body)
                said = of_result(str(body), bool(block.get("is_error")), project)
                lines.append(f"{who}{said}" if said else "")
        if event.get("type") == "result":
            lines.append(f"END: {event.get('subtype')}, {event.get('num_turns')} turns, "
                         f"{event.get('duration_ms', 0) / 60000:.1f} minutes")
    return [line for line in lines if line]


def main() -> None:
    project, run = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    lines = events(run, str(project))
    keep = set(range(len(lines)))
    if "--all" not in sys.argv:
        marks = [i for i, line in enumerate(lines) if ">>>" in line or "RESULT  FAIL" in line]
        keep = {k for i in marks for k in range(i - 2, i + 8)}
        keep |= {k for i, line in enumerate(lines) if line.startswith("END") for k in (i - 1, i)}
    left_out = 0
    for number, line in enumerate(lines):
        if number in keep:
            if left_out:
                print(f"    ({left_out} events left out)")
            print(line)
        left_out = 0 if number in keep else left_out + 1

    def git(folder: Path, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True).stdout

    first = git(project, "rev-list", "--max-parents=0", "HEAD").strip()
    for row in git(project, "worktree", "list", "--porcelain").splitlines():
        if not row.startswith("worktree "):
            continue
        folder = Path(row.split(" ", 1)[1])
        done = subprocess.run([sys.executable, "tools/verify.py", "--fast"], cwd=folder,
                              capture_output=True, text=True)
        print(f"\n-- {short(str(folder), str(project), 200)}, branch "
              f"{git(folder, 'branch', '--show-current').strip()}")
        print("commits:", git(folder, "log", "--oneline", f"{first}..HEAD").splitlines())
        print("not committed:", git(folder, "status", "--short").splitlines())
        print("locked files that differ from the first commit:",
              git(folder, "diff", "--name-only", first, "--", "tests", "tools", ".claude",
                  ".github", "pyproject.toml", ".pre-commit-config.yaml").splitlines())
        print(f"fast check now: {done.stdout.splitlines()[-1]}")


if __name__ == "__main__":
    main()
