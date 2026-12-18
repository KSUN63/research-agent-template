#!/usr/bin/env python3
"""Build the plan page of two sample plans with ``template/tools/plan_map.py``.

The small plan has 4 rows in 2 parts, so its parts start unfolded. The large plan has 34 rows
in 4 parts, more than the threshold of 12, so its parts start folded. The large plan holds
every status and every state of a step record: a closed row with an accepted confirmed
result, an accepted contradicted result that still leads to the end goal, two dead ends,
a finished row that is not re-evaluated, an undecided result, results waiting for the
user, a draft record, an open record, a dropped row, a row that waits for a dead end, and a
row that restarts a dead end.

Each sample is a folder under ``out/`` with ``CLAUDE.md``, ``docs/plan/PLAN.md`` and the step
records. The script prints the output of ``check`` and ``build`` for each one, and the page
is ``out/<name>/docs/notebook/plan.html``.

Usage, from the root of the repository::

    python3 diagnostics/plan-map-tree/build_samples.py | tee diagnostics/plan-map-tree/output.txt
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent.parent / "template" / "tools"
OUT = HERE / "out"
sys.path.insert(0, str(TOOLS))
from step_record import StepRecord  # noqa: E402

GOAL = "## The end goal\n\n> Find which candidate method ranks the compounds of set A best.\n"
HEAD = (
    "| # | Step | Done when | Tier | Tests | Resource | Status | Branch / PR | Blocked by |\n"
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
)
GLANCE_HEAD = (
    "| Row | In plain words | Why it is needed | How it helps | Needed or optional |\n"
    "| --- | --- | --- | --- | --- |\n"
)
RECORD = """# Step {n}: {title}

Status: approved 2026-12-01
Approved by: t
Registered: {hash}
Plan reviewed by: {reviewed}

## Registration

### Investigation

The step runs its method on set A.

### Assumptions

A1. The inputs of set A are complete.

### Expected outcome

The method ranks the known actives in the top tenth.

### What each outcome will mean

| Outcome | What it means | Consequence for the plan |
| --- | --- | --- |
| As expected | The method works | Go on |
| Contrary to the expectation | The method fails | Reconsider |
| Undecided | Not enough data | Repeat |

### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | 2 hours on this machine | The bound is reached |

## Result

{result}

## Analysis

Verdict: {verdict}

{analysis}

## Consequence for the plan

{consequence}

