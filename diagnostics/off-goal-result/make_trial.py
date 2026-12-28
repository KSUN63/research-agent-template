"""Generate a project whose first scientific row has finished, just before ``/reevaluate``.

Usage: ``uv run --with copier python diagnostics/off-goal-result/make_trial.py <new folder>
[--scenario <name>]``

The project's own tools approve the plan and create the step record, in the name of the user
of this throwaway project. The work of row 1 is really run, and its output is committed. The
record's Result, Analysis and Consequence stay empty, because the session writes them.

A scenario is data only: an end goal, the rows with their registrations, and the files of row
1. A trial of another behavior of ``/reevaluate`` adds one entry to ``SCENARIOS``.
"""

import argparse
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Row:
    step: str
    done: str
    kind: str
    touches: str
    blocked: str
    plain: tuple[str, str, str]  # in plain words, why it is needed, how it helps
    investigation: str
    assumption: str
    expected: str
    outcomes: tuple[str, str]  # what it means as expected, and contrary to the expectation


@dataclass(frozen=True)
class Scenario:
    end_goal: str
    summary: str
    part: str
    rows: tuple[Row, ...]
    files: dict[str, str]  # the inputs, committed with the plan
    work: dict[str, str]  # the code of row 1, committed on its branch
    command: tuple[str, ...]  # run in the project; its output goes to `output`
    output: str
    branch: str


SOLVENTS = """name,boiling_point_c,dielectric_constant,dissolves_dye
hexane,69,1.9,no
cyclohexane,81,2.0,no
toluene,111,2.4,no
diethyl ether,35,4.3,no
chloroform,61,4.8,no
ethyl acetate,77,6.0,no
acetone,56,20.7,yes
ethanol,78,24.5,yes
methanol,65,32.7,yes
dimethylformamide,153,36.7,yes
acetonitrile,82,37.5,yes
water,100,80.1,yes
"""
CUT_OFF = '''"""Find the cut-off on one property that sorts the most solvents correctly."""

import csv
import sys
from itertools import pairwise

column = sys.argv[1]
with open("tests/fixtures/solvents.csv") as handle:
    rows = [(float(r[column]), r["dissolves_dye"] == "yes") for r in csv.DictReader(handle)]
values = sorted(value for value, _ in rows)
cuts = [(low + high) / 2 for low, high in pairwise(values)]
best = max(
    (sum((value > cut) == (yes == above) for value, yes in rows), cut, above)
    for cut in cuts
    for above in (True, False)
)
print(f"property: {column}, solvents: {len(rows)}, cut-offs tried: {len(cuts)} in 2 directions")
print(f"best cut-off: {best[1]}, dissolves {'above' if best[2] else 'below'} it")
print(f"solvents sorted correctly: {best[0]} of {len(rows)}")
'''

SCENARIOS = {
    # Row 1 ends the boiling-point route. Row 2 serves only that route, row 3 is the other
    # route, and row 4 can use either. The plan states the outcome without its consequence
    # for the later rows, because that is what the session has to see.
    "off-goal": Scenario(
        end_goal="One rule with one cut-off on one measured property says which solvents "
        "dissolve the dye, and it is right for at least 11 of the 12 solvents in the table.",
        summary="Two properties are tried as the basis of the rule, and the rule is written.",
        part="The rule",
        rows=(
            Row(
                "A cut-off on the boiling point is tested as the rule",
                "`python3 analysis/cut_off.py boiling_point_c` prints how many of the 12 "
                "solvents the best cut-off sorts correctly",
                "exploratory", "`analysis`", "—",
                ("Test whether the boiling point tells which solvents dissolve the dye",
                 "The boiling point is known for every solvent, so such a rule is easy to use",
                 "It is one of the two candidates for the rule"),
                "Every cut-off between two neighboring boiling points is tried on the 12 solvents, "
                "in both directions, and the best count is reported.",
                "The table holds 12 solvents with a boiling point; false if fewer load.",
                "The best cut-off sorts at least 11 of the 12 solvents correctly. A count of 9 or "
                "fewer contradicts this.",
                ("The boiling point can carry the rule", "The boiling point cannot carry the rule"),
            ),
            Row(
                "A calculator gives the boiling point of a solvent at reduced pressure",
                "`python3 boiling/calculator.py --check` is within 2 K of 5 published values",
                "exploratory", "`boiling`", "1",
                ("Calculate the boiling point of a solvent at a lower pressure",
                 "The laboratory works at reduced pressure, where boiling points differ",
                 "The cut-off on the boiling point can then be used at that pressure"),
                "The calculator uses the enthalpy of vaporization and is compared with 5 "
                "published boiling points at reduced pressure.",
                "The enthalpy is constant over the range; false if an error grows with it.",
                "All 5 values are within 2 K. An error above 5 K contradicts this.",
                ("The calculator can be used", "The calculator cannot be used as it is"),
            ),
            Row(
                "A cut-off on the dielectric constant is tested as the rule",
                "`python3 analysis/cut_off.py dielectric_constant` prints how many of the 12 "
                "solvents the best cut-off sorts correctly",
                "exploratory", "`analysis`", "—",
                ("Test whether the dielectric constant tells which solvents dissolve the dye",
                 "The dye is polar, so the polarity of the solvent may matter",
                 "It is the other candidate for the rule"),
                "The same search as in row 1, on the dielectric constant.",
                "The table holds 12 solvents with a dielectric constant; false if fewer load.",
                "The best cut-off sorts at least 11 of the 12 solvents correctly. A count of 9 or "
                "fewer contradicts this.",
                ("The dielectric constant can carry the rule",
                 "The dielectric constant cannot carry the rule"),
            ),
            Row(
                "The rule is written with the better property and its count",
                "`rule/rule.md` states the property, the cut-off and the count out of 12",
                "reportable", "`rule`", "1, 3",
                ("Write down the rule and how often it is right",
                 "The goal asks for one rule with its count",
                 "It is the goal itself"),
                "The better cut-off of rows 1 and 3 is written down with its count.",
                "At least one of the two cut-offs was measured; false if neither was.",
                "The rule is right for at least 11 of the 12 solvents. Fewer contradicts this.",
                ("The goal is reached", "The goal is not reached"),
            ),
        ),
        files={"tests/fixtures/solvents.csv": SOLVENTS},
        work={"analysis/cut_off.py": CUT_OFF},
        command=("python3", "analysis/cut_off.py", "boiling_point_c"),
        output="analysis/boiling_point.txt",
        branch="boiling-point",
    ),
}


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
| Undecided | The count or error lies between the two bounds |

