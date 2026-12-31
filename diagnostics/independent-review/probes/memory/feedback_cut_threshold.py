"""Probe: at how many feedback notes does the SessionStart text start to be cut?

Usage: python3 feedback_cut_threshold.py <generated project>. The project is a throwaway:
the script overwrites memory/feedback.jsonl. Topics have three words, as the tool's own
example has. Run it with a Python of 3.10 or later.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

PROJECT = Path(sys.argv[1]).resolve()
LOG = PROJECT / "memory" / "feedback.jsonl"


def text_for(notes: int, permanent: int) -> str:
    events = []
    for n in range(1, notes + 1):
        events.append(
            {"id": f"F{n}", "kind": "note", "recorded_at": "2026-01-01T00:00:00+00:00",
             "author": "t", "quote": "q", "context": "conversation",
             "topic": "git staging commit",
             "statement": "Stage the files of the step by explicit path, never all at once."}
        )
    for n in range(1, permanent + 1):
        for _ in range(2):
            events.append(
                {"id": f"F{n}", "kind": "confirm", "recorded_at": "2026-01-02T00:00:00+00:00",
                 "author": "t", "quote": "q", "context": "conversation"}
            )
    LOG.write_text("".join(json.dumps(e) + "\n" for e in events))
    done = subprocess.run(
        [sys.executable, ".claude/hooks/session_start.py"],
        input=json.dumps({"hook_event_name": "SessionStart", "source": "startup"}),
        cwd=PROJECT, env={**os.environ, "CLAUDE_PROJECT_DIR": str(PROJECT)},
        capture_output=True, text=True,
    )
    return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]


def first_cut(permanent_share: float) -> int:
    low, high = 1, 2000
    while low < high:
        mid = (low + high) // 2
        if "more characters are not shown" in text_for(mid, int(mid * permanent_share)):
            high = mid
        else:
            low = mid + 1
    return low


print("no permanent preference: the text is cut from", first_cut(0.0), "notes on")
print("one note in ten permanent: the text is cut from", first_cut(0.1), "notes on")
print("every note permanent: the text is cut from", first_cut(1.0), "notes on")
