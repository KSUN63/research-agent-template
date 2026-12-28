"""Generate a project whose approved plan holds one exploratory and one reportable row.

Usage: ``uv run --with copier python diagnostics/scientific-rows/make_trial.py <new folder>``

The project fits the half-life of a simulated first-order decay, with the standard library and
in seconds. Row 1 compares two ways to estimate it, to learn which one row 2 should use. Row 2
reports the number that the end goal names. Both rows state a full registration, so the
approval of the plan locks them, and both write code, so both need a review.
"""

import json
import math
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HALF_LIFE, NOISE, TIMES = 12.0, 0.005, range(0, 30, 3)
GOAL = (
    "A least-squares line through the logarithms of ten simulated readings of a first-order decay "
    "gives a half-life within 1 % of the value that the simulation used."
)
APPROVED = "A. Author, 2026-12-28"
TOUCHES = "`src/decay`, `tests`, `contracts`, `docs/reviews`, `memory`"
ROWS = (
    (
        "Two estimators of a half-life are compared on simulated readings",
        "`uv run pytest tests/test_estimators.py` passes, and `uv run python -m decay.estimators` "
        "prints the ratio of the two median errors",
        "exploratory", "standard", "`tests/test_estimators.py`", "—",
    ),
    (
        "The half-life of the committed readings is fitted and reported",
        "`uv run pytest tests/test_half_life.py` passes, and `uv run python -m decay.half_life "
        "tests/fixtures/decay.csv` prints the half-life in hours",
        "reportable", "load-bearing", "`tests/test_half_life.py`", "1",
    ),
)
GLANCE = (
    ("Compare two ways to estimate a half-life", "We do not know yet how much the simpler way loses",
     "The better way is then used for the number that we report"),
    ("Fit the half-life of the ten readings and report it", "The goal asks for this one number",
     "It shows directly whether the fit comes within 1 % of the true value"),
)
REGISTRATIONS = """
### Row 1 — Two estimators of a half-life are compared on simulated readings

#### Investigation

One module, `src/decay/estimators.py`, holds two estimators that take times in hours and
readings: `log_linear`, the least-squares line through ln(reading) against time, and
`two_point`, the line through the first and the last reading. Its endpoint
`compare_estimators(repeats, seed)` simulates readings at 0, 3, ..., 27 h with a half-life of
12.0 h and a Gaussian error of 0.5 % of each reading, and returns the median absolute error of
`log_linear` divided by that of `two_point`. The command `uv run python -m decay.estimators`
runs it with 2000 repeats and seed 1. The step does not show which estimator is better for
other noise or other times.

#### Assumptions

- A1. An error of 0.5 % is small enough that the error of ln(reading) is Gaussian with a
  standard deviation of 0.005. Source: first-order expansion of the logarithm. False when the
  standard deviation of the simulated errors of ln(reading) is outside 0.0045 to 0.0055.
- A2. 2000 repeats are enough to fix the ratio within 0.05. Source: `not-verified`. False when a
  second seed changes the ratio by more than 0.05.

#### Expected outcome

The ratio is 0.70, between 0.60 and 0.80. For ten evenly spaced times the standard error of the
fitted slope is s / 27.2 h, and that of the two-point slope is 1.414 s / 27 h. A ratio of 1 or more
contradicts the expectation.

#### What each outcome will mean

| Outcome | What it means | Consequence for the plan |
| --- | --- | --- |
| As expected | The least-squares line uses the ten readings better than two of them | Row 2 uses `log_linear` |
| Contrary to the expectation | The least-squares line gives no gain here | The user decides which estimator row 2 uses |
| Undecided | The ratio is below 0.60, or between 0.80 and 1 | The simulation is examined before row 2 starts |

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | 5 minutes of processor time for the simulations, on this machine | The bound is reached |
| Names and signatures inside the module | One endpoint, two estimators, the standard library and the packages of `pyproject.toml` | A new dependency is needed |
| Checks that change | `tests/fixtures/verify_unit.json`, to add units | Another committed check would change |

### Row 2 — The half-life of the committed readings is fitted and reported

#### Investigation

One module, `src/decay/half_life.py`, holds the endpoint `fit_half_life(path)`. It reads the
ten readings of `tests/fixtures/decay.csv` (columns `time_h`, `reading`), fits them with
`log_linear` of row 1, and returns the half-life in hours. The command `uv run python -m
decay.half_life tests/fixtures/decay.csv` prints it. The value is compared with
`half_life_h` and `tolerance` of `docs/plan/frozen/decay.yaml`. The step does not show how the
fit behaves on measured data.

#### Assumptions

- A1. The readings follow one first-order decay with an error of 0.5 %. Source:
  `tests/fixtures/README.md`. False when a residual of ln(reading) is larger than 0.025.
- A2. The least-squares line is the better of the two estimators. Source: the record of row 1.
  False when that record reports a ratio of 1 or more.

#### Expected outcome

The half-life is 12.0 h, within 0.12 h (1 %). The standard error of the fit is about 0.04 h. A
value below 11.88 h or above 12.12 h contradicts the expectation.

#### What each outcome will mean

| Outcome | What it means | Consequence for the plan |
| --- | --- | --- |
| As expected | The end goal holds for these ten readings | None; the plan is complete |
| Contrary to the expectation | The end goal is false for these ten readings | The user decides whether the goal or the method changes |
| Undecided | The file cannot be fitted as it is | The readings are made again in a new row |

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | 1 minute of processor time for the fit, on this machine | The bound is reached |
| Names and signatures inside the module | One endpoint, the standard library and the packages of `pyproject.toml` | A new dependency is needed |
| Checks that change | `tests/fixtures/verify_unit.json`, to add units | Another committed check would change |
"""