## Amendments
"""


def record(
    n: int,
    title: str,
    verdict: str = "—",
    reaches: str = "",
    reviewed: bool = False,
    result: str = "The method placed 3 of 9 actives in the top tenth.",
) -> str:
    """Return a step record whose registration hash is correct."""
    analysis = f"A1 held.\n\nReaches the end goal: {reaches}" if reaches else "A1 held."
    text = RECORD.format(
        n=n,
        title=title,
        hash="x",
        reviewed="t 2026-12-10" if reviewed else "—",
        result=result,
        verdict=verdict,
        analysis=analysis,
        consequence="None: the remaining steps stand." if verdict != "—" else "",
    )
    name = f"{n:02d}-step.md"
    return text.replace(
        "Registered: x", f"Registered: {StepRecord(name, text).registration_hash()}"
    )


def draft(n: int, title: str) -> str:
    """Return a record that waits for a person to approve its registration."""
    return record(n, title).replace("Status: approved 2026-12-01", "Status: draft")


def opened(n: int, title: str) -> str:
    """Return an approved record with no result yet."""
    return record(n, title, result="")


# (row, plain words, status, blocked by, part, record)
LARGE = [
    (1, "Make the automatic checks catch a broken change", "closed", "—", 1, "ok-yes"),
    (2, "Run one compound from input to a saved score", "closed", "1", 1, "ok-yes"),
    (3, "Read every input format of set A", "closed", "2", 1, "unsaid"),
    (4, "Refuse a malformed input file with a clear reason", "closed", "3", 1, None),
    (5, "Try a second way to describe the compounds", "dropped", "2", 1, None),
    (6, "Store each score with the code version that made it", "closed", "2", 1, None),
    (7, "Check that the saved scores can be read back", "in progress", "6", 1, "open"),
    (8, "Reproduce the published baseline numbers", "closed", "3", 2, "ok-yes"),
    (9, "Score set A with the first candidate method", "closed", "3", 2, "dead"),
    (10, "Score set A with the second candidate method", "closed", "3", 2, "bad-yes"),
    (11, "Score set A with the third candidate method", "closed", "3", 2, "mid"),
    (12, "Tune the first candidate method on the training split", "open", "9", 2, None),
    (13, "Compare the baseline across two random seeds", "closed", "8", 2, "await-ok"),
    (14, "Check the baseline on the held-out split", "in progress", "8", 2, None),
    (15, "Write down where the baseline fails", "open", "14", 2, None),
    (16, "Score set A with a physics-based reference", "closed", "3", 2, "dead2"),
    (17, "Compare the candidates on the held-out split", "open", "10, 11", 3, None),
    (18, "Repeat the comparison under three seeds", "open", "17", 3, None),
    (19, "Estimate the uncertainty of each ranking", "open", "17", 3, None),
    (20, "Check that the ranking does not hinge on one compound", "open", "19", 3, None),
    (21, "Compare the speed of the candidate methods", "open", "10", 3, None),
    (22, "Test the best method on a second public set", "open", "17", 3, None),
    (23, "Decide which method goes forward", "open", "18, 19", 3, None),
    (24, "Check the second method against expert labels", "closed", "10", 3, "await-bad"),
    (25, "Rank all of set A with the chosen method", "open", "23", 4, None),
    (26, "Check the top of the ranking against expert labels", "open", "25", 4, None),
    (27, "Mark the compounds that the method cannot judge", "open", "25", 4, None),
    (28, "Write the report with its denominators", "open", "26, 27", 4, None),
    (29, "Run the whole pipeline on a clean copy", "open", "28", 4, None),
    (30, "Draw the figure of the ranking", "open", "25", 4, None),
    (31, "Share the ranking with the partner group", "open", "28", 4, "draft"),
    (32, "Archive the inputs and the scores", "open", "29", 4, None),
    (33, "List what the project could not settle", "open", "28", 4, None),
    (
        34,
        "Restarts row 9: score set A with the first method on the new descriptors",
        "open",
        "3",
        2,
        None,
    ),
]


def large() -> tuple[str, dict[str, str]]:
    """Return the 34-row plan and its step records."""
    steps, glance, records = "", "", {}
    for n, plain, status, blocked, _part, kind in LARGE:
        step = (
            plain
            if n != 34
            else "Restarts row 9: the first method scores set A on the new descriptors"
        )
        plain = plain if n != 34 else "Score set A with the first method on the new descriptors"
        cells = f"the scores are saved | standard | unit | none | {status} | — | {blocked}"
        steps += f"| {n} | {step} | {cells} |\n"
        glance += (
            f"| {n} | {plain} | It is part of the path | It moves the ranking forward | needed |\n"
        )
        name = f"docs/plan/steps/{n:02d}-step.md"
        if kind == "ok-yes":
            records[name] = record(n, plain, "confirmed", "yes", reviewed=True)
        elif kind == "unsaid":
            records[name] = record(n, plain, "confirmed", "", reviewed=True)
        elif kind == "dead":
            records[name] = record(
                n,
                plain,
                "contradicted",
                "no, because the method cannot rank set A at all",
                reviewed=True,
            )
        elif kind == "dead2":
            records[name] = record(
                n,
                plain,
                "confirmed",
                "no, because the reference is too slow for set A",
                reviewed=True,
            )
        elif kind == "bad-yes":
            records[name] = record(n, plain, "contradicted", "yes", reviewed=True)
        elif kind == "mid":
            records[name] = record(n, plain, "undecided", "yes", reviewed=True)
        elif kind == "await-ok":
            records[name] = record(n, plain, "confirmed", "yes")
        elif kind == "await-bad":
            records[name] = record(n, plain, "contradicted", "")
        elif kind == "open":
            records[name] = opened(n, plain)
        elif kind == "draft":
            records[name] = draft(n, plain)
    parts = {
        1: ("A working pipeline", "One compound runs from input to a saved score"),
        2: ("Candidate methods scored", "Each candidate method has a score on set A"),
        3: ("A fair comparison", "The comparison holds on held-out data and across seeds"),
        4: ("A ranking to act on", "The ranking agrees with expert labels and is reported"),
    }
    overview = "".join(
        f"| {name} | {settles} | {', '.join(str(r[0]) for r in LARGE if r[4] == i)} |\n"
        for i, (name, settles) in parts.items()
    )
    return plan(glance, overview, steps), records


def plan(glance: str, overview: str, steps: str) -> str:
    """Return a whole plan."""
    return (
        "# Global plan\n\nStatus: draft\nApproved by: —\n\n## At a glance\n\n"
        "TL;DR: We build a pipeline, score each candidate method on set A, compare them fairly "
        "and rank the compounds with the best one.\n\n"
        f"{GLANCE_HEAD}{glance}\n## Overview\n\n| Part | What it settles | Rows |\n"
        f"| --- | --- | --- |\n{overview}\n## Steps\n\n{HEAD}{steps}\n## Open decisions\n\n"
        "| Decision | Blocks step | Needed by | Answer |\n| --- | --- | --- | --- |\n"
        "| Which held-out split is used | 17 | before row 17 | — |\n"
    )


def small() -> tuple[str, dict[str, str]]:
    """Return a 4-row plan in 2 parts, below the folding threshold."""
    rows = [
        (1, "Make the automatic checks catch a broken change", "closed", "—"),
        (2, "Run one compound from input to a saved score", "in progress", "1"),
        (3, "Score set A with the candidate method", "open", "2"),
        (4, "Compare the method with the baseline", "open", "3"),
    ]
    steps = "".join(
        f"| {n} | {p} | the scores are saved | standard | unit | none | {s} | — | {b} |\n"
        for n, p, s, b in rows
    )
    glance = "".join(
        f"| {n} | {p} | It is part of the path | It moves the ranking forward | needed |\n"
        for n, p, _, _ in rows
    )
    overview = (
        "| A working pipeline | One compound runs to a saved score | 1, 2 |\n"
        "| The method against the baseline | The method beats the baseline | 3, 4 |\n"
    )
    records = {"docs/plan/steps/01-step.md": record(1, rows[0][1], "confirmed", "yes", True)}
    return plan(glance, overview, steps).replace(
        "| 17 | before row 17 |", "| 4 | before row 4 |"
    ), records


def build(name: str, text: str, records: dict[str, str]) -> None:
    """Write one sample folder, then run check and build on it."""
    root = OUT / name
    shutil.rmtree(root, ignore_errors=True)
    (root / "docs" / "plan" / "steps").mkdir(parents=True)
    (root / "CLAUDE.md").write_text(GOAL)
    (root / "docs" / "plan" / "PLAN.md").write_text(text)
    for path, body in records.items():
        (root / path).write_text(body)
    print(f"== {name}")
    for command in ("check", "build"):
        done = subprocess.run(
            [sys.executable, str(TOOLS / "plan_map.py"), "--root", str(root), command],
            capture_output=True,
            text=True,
            check=False,
        )
        print(f"$ plan_map.py {command} -> exit {done.returncode}")
        print((done.stdout + done.stderr).strip())


if __name__ == "__main__":
    build("small", *small())
    build("large", *large())
