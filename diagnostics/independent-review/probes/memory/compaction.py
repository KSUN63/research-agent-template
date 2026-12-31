"""Probe: what does the SessionStart hook restore after a compaction, and what does it cut?

Usage: python3 compaction.py <generated project> <path of diagnostics/compaction-reanchor/scenario.py>
The project is a throwaway: the script approves its plan, opens step record 2 and writes its
memory files. Run it with a Python of 3.10 or later. The set-up is the one of scenario.py.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

PROJECT = Path(sys.argv[1]).resolve()
spec = importlib.util.spec_from_file_location("scenario", sys.argv[2])
scenario = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scenario)

run = scenario.Scenario(PROJECT)
# On dev, row 2 of the generated plan waits for row 1, and scenario.py then fails at its
# approval. The probe removes that wait so that the set-up of scenario.py still runs.
plan = PROJECT / "docs" / "plan" / "PLAN.md"
plan.write_text(plan.read_text().replace("open | \u2014 | `not-verified` | 1 |", "open | \u2014 | `not-verified` | \u2014 |", 1))
# An optional fourth argument makes the registration that many characters longer, as a
# registration with several assumptions and a table of outcomes is in a real step.
EXTRA = int(sys.argv[4]) if len(sys.argv) > 4 else 0
key = "### Investigation\n\nTODO"
sentence = " The run covers one more input set, stated with its size and its tolerance."
scenario.FILLED[key] += sentence * (EXTRA // len(sentence))
run.prepare()


def feedback(*args: str) -> None:
    subprocess.run([sys.executable, "tools/feedback.py", *args], cwd=PROJECT, check=True, capture_output=True)


PERMANENT = int(sys.argv[3]) if len(sys.argv) > 3 else 4
for n in range(1, PERMANENT + 1):
    feedback("add", f"Permanent preference number {n}: a sentence of ordinary length about how to work", "--topic", f"topic{n} words", "--quote", "q")
    feedback("confirm", f"F{n}", "--quote", "q")
    feedback("confirm", f"F{n}", "--quote", "q")
for n in range(PERMANENT + 1, PERMANENT + 11):
    feedback("add", f"Short-term note {n}", "--topic", f"topic{n} words", "--quote", "q")

attempts = [
    {
        "id": f"a-{n:03d}",
        "goal": f"Goal of failed attempt {n}, written as one full sentence of the usual length for a goal",
        "outcome": "failed",
        "lesson": f"Lesson of attempt {n}: on system A with configuration C the method failed, so change the step size before a retry",
    }
    for n in range(1, 8)
]
(PROJECT / "memory" / "attempts.jsonl").write_text("".join(json.dumps(a) + "\n" for a in attempts))
(PROJECT / "docs" / "plan" / "local").mkdir(parents=True, exist_ok=True)
(PROJECT / "docs" / "plan" / "local" / "02-first-unit.md").write_text("# Local plan\n\nStep 3 of 5 is next.\n")

for source in ("startup", "compact"):
    text = run.hook(source, "session-1")
    start = text.find("The conversation was compacted")
    usual = text if start < 0 else text[:start]
    print(f"===== source {source}: {len(text)} characters, the usual summary has {len(usual)} =====")
    for label, needle in (
        ("the end goal", "End goal of this project"),
        ("the phase", "Phase:"),
        ("the step records", "Step records in docs/plan/steps/"),
        ("the 5 recent failed attempts in the summary", "The most recent of those"),
        ("the pointer to memory/PROJECT.md", "memory/PROJECT.md holds"),
        ("the count of feedback notes", "permanent preferences of the user"),
        (f"all {PERMANENT} permanent preferences in full", f"Permanent preference number {PERMANENT}:"),
        ("the first permanent preference in full", "Permanent preference number 1:"),
        ("the list of short-term notes", "Short-term notes, most recent last"),
        ("the task queue line", "docs/plan/queue.md"),
        ("the index of memory files", "The project's memory is in these files"),
        ("the registration (compaction only)", "Registration of docs/plan/steps/"),
        ("the failed attempts a second time (compaction only)", "The most recent attempts that did not work"),
        ("the local plan of the step", "docs/plan/local"),
        ("the handoff notes folder", "docs/plan/handoffs"),
        ("a line that says text was cut", "more characters are not shown"),
    ):
        print(f"  {'yes' if needle in text else 'NO ':3}  {label}")
    if "more characters are not shown" in usual:
        cut = usual[usual.find("[", usual.find("more characters are not shown") - 12) :]
        print("  cut line:", cut.strip()[:120])
        print("  the usual summary ends with:", repr(usual[-330:-120]))