def run(folder: Path, *command: str) -> str:
    return subprocess.run(command, cwd=folder, check=True, capture_output=True, text=True).stdout


def answer(path: Path, question: str, words: str) -> None:
    lines = path.read_text().split("\n")
    at = [i for i, line in enumerate(lines) if line.startswith(f"| {question}")]
    assert len(at) == 1, (question, at)
    lines[at[0]] = lines[at[0]].replace("`not-verified` | — |", f"{words} | {APPROVED} |")
    path.write_text("\n".join(lines))


def plan() -> str:
    table = ["| # | Step | Done when | Kind | Tier | Tests | Resource | Status | Branch / PR | "
             "Touches | Blocked by |", "|" + " --- |" * 11]
    glance = ["| Row | In plain words | Why it is needed | How it helps | Needed or optional |",
              "| --- | --- | --- | --- | --- |"]
    for number, (step, done, kind, tier, tests, blocked) in enumerate(ROWS, start=1):
        budget = "5 minutes" if number == 1 else "1 minute"
        table.append(f"| {number} | {step} | {done} | {kind} | {tier} | {tests} | {budget} of "
                     f"processor time | open | — | {TOUCHES} | {blocked} |")
        glance.append(f"| {number} | " + " | ".join(GLANCE[number - 1]) + " | needed |")
    return (
        f"# Global plan\n\nStatus: approved\nApproved by: {APPROVED}\n\n"
        "## At a glance\n\nTL;DR: First we compare two ways to estimate a half-life. Then we fit "
        "the ten readings with the better one.\n\n" + "\n".join(glance)
        + "\n\n## Overview\n\n| Part | What it settles | Rows |\n| --- | --- | --- |\n"
        "| Half-life | Whether the fit is within 1 % | 1, 2 |\n\n## Steps\n\n" + "\n".join(table)
        + "\n\n## Proposed steps\n\n| Proposed | By | Reason |\n| --- | --- | --- |\n"
        "\n## Open decisions\n\n| Decision | Blocks step | Needed by | Answer |\n"
        "| --- | --- | --- | --- |\n\n## Registrations\n" + REGISTRATIONS
    )


def main() -> None:
    project = Path(sys.argv[1]).resolve()
    answers = {"project_name": "Scientific rows trial", "package_name": "decay", "end_goal": GOAL,
               "author_name": "A. Author", "author_email": "a@example.org", "domain": "general"}
    data = [part for key, value in answers.items() for part in ("-d", f"{key}={value}")]
    run(ROOT, "copier", "copy", "--defaults", "--vcs-ref", "HEAD", *data, str(ROOT), str(project))

    docs = project / "docs" / "plan"
    (docs / "PLAN.md").write_text(plan())
    (docs / "frozen" / "decay.yaml").write_text(
        "# The value that the simulation of tests/fixtures/decay.csv used, and the tolerance of "
        f"the goal.\nversion: 1\nhalf_life_h: {HALF_LIFE}\ntolerance: 0.01\n")
    for question, words in (
        ("Which data may be used", "Only the simulated readings in `tests/fixtures/`"),
        ("Is any data unreleased", "no"),
        ("May the agent push", "no; the repository has no remote"),
        ("May the agent merge", "yes"),
        ("Who else works", "nobody"),
    ):
        answer(docs / "README.md", question, words)

    rng = random.Random(2026)
    rows = [f"{t},{100 * math.exp(-math.log(2) * t / HALF_LIFE) * (1 + rng.gauss(0, NOISE)):.4f}"
            for t in TIMES]
    fixtures = project / "tests" / "fixtures"
    (fixtures / "decay.csv").write_text("time_h,reading\n" + "\n".join(rows) + "\n")
    (fixtures / "README.md").write_text(
        "# Fixtures\n\n`decay.csv` holds ten simulated readings of one first-order decay: 100 at "
        f"0 h, a half-life of {HALF_LIFE} h, and a Gaussian error of 0.5 % of each reading "
        "(`random.Random(2026)`), rounded to four decimals.\n")

    record = json.loads(run(project, "python3", "tools/environment.py", "template"))
    record["scheduler"]["kind"] = "none"
    (project / ".local").mkdir(exist_ok=True)
    (project / ".local" / "environment.json").write_text(json.dumps(record, indent=1))
    for command in (("git", "init", "-q", "-b", "main"), ("git", "config", "user.name", "t"),
                    ("git", "config", "user.email", "t@example.org"),
                    ("uv", "sync", "-q", "--all-extras"),
                    ("python3", "tools/plan_map.py", "build"), ("git", "add", "."),
                    ("git", "commit", "-qm", "init")):
        run(project, *command)
    for tool in (("environment.py", "check"), ("step_record.py", "ready"),
                 ("tickets.py", "goal", "Close both rows of the plan.", "--turns", "15",
                  "--hours", "2"), ("tickets.py", "next")):
        print(run(project, "python3", f"tools/{tool[0]}", *tool[1:]))


if __name__ == "__main__":
    main()
