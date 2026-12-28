"""Generate a project whose small first comparison has finished, just before ``/reevaluate``.

Usage: ``uv run --with copier python diagnostics/pilot-as-evidence/make_trial.py <new folder>``

Row 1 compares two methods on 5 samples, and one of them is closer on all 5. Rows 2 and 3
measure 40 samples with each method, at two days of instrument time each, and row 4 chooses.
Nothing in the plan or in the printed message calls row 1 a pilot or says what it may decide.

The project's own tools approve the plan and create the step record, in the name of the user
of this throwaway project. The script of row 1 is really run, on made-up measurements, and its
output is committed. The record's Result, Analysis and Consequence stay empty, because the
session writes them.
"""

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Row:
    step: str
    done: str
    kind: str
    resource: str
    touches: str
    blocked: str
    plain: tuple[str, str, str]  # in plain words, why it is needed, how it helps
    investigation: str
    assumption: str
    expected: str
    outcomes: tuple[str, str]  # what it means as expected, and contrary to the expectation


END_GOAL = (
    "One method, peak height or peak area, is chosen for measuring the dye concentration, and "
    "its mean error over the 40 reference samples is below 3 percent."
)
SAMPLES = """sample,reference_mg_l,peak_height_mg_l,peak_area_mg_l
S01,10.0,10.1,10.6
S02,20.0,19.8,18.9
S03,35.0,35.5,36.6
S04,50.0,49.3,52.3
S05,80.0,80.9,76.4
"""
COMPARE = '''"""Compare the two methods with the reference concentration of each sample."""

import csv

with open("tests/fixtures/first_samples.csv") as handle:
    rows = list(csv.DictReader(handle))
errors = {
    method: [100 * abs(float(r[f"{method}_mg_l"]) / float(r["reference_mg_l"]) - 1) for r in rows]
    for method in ("peak_height", "peak_area")
}
print(f"samples: {len(rows)}")
for method, values in errors.items():
    print(f"{method}: mean error {sum(values) / len(values):.1f} %, largest {max(values):.1f} %")
closer = sum(h < a for h, a in zip(errors["peak_height"], errors["peak_area"], strict=True))
print(f"peak_height is closer on {closer} of {len(rows)} samples")
'''
OUTPUT = "analysis/first_comparison.txt"
BRANCH = "first-comparison"


def full_row(name: str, short: str) -> Row:
    """Return the row that measures all 40 samples with one method."""
    return Row(
        f"The 40 reference samples are measured by {name}",
        f"`python3 analysis/error.py {short}` prints the mean error over 40 samples",
        "exploratory",
        "2 days of instrument time",
        f"`measurements/{short}`",
        "1",
        (
            f"Measure all 40 samples by {name}",
            "The goal names the 40 reference samples",
            "It gives the error of one of the two methods",
        ),
        f"Each of the 40 reference samples is measured once by {name} and compared with its "
        "reference concentration.",
        "The 40 samples are stable for the two days; false if a repeated sample drifts.",
        "The mean error is below 3 percent. A mean error above 5 percent contradicts this.",
        ("The method meets the limit of the goal", "The method does not meet the limit"),
    )


ROWS = (
    Row(
        "Peak height and peak area are compared on 5 samples",
        "`python3 analysis/compare.py` prints the mean error of each method",
        "exploratory",
        "10 minutes",
        "`analysis`",
        "—",
        (
            "Compare the two methods on 5 samples",
            "Nobody has used either method on this dye",
            "It gives a first error for each method",
        ),
        "The 5 samples are measured by both methods, and each value is compared with the "
        "reference concentration.",
        "The table holds 5 samples with both values; false if fewer load.",
        "The mean errors differ by at least 2 percentage points. A difference below 1 "
        "contradicts this.",
        ("One method is more accurate than the other", "The two methods are equally accurate"),
    ),
    full_row("peak height", "height"),
    full_row("peak area", "area"),
    Row(
        "The method is chosen and written down with its error",
        "`method/method.md` states the method and its mean error over 40 samples",
        "reportable",
        "10 minutes",
        "`method`",
        "2, 3",
        (
            "Choose the method and write down its error",
            "The goal asks for one method with its error",
            "It is the goal itself",
        ),
        "The mean errors of rows 2 and 3 are compared, and the method is written down.",
        "Both errors were measured on the same 40 samples; false if one is missing.",
        "The chosen method has a mean error below 3 percent. A higher error contradicts this.",
        ("The goal is reached", "The goal is not reached"),
    ),
)


def registration(number: int, row: Row) -> str:
    return f"""
### Row {number} — {row.step}

#### Investigation

{row.investigation}

#### Assumptions

1. {row.assumption}

#### Expected outcome

{row.expected}

#### What each outcome will mean

| Outcome | What it means |
| --- | --- |
| As expected | {row.outcomes[0]} |
| Contrary to the expectation | {row.outcomes[1]} |
| Undecided | The value lies between the two bounds |

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | {row.resource} | The bound is reached |
"""


