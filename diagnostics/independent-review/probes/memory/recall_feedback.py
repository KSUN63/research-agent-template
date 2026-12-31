"""Probe: by what rule are feedback notes recalled, and what happens at 500 notes?

Usage: python3 recall_feedback.py <generated project>. The project is a throwaway: this
script overwrites its memory/feedback.jsonl. It prints each case with what was found.
"""

from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

PROJECT = Path(sys.argv[1]).resolve()
LOG = PROJECT / "memory" / "feedback.jsonl"


def tool(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "tools/feedback.py", *args], cwd=PROJECT, capture_output=True, text=True
    )


def hook(name: str, event: dict[str, str]) -> str:
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(PROJECT)}
    done = subprocess.run(
        [sys.executable, f".claude/hooks/{name}"],
        input=json.dumps(event),
        cwd=PROJECT,
        env=env,
        capture_output=True,
        text=True,
    )
    if not done.stdout.strip():
        return ""
    return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]


def prompt(message: str) -> str:
    return hook("feedback_recall.py", {"hook_event_name": "UserPromptSubmit", "prompt": message})


def reset() -> None:
    LOG.write_text("")


def add(statement: str, topic: str) -> str:
    done = tool("add", statement, "--topic", topic, "--quote", "q")
    return (done.stdout + done.stderr).strip()


print("== 1. A topic made of short words can never be recalled ==")
reset()
print(add("Use the wB97X-D functional for every DFT job on a GPU", "DFT GPU job"))
print("match  :", repr(tool("match", "Which DFT functional do we use for the GPU job?").stdout))
print("search :", repr(tool("search", "DFT").stdout))
print("hook   :", repr(prompt("Which DFT functional do we use for the GPU job?")))

print("\n== 2. The statement is not matched by the hook, only the topic ==")
reset()
print(add("Never use git add -A; stage files by explicit path", "version control"))
print("hook on 'stage the files and commit':", repr(prompt("Please stage the files and commit")))

print("\n== 3. A doubled consonant breaks the word match ==")
reset()
print(add("Commit messages are in the imperative", "commit message"))
print("hook on 'I committed it already':", repr(prompt("I committed it already, was that right?")))
print("hook on 'plotting' vs topic 'plot':", end=" ")
print(add("Figures are SVG", "plot figure"))
print(repr(prompt("How is the plotting going?")))

print("\n== 4. A common topic word shows the same old notes on every message ==")
reset()
for n in range(1, 8):
    add(f"Old preference number {n} about results", f"result table{n}")
add("Report every result with its denominator", "result denominator")
out = prompt("What is the result of the last step?")
print(out)
print("-> the newest note F8 shown?", "F8" in out)
out = prompt("Thanks. Is the result ready?")
print("second message shows the same notes:", [w for w in out.split() if w.startswith("F")][:5])

print("\n== 5. 500 notes: what SessionStart shows, and the time of each hook ==")
reset()
random.seed(1)
vocab = (
    "plan step result test data figure table report commit branch review job cluster "
    "partition memory batch seed baseline metric units dataset split docking ligand "
    "conformer geometry basis functional solvent charge trajectory timestep sampling "
    "convergence tolerance checkpoint logging notebook summary deadline budget priority"
).split()
events = []
for n in range(1, 501):
    topic = " ".join(random.sample(vocab, 3))
    events.append(
        {
            "id": f"F{n}",
            "kind": "note",
            "recorded_at": "2026-01-01T00:00:00+00:00",
            "author": "t",
            "quote": "q",
            "context": "conversation",
            "topic": topic,
            "statement": f"Preference {n} on {topic}, stated in one ordinary sentence of text.",
        }
    )
# Every tenth note was given three times, so 50 are permanent.
for n in range(10, 501, 10):
    for _ in range(2):
        events.append(
            {
                "id": f"F{n}",
                "kind": "confirm",
                "recorded_at": "2026-01-02T00:00:00+00:00",
                "author": "t",
                "quote": "q",
                "context": "conversation",
            }
        )
LOG.write_text("".join(json.dumps(e) + "\n" for e in events))
print(tool("check").stdout.strip())
summary = tool("summary").stdout
print(f"feedback.py summary: {len(summary)} characters")
start = time.perf_counter()
text = hook("session_start.py", {"hook_event_name": "SessionStart", "source": "startup"})
took = time.perf_counter() - start
print(f"SessionStart: {len(text)} characters in {took:.2f} s")
shown = [n for n in range(1, 501) if f"F{n} " in text or f"F{n} (" in text]
print(f"notes named at SessionStart: {len(shown)} of 500; highest id named: F{max(shown)}")
print("permanent preferences printed in full:", text.count("(permanent, given"), "of 50")
print("'more characters are not shown' line present:", "more characters are not shown" in text)
print("the index of memory files survives the cut:", "The project's memory is in these files" in text)
print("tail of the text:", repr(text[-230:]))

messages = [
    "Go on with the next step of the plan.",
    "Why did the test fail?",
    "Please commit the result and open the review.",
    "Looks good.",
    "Submit the job to the cluster with a larger batch.",
]
for message in messages:
    start = time.perf_counter()
    out = prompt(message)
    took = time.perf_counter() - start
    matching = len(tool("match", message).stdout.splitlines())
    import importlib.util

    spec = importlib.util.spec_from_file_location("feedback", PROJECT / "tools" / "feedback.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["feedback"] = module
    spec.loader.exec_module(module)
    log = module.FeedbackLog(PROJECT)
    said = module.words(message)
    candidates = [n for n in log.notes() if said & module.words(n.topic)]
    ids = [line.split()[1] for line in out.splitlines() if line.startswith("- F")]
    print(
        f"{message!r}: {len(candidates)} of 500 notes share a topic word, {matching} shown "
        f"({', '.join(ids)}), {len(out)} characters, {took:.2f} s"
    )
