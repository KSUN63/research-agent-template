"""Print what the lead of a trial did, from the ``stream-json`` output of ``claude -p``.

Usage: ``python3 diagnostics/long-runs/read_trial.py run.jsonl``

It lists the messages that a person typed, the lead's turns, each subagent that it started or
woke, and its ``tickets.py`` commands. Subagents' own calls are counted and not listed.
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path


def main() -> None:
    counts: Counter[str] = Counter()
    # The folder of the trial is on one machine only, so the output does not name it.
    text = re.sub(r"/[\w./-]*/trial(?:-goal)?\b", "<project>", Path(sys.argv[1]).read_text())
    for raw in text.splitlines():
        event = json.loads(raw)
        if event.get("parent_tool_use_id"):
            counts["events of subagents"] += 1
            continue
        kind = event.get("type")
        if kind == "result":
            counts["results"] += 1
            print(f"RESULT {event.get('subtype')} turns={event.get('num_turns')} "
                  f"minutes={event.get('duration_ms', 0) / 60000:.1f}")
        if kind == "system" and event.get("subtype") == "init":
            counts["starts of a turn"] += 1
            print("--- the session starts a turn")
        blocks = event.get("message", {}).get("content", [])
        if kind == "user" and "Stop hook feedback" in json.dumps(blocks):
            counts["turns started by /goal"] += 1
            print("--- /goal: not met, so the next turn starts")
        if kind == "system" and event.get("subtype") == "task_notification":
            counts["background work that ended"] += 1
            print(f"--- background work ended: {event.get('description') or 'the watch'}")
        for block in blocks if isinstance(blocks, list) else []:
            if block.get("type") == "tool_use":
                name, given = block["name"], block["input"]
                if name in ("Agent", "Task"):
                    counts["subagents started"] += 1
                    print(f"  START {given.get('subagent_type')} "
                          f"background={given.get('run_in_background')}: "
                          f"{given.get('description', '')[:60]}")
                elif name == "SendMessage":
                    counts["agents woken"] += 1
                    print(f"  WAKE {given.get('to')}: {str(given.get('message'))[:110]}")
                elif name == "Bash":
                    for command in re.findall(r"tickets\.py[^\n;&|]*", given.get("command", "")):
                        print(f"  {command[:120]}")
                    if "git merge" in given.get("command", ""):
                        print(f"  merge: {given['command'].splitlines()[0][:120]}")
            result = json.dumps(block) if block.get("type") == "tool_result" else ""
            for verdict in re.findall(r"RUN (?:DONE|CONTINUES|WAITS|SPENT) \(turn[^)]*\)", result):
                counts["verdicts"] += 1
                print(f"  -> {verdict}")
    print(dict(counts))


if __name__ == "__main__":
    main()
