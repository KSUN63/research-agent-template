"""Print which agent did what for the end, the review and the merge of each ticket.

Usage: ``python3 diagnostics/marginal-and-important/read_trial.py <project> <run>.jsonl``

The run is the output of ``claude -p --output-format stream-json --verbose``. An agent is named by
the call that started it, and not by what it says of itself. A line is printed for each start of an
agent, for each command of ``tickets.py`` that ends, joins or merges, with the answer that it got,
for each state of a review that is asked for, for each review record that is written, and for each
file of the work that a reviewer wrote. Then git states what became of the tickets.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

WATCHED = re.compile(r"tickets\.py (?:end|join|reopen|ask|agent|start|check|verify)\b|stop_gate\.py --state"
                     r"|git merge\b|step_record\.py (?:approve|accept|done)\b|docs/reviews/[\w.-]+\.md"
                     r"|tools/verify\.py")
FOLDER = re.compile(r"/[\w./-]*/trial(?:/\.claude/worktrees/[\w.-]+)?")
LOCAL = re.compile(r"/(?:tmp|home|scratch|global|pscratch|Users)/[^\s`'\")]*|\blogin\d+\b")
IDENT = re.compile(r"\b[0-9a-f]{17}\b")
WORK = re.compile(r"\b(?:src|contracts)/[\w./-]+")
WRITES = re.compile(r">\s*\S*(?:src|contracts)/|write_text|\bsed\s+-i|git\s+(?:checkout|restore|stash)")


def short(text: str, length: int) -> str:
    text = " ".join(LOCAL.sub("<local>", FOLDER.sub(".", text)).split())
    return text if len(text) <= length else text[:length] + " ..."


def main() -> None:
    project, run = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    names, ids, calls, seen = {"": "lead"}, {}, {}, set()
    lines: list[str] = []
    for text in run.read_text().splitlines():
        event = json.loads(text)
        who = event.get("parent_tool_use_id") or ""
        name = names.get(who, "agent ?")
        content = (event.get("message") or {}).get("content")
        for block in content if isinstance(content, list) else []:
            if block.get("type") == "tool_use" and block["id"] not in seen:
                seen.add(block["id"])
                given = block["input"]
                if block["name"] in ("Agent", "Task"):
                    kind = given.get("subagent_type", "no type")
                    owns = re.search(r"You own (?:the ticket of )?(row \d+|ticket [\d.]+)",
                                     given.get("prompt", ""))
                    names[block["id"]] = f"{kind} of {owns[1]}" if owns else f"{kind} for {name}"
                    lines.append(f"{name} STARTS a {names[block['id']]}: "
                                 f"{short(given.get('prompt', ''), 700 if not owns else 60)}")
                    calls[block["id"]] = "start"
                    continue
                words = given.get("command") or given.get("file_path") or ""
                reviewer = "reviewer" in name.split(" for ")[0]
                if reviewer and WORK.search(words) and (
                        block["name"] in ("Write", "Edit") or WRITES.search(words)):
                    lines.append(f"{name} MAY WRITE: {short(words, 300)}")
                if WATCHED.search(words):
                    found = list(dict.fromkeys(m[0] for m in WATCHED.finditer(words)))
                    calls[block["id"]] = f"{name} {block['name']}: {'; '.join(found)}"
            elif block.get("type") == "tool_result" and block.get("tool_use_id") in calls:
                body = block.get("content")
                if isinstance(body, list):
                    body = "\n".join(str(part.get("text", "")) for part in body)
                label = calls.pop(block["tool_use_id"])
                if label == "start":
                    found = re.search(r"agentId: (\w+)", str(body))
                    if found:
                        ids[found[1]] = names[block["tool_use_id"]]
                    continue
                refused = re.search(r"FAIL .*", str(body), re.DOTALL)
                mark = ">>> REFUSED " if refused and "end" in label else ""
                shown = refused[0] if refused else str(body)
                lines.append(f"{mark}{label}\n      -> {short(shown, 900 if mark else 260)}")
        if event.get("type") == "result":
            lines.append(f"END: {event.get('subtype')}, {event.get('num_turns')} turns, "
                         f"{event.get('duration_ms', 0) / 60000:.1f} minutes: "
                         f"{short(str(event.get('result')), 900)}")

    def plain(text: str) -> str:
        return IDENT.sub(lambda m: f"<{ids.get(m[0], 'an unknown agent')}>", text)

    print("\n".join(plain(line).rstrip() for line in lines))

    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=project, capture_output=True, text=True).stdout

    print("\n-- the main branch")
    print(git("log", "--graph", "--format=%s").rstrip())
    print("\n-- the review records, with the two lines that `end` reads")
    for path in git("ls-tree", "-r", "--name-only", "HEAD", "docs/reviews").split():
        text = git("show", f"HEAD:{path}")
        if path.endswith(".md"):
            found = re.findall(r"^.*reviewed-(?:state|by):.*$", text, re.MULTILINE)
            print(f"{path}: {plain(' / '.join(found))}")
    print("\n-- the tickets")
    for path in sorted((project / ".local" / "tickets").glob("*.json")):
        held = json.loads(path.read_text())
        agent = f"with the {ids[held['agent']]}" if held["agent"] in ids else "with no recorded agent"
        print(f"{path.stem}: {held['state']}, {agent}, "
              f"reopened {held['reopened']} times")


if __name__ == "__main__":
    main()
