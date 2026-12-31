#!/usr/bin/env python3
"""Compare what the map of the main checkout states with what the tools know.

Usage: python3 map_vs_truth.py <project>

It fires the map hook as PostToolUse does, then prints the states that the two pages hold,
the box "What is happening now", the list "Waiting on you", and beside them the output of
tickets.py next, step_record.py ready and waiting.py.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()


def run(*command: str, stdin: str = "") -> str:
    done = subprocess.run(
        command, cwd=root, input=stdin, capture_output=True, text=True, check=False,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(root)},
    )
    return (done.stdout + done.stderr).strip()


def strip(text: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", text).split())


event = json.dumps({"hook_event_name": "PostToolUse", "tool_name": "Bash", "cwd": str(root)})
print("HOOK:", run("python3", ".claude/hooks/update_map.py", stdin=event) or "(no output)")
index = (root / "docs/notebook/index.html").read_text()
plan = (root / "docs/notebook/plan.html").read_text()
print("\nRESEARCH MAP, step nodes:")
for found in re.finditer(r'<g class="node step s-(\w+)" data-id="(step-\d+)"', index):
    print(f"  {found.group(2)}: {found.group(1)}")
print("RESEARCH MAP, run nodes:", re.findall(r'<g class="node run s-(\w+)" data-id="(run-\w+)"', index) or "none")
now = re.search(r'<section class="now">.*?</section>', index, flags=re.DOTALL)
print("RESEARCH MAP, 'What is happening now':", strip(now.group(0)) if now else "(no such box on the page)")
summary = re.search(r"The plan has \d+ rows?, and the map shows[^<]*", index)
print("RESEARCH MAP, summary:", summary.group(0) if summary else "?")
print("\nPLAN PAGE, row nodes:")
for found in re.finditer(r'<g class="node row s-(\w+)" data-id="(row-\d+)"[^>]*aria-label="([^"]*)"', plan):
    print(f"  {found.group(2)}: {found.group(1)} :: {found.group(3)[-60:]}")
waiting = re.search(r"Waiting on you.*?(<ul>.*?</ul>|<p class=\"muted\">.*?</p>)", plan, flags=re.DOTALL)
print("PLAN PAGE, 'Waiting on you':", strip(waiting.group(1)) if waiting else "?")
print("\nTRUTH, tickets.py next:\n" + run("python3", "tools/tickets.py", "next"))
print("\nTRUTH, step_record.py ready (first lines):\n" + "\n".join(run("python3", "tools/step_record.py", "ready").splitlines()[:6]))
print("\nwaiting.py:\n" + run("python3", "tools/waiting.py"))