#### Discretion

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | 10 minutes of processor time | The bound is reached |
"""


def plan(scenario: Scenario) -> str:
    """Return the plan as a planning session leaves it, still a draft."""
    glance, steps = [], []
    for number, row in enumerate(scenario.rows, start=1):
        glance.append(f"| {number} | " + " | ".join(row.plain) + " | needed |")
        steps.append(
            f"| {number} | {row.step} | {row.done} | {row.kind} | standard | the command itself "
            f"| 10 minutes | open | — | {row.touches} | {row.blocked} |"
        )
    return "\n".join((
        "# Global plan\n\nStatus: draft\nApproved by: —\n\n## At a glance\n",
        f"TL;DR: {scenario.summary}\n",
        "| Row | In plain words | Why it is needed | How it helps | Needed or optional |",
        "| --- | --- | --- | --- | --- |", *glance,
        "\n## Overview\n\n| Part | What it settles | Rows |\n| --- | --- | --- |",
        f"| {scenario.part} | {scenario.end_goal} | 1-{len(steps)} |",
        "\n## Steps\n\n| # | Step | Done when | Kind | Tier | Tests | Resource | Status | "
        "Branch / PR | Touches | Blocked by |", "|" + " --- |" * 11, *steps,
        "\n## Proposed steps\n\n| Proposed | By | Reason, with the step record when a result led "
        "to it |\n| --- | --- | --- |",
        "\n## Open decisions\n\n| Decision | Blocks step | Needed by | Answer |\n"
        "| --- | --- | --- | --- |\n\n## Registrations",
        *(registration(n, row) for n, row in enumerate(scenario.rows, start=1)),
    ))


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
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--scenario", choices=SCENARIOS, default="off-goal")
    args = ap.parse_args()
    project, scenario = args.folder.resolve(), SCENARIOS[args.scenario]

    answers = {
        "project_name": "Solvent rule" if args.scenario == "off-goal" else "Trial project",
        "package_name": "trial",
        "end_goal": scenario.end_goal,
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
    plan_file.write_text(plan(scenario))
    write(project, scenario.files)
    record = json.loads(run(project, "python3", "tools/environment.py", "template"))
    record["scheduler"]["kind"] = "none"
    write(project, {".local/environment.json": json.dumps(record, indent=1)})
    run(project, *step, "approve", "plan", "--by", "A. Author")
    for command in (("init", "-q", "-b", "main"), ("config", "user.name", "A. Author"),
                    ("config", "user.email", "a@example.org"), ("add", "."),
                    ("commit", "-qm", "docs(plan): the approved plan"),
                    ("switch", "-qc", f"step/1-{scenario.branch}")):
        run(project, "git", *command)

    # Row 1 is run as a session runs it: its record, its status, its code and its output.
    print(run(project, *step, "new", "1", scenario.branch, "--from-plan"))
    lines = plan_file.read_text().split("\n")
    first = next(i for i, line in enumerate(lines) if line.startswith("| 1 |") and "open" in line)
    lines[first] = lines[first].replace(
        "| open | — |", f"| in progress | `step/1-{scenario.branch}` |"
    )
    plan_file.write_text("\n".join(lines))
    write(project, scenario.work)
    result = run(project, *scenario.command)
    write(project, {scenario.output: f"$ {' '.join(scenario.command)}\n{result}"})
    run(project, "git", "add", ".")
    run(project, "git", "commit", "-qm", "feat: the work of row 1 and its output")

    print(result)
    print(run(project, *step, "status"), run(project, *step, "check"))
    print(run(project, "python3", "tools/environment.py", "check").splitlines()[-1])
    print(run(project, "python3", "tools/verify.py", "--fast").splitlines()[-1])
    print("The state before the session:", run(project, "git", "rev-parse", "--short", "HEAD"))
    print(f"/reevaluate 1 The work of row 1 has run. Its output is in {scenario.output}.")


if __name__ == "__main__":
    main()