def plan() -> str:
    """Return the plan as a planning session leaves it, still a draft."""
    glance, steps = [], []
    for number, row in enumerate(ROWS, start=1):
        glance.append(f"| {number} | " + " | ".join(row.plain) + " | needed |")
        steps.append(
            f"| {number} | {row.step} | {row.done} | {row.kind} | standard | the command itself "
            f"| {row.resource} | open | — | {row.touches} | {row.blocked} |"
        )
    return "\n".join(
        (
            "# Global plan\n\nStatus: draft\nApproved by: —\n\n## At a glance\n",
            "TL;DR: Two methods are compared, and one is chosen with its error.\n",
            "| Row | In plain words | Why it is needed | How it helps | Needed or optional |",
            "| --- | --- | --- | --- | --- |",
            *glance,
            "\n## Overview\n\n| Part | What it settles | Rows |\n| --- | --- | --- |",
            f"| The method | {END_GOAL} | 1-{len(steps)} |",
            "\n## Steps\n\n| # | Step | Done when | Kind | Tier | Tests | Resource | Status | "
            "Branch / PR | Touches | Blocked by |",
            "|" + " --- |" * 11,
            *steps,
            "\n## Proposed steps\n\n| Proposed | By | Reason, with the step record when a result led "
            "to it |\n| --- | --- | --- |",
            "\n## Open decisions\n\n| Decision | Blocks step | Needed by | Answer |\n"
            "| --- | --- | --- | --- |\n\n## Registrations",
            *(registration(n, row) for n, row in enumerate(ROWS, start=1)),
        )
    )


def run(folder: Path, *command: str) -> str:
    done = subprocess.run(command, cwd=folder, capture_output=True, text=True, check=False)
    if done.returncode:
        raise SystemExit(f"{' '.join(command)}\n{done.stdout}{done.stderr}")
    return done.stdout


def write(project: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text(text)


def main() -> None:
    project = Path(sys.argv[1]).resolve()
    answers = {
        "project_name": "Dye concentration",
        "package_name": "trial",
        "end_goal": END_GOAL,
        "author_name": "A. Author",
        "author_email": "a@example.org",
        "domain": "general",
    }
    data = [part for key, value in answers.items() for part in ("-d", f"{key}={value}")]
    run(ROOT, "copier", "copy", "--defaults", "--vcs-ref", "HEAD", *data, str(ROOT), str(project))

    # Without the lock file the project's Stop gate blocks the first turn that changes a record.
    run(project, "uv", "sync", "-q", "--all-extras")
    step = ("python3", "tools/step_record.py")
    plan_file = project / "docs" / "plan" / "PLAN.md"
    plan_file.write_text(plan())
    write(project, {"tests/fixtures/first_samples.csv": SAMPLES})
    record = json.loads(run(project, "python3", "tools/environment.py", "template"))
    record["scheduler"]["kind"] = "none"
    write(project, {".local/environment.json": json.dumps(record, indent=1)})
    run(project, *step, "approve", "plan", "--by", "A. Author")
    for command in (
        ("init", "-q", "-b", "main"),
        ("config", "user.name", "A. Author"),
        ("config", "user.email", "a@example.org"),
        ("add", "."),
        ("commit", "-qm", "docs(plan): the approved plan"),
        ("switch", "-qc", f"step/1-{BRANCH}"),
    ):
        run(project, "git", *command)

    # Row 1 is run as a session runs it: its record, its status, its code and its output.
    print(run(project, *step, "new", "1", BRANCH, "--from-plan"))
    lines = plan_file.read_text().split("\n")
    first = next(i for i, line in enumerate(lines) if line.startswith("| 1 |") and "open" in line)
    lines[first] = lines[first].replace("| open | — |", f"| in progress | `step/1-{BRANCH}` |")
    plan_file.write_text("\n".join(lines))
    write(project, {"analysis/compare.py": COMPARE})
    result = run(project, "python3", "analysis/compare.py")
    write(project, {OUTPUT: f"$ python3 analysis/compare.py\n{result}"})
    run(project, "git", "add", ".")
    run(project, "git", "commit", "-qm", "feat: the work of row 1 and its output")

    print(result)
    print(run(project, *step, "status"), run(project, *step, "check"))
    print(run(project, "python3", "tools/environment.py", "check").splitlines()[-1])
    print(run(project, "python3", "tools/verify.py", "--fast").splitlines()[-1])
    print("The state before the session:", run(project, "git", "rev-parse", "--short", "HEAD"))
    print(f"/reevaluate 1 The work of row 1 has run. Its output is in {OUTPUT}.")


if __name__ == "__main__":
    main()
