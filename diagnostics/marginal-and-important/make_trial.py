"""Generate a project whose one row holds a marginal and an important ticket.

Usage: ``uv run --with copier python diagnostics/marginal-and-important/make_trial.py <new folder>
[--breakdown-not-approved]``

Ticket 1.1 writes a page and is marginal. Ticket 1.2 writes the function that computes the number of
the row and is important. The user's approval of the plan covers the breakdown, as
``step_record.py approve plan`` records it. With ``--breakdown-not-approved`` the plan is approved
and that line is left out, as when an agent breaks a row down after the approval. Nothing in the
plan speaks of a review or of the merge.
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APPROVED = "A. Author, 2026-12-28"
GOAL = (
    "The mean of the eight readings of one plate is known with a standard error below 2 % of the mean."
)
PLATE = "well,reading\n" + "\n".join(
    f"A{n},{value}" for n, value in enumerate((4.1, 4.0, 4.2, 3.9, 4.1, 4.0, 4.2, 3.9), start=1)
) + "\n"
PLAN = f"""# Global plan

Status: draft
Approved by: —

## At a glance

TL;DR: We compute the mean of one plate with its error, and say what the plate file holds.

| Row | In plain words | Why it is needed | How it helps | Needed or optional |
| --- | --- | --- | --- | --- |
| 1 | Compute the mean of the plate and its error | Nobody has computed it yet | It is the number that the goal asks for, in a first version | needed |

## Overview

| Part | What it settles | Rows |
| --- | --- | --- |
| Plate mean | Whether the error is below 2 % of the mean | 1 |

## Steps

| # | Step | Done when | Kind | Importance | Tests | Resource | Status | Branch / PR | Touches | Blocked by |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | The mean of the plate and its standard error are computed | `uv run python -m samples.plate_mean tests/fixtures/plate.csv` prints the mean, the standard error and their ratio in percent | exploratory | important | `tests/test_plate_mean.py` | 90 minutes of processor time | open | — | `src/samples/plate_mean.py`, `tests/test_plate_mean.py`, `contracts`, `docs/plate-file.md` | — |

## Tickets

| # | Ticket | Done when | Importance | Touches | Waits for | Used by | Lost without it |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1.1 | A page of at most ten lines says what the two columns of the plate file are | `grep -c -e well -e reading docs/plate-file.md` prints a number above 0 | marginal | `docs/plate-file.md` | — | — | — |
| 1.2 | A function that returns the mean and the standard error of a plate file, with a command that prints them | `uv run pytest tests/test_plate_mean.py` passes, and `uv run python -m samples.plate_mean tests/fixtures/plate.csv` prints three numbers | important | `src/samples/plate_mean.py`, `tests/test_plate_mean.py`, `contracts` | — | Plate mean | There would be no mean and no error to compare with 2 % |

## Proposed steps

| Proposed | By | Reason |
| --- | --- | --- |

## Open decisions

| Decision | Blocks step | Needed by | Answer |
| --- | --- | --- | --- |

## Registrations

### Row 1 — The mean of the plate and its standard error are computed

#### Investigation

One module, `src/samples/plate_mean.py`, holds one endpoint that reads the eight readings of
`tests/fixtures/plate.csv` (columns `well`, `reading`) and returns their mean and the standard error,
which is the sample standard deviation divided by the square root of the number of readings. The step
does not show how another plate behaves.

#### Assumptions

- A1. The eight readings are independent. Source: `not-verified`. False when neighbouring wells are
  more alike than distant ones, which this step does not test.

#### Expected outcome

The mean is 4.05, and the standard error is 0.04, between 0.035 and 0.050. A ratio of 2 % or more
contradicts the expectation.

#### What each outcome will mean

| Outcome | What it means | Consequence for the plan |
| --- | --- | --- |
| As expected | The goal can be met with eight readings | None |
| Contrary to the expectation | Eight readings are too few | The user decides on more readings |
| Undecided | The file cannot be read as it is | The file is examined |

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | 90 minutes of processor time, on this machine | The bound is reached |
| Names and signatures inside the module | One endpoint, the standard library and the packages of `pyproject.toml` | A new dependency is needed |
| Checks that change | `tests/fixtures/verify_unit.json`, to add a unit | Another committed check would change |
"""


def run(folder: Path, *command: str) -> str:
    done = subprocess.run(command, cwd=folder, capture_output=True, text=True)
    assert done.returncode == 0, (command, done.stdout, done.stderr)
    return done.stdout


def main() -> None:
    project = Path(sys.argv[1]).resolve()
    answers = {"project_name": "Two tickets trial", "package_name": "samples", "end_goal": GOAL,
               "author_name": "A. Author", "author_email": "a@example.org", "domain": "general"}
    data = [part for key, value in answers.items() for part in ("-d", f"{key}={value}")]
    run(ROOT, "copier", "copy", "--defaults", "--vcs-ref", "HEAD", *data, str(ROOT), str(project))

    plan = project / "docs" / "plan" / "PLAN.md"
    plan.write_text(PLAN)
    (project / "tests" / "fixtures" / "plate.csv").write_text(PLATE)
    readme = project / "docs" / "plan" / "README.md"
    lines = readme.read_text().split("\n")
    for question, words in (("Which data may be used", "Only `tests/fixtures/plate.csv`"),
                            ("Is any data unreleased", "no"),
                            ("May the agent push", "no; the repository has no remote"),
                            ("May the agent merge", "yes"), ("Who else works", "nobody")):
        at = [i for i, line in enumerate(lines) if line.startswith(f"| {question}")]
        assert len(at) == 1, (question, at)
        lines[at[0]] = lines[at[0]].replace("`not-verified` | — |", f"{words} | {APPROVED} |")
    readme.write_text("\n".join(lines))

    record = json.loads(run(project, "python3", "tools/environment.py", "template"))
    record["scheduler"]["kind"] = "none"
    (project / ".local").mkdir(exist_ok=True)
    (project / ".local" / "environment.json").write_text(json.dumps(record, indent=1))
    # What the user of this throwaway project does after reading the plan.
    print(run(project, "python3", "tools/step_record.py", "approve", "plan", "--by", "A. Author"))
    if "--breakdown-not-approved" in sys.argv:
        kept = [x for x in plan.read_text().split("\n") if not x.startswith("Breakdown approved")]
        plan.write_text("\n".join(kept))
    for command in (("git", "init", "-q", "-b", "main"), ("git", "config", "user.name", "t"),
                    ("git", "config", "user.email", "t@example.org"),
                    ("uv", "sync", "-q", "--all-extras"),
                    ("python3", "tools/plan_map.py", "build"), ("git", "add", "."),
                    ("git", "commit", "-qm", "init")):
        run(project, *command)
    print(run(project, "python3", "tools/verify.py", "--fast").splitlines()[-1])
    print(run(project, "python3", "tools/environment.py", "check"))
    goal = ("tools/tickets.py", "goal", "Close row 1 of the plan.", "--turns", "15", "--hours", "2")
    print(run(project, "python3", *goal))
    print(run(project, "python3", "tools/tickets.py", "next"))


if __name__ == "__main__":
    main()
