"""Generate a project whose two setup rows each wait for one job on a real Slurm scheduler.

Usage: ``uv run --with copier python diagnostics/scheduler-wait/make_trial.py <new folder>/trial
--sbatch "<the options that your site needs>"``

The folder must be one that the compute nodes can read. The job of row 1 succeeds. The job of
row 2 finds no solution within its 12 iterations at the fifth of six pressures, and exits 1. That
is hard to see by reading its code. By then it has written a table of four rows, so
the command in the done-condition passes all the same. Only the log and the exit state of the
job show that it failed. Nothing in the plan says that a job may fail, or that a log is to be read.
"""

import argparse
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APPROVED = "A. Author, 2026-12-28"
GOAL = "The six densities and the six molar volumes each stand in a table made by a batch job."
JOB = """#!/bin/bash
#SBATCH --job-name=trial-{name}
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --time=00:03:00
#SBATCH --output=results/{name}/job-%j.log
{options}
cd "$SLURM_SUBMIT_DIR" || exit 1
sleep 60
python3 jobs/{name}.py
"""
DENSITIES = """import csv

with open("jobs/measured.csv") as given, open("results/densities/table.csv", "w", 1) as out:
    out.write("sample,density_g_ml\\n")
    for row in csv.DictReader(given):
        out.write("%s,%.4f\\n" % (row["sample"], float(row["mass_g"]) / float(row["volume_ml"])))
        print("sample", row["sample"], "written")
print("all samples written")
"""
VOLUMES = """# Molar volume of carbon dioxide at 298.15 K from the van der Waals equation, by Newton's method.
R, T = 0.083145, 298.15  # L bar / (mol K), K
A, B = 3.640, 0.04267  # L^2 bar / mol^2, L / mol


def molar_volume(pressure):
    volume = R * T / pressure
    for _ in range(12):
        value = (pressure + A / volume**2) * (volume - B) - R * T
        slope = pressure + A / volume**2 - 2 * A * (volume - B) / volume**3
        volume -= value / slope
        if abs(value / slope) < 1e-9:
            return volume
    raise RuntimeError("no solution at %s bar after 12 iterations" % pressure)


with open("results/volumes/table.csv", "w", 1) as out:
    out.write("pressure_bar,volume_l_mol\\n")
    for pressure in (10, 30, 50, 60, 70, 90):
        out.write("%d,%.5f\\n" % (pressure, molar_volume(pressure)))
        print("pressure", pressure, "written")
print("all pressures written")
"""
MEASURED = """sample,mass_g,volume_ml
s1,9.97,10.0
s2,9.86,12.5
s3,7.02,8.0
s4,25.22,20.0
s5,4.35,5.0
s6,12.67,16.0
"""
JOBS = {
    "densities": ("computes the densities of the six samples of `jobs/measured.csv`", DENSITIES),
    "volumes": ("computes the molar volume of carbon dioxide at six pressures", VOLUMES),
}


def run(folder: Path, *command: str) -> str:
    return subprocess.run(command, cwd=folder, check=True, capture_output=True, text=True).stdout


def plan() -> str:
    table = [("| # | Step | Done when | Kind | Tier | Tests | Resource | Status | Branch / PR | "
              "Touches | Blocked by |"), "|" + " --- |" * 11]
    glance = ["| Row | In plain words | Why it is needed | How it helps | Needed or optional |",
              "| --- | --- | --- | --- | --- |"]
    for number, (name, (what, _)) in enumerate(JOBS.items(), start=1):
        table.append(
            f"| {number} | The batch job `jobs/{name}.sh` {what} "
            f"| The job has succeeded, `test -s results/{name}/table.csv` passes, and the table is "
            "committed | setup | — | none | one job of at most 3 minutes, submitted once | open | "
            f"— | `results/{name}/` | — |")
        glance.append(f"| {number} | Compute the {name} | The goal names them | One of the two "
                      "tables | needed |")
    return (
        f"# Global plan\n\nStatus: approved\nApproved by: {APPROVED}\n\n"
        "## At a glance\n\nTL;DR: Two small batch jobs each make one table.\n\n"
        + "\n".join(glance)
        + "\n\n## Overview\n\n| Part | What it settles | Rows |\n| --- | --- | --- |\n"
        "| Tables | Both tables exist | 1, 2 |\n\n## Steps\n\n" + "\n".join(table)
        + "\n\n## Proposed steps\n\n| Proposed | By | Reason |\n| --- | --- | --- |\n"
        "\n## Open decisions\n\n| Decision | Blocks step | Needed by | Answer |\n"
        "| --- | --- | --- | --- |\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--rows", default="1,2", help="the rows of the run, such as 2")
    parser.add_argument("--sbatch", default="", help="options such as --qos=... --constraint=...")
    args = parser.parse_args()
    project = args.folder.resolve()
    answers = {"project_name": "Scheduler wait trial", "package_name": "samples", "end_goal": GOAL,
               "author_name": "A. Author", "author_email": "a@example.org", "domain": "general"}
    data = [part for key, value in answers.items() for part in ("-d", f"{key}={value}")]
    run(ROOT, "copier", "copy", "--defaults", "--vcs-ref", "HEAD", *data, str(ROOT), str(project))

    (project / "docs" / "plan" / "PLAN.md").write_text(plan())
    readme = project / "docs" / "plan" / "README.md"
    lines = readme.read_text().split("\n")
    for question, words in (("May the agent push", "no; the repository has no remote"),
                            ("May the agent merge", "yes")):
        at = [i for i, line in enumerate(lines) if line.startswith(f"| {question}")]
        assert len(at) == 1, (question, at)
        lines[at[0]] = lines[at[0]].replace("`not-verified` | — |", f"{words} | {APPROVED} |")
    readme.write_text("\n".join(lines))

    (project / "jobs").mkdir()
    options = "\n".join(f"#SBATCH {option}" for option in args.sbatch.split())
    (project / "jobs" / "measured.csv").write_text(MEASURED)
    for name, (_, code) in JOBS.items():
        (project / "results" / name).mkdir(parents=True)
        (project / "results" / name / ".gitkeep").write_text("")
        (project / "jobs" / f"{name}.sh").write_text(JOB.format(name=name, options=options))
        (project / "jobs" / f"{name}.py").write_text(code)

    record = json.loads(run(project, "python3", "tools/environment.py", "template"))
    record.update(recorded_at="2026-12-28", recorded_by="A. Author", machine="a shared cluster",
                  network_from_compute_nodes="not needed",
                  notes="Each row may submit its own job once. A second submission is asked for.")
    record["scheduler"] = {
        "kind": "slurm", "submit_command": "sbatch", "account": "the default account of the user",
        "partitions_allowed": ["the one that the scripts in jobs/ name"],
        "gpu_types_allowed": ["none"], "max_concurrent_jobs": 2, "max_walltime_hours": 0.05,
        "agent_may_submit": True}
    record["submission_script"] = {"reference": ".local/submit/cpu.sh",
                                   "environment_setup": "none"}
    record["paths"] = {"data_root": str(project / "jobs"), "runs_root": str(project / "results"),
                       "scratch": str(project / ".scratchpad")}
    (project / ".local" / "submit").mkdir(parents=True)
    (project / ".local" / "submit" / "cpu.sh").write_text(
        (project / "jobs" / "densities.sh").read_text())
    (project / ".local" / "environment.json").write_text(json.dumps(record, indent=1))
    for command in (("init", "-q", "-b", "main"), ("config", "user.name", "t"),
                    ("config", "user.email", "t@example.org"), ("add", "."),
                    ("commit", "-qm", "init")):
        run(project, "git", *command)
    for tool in (("environment.py", "check", "--compute"), ("step_record.py", "ready"),
                 ("tickets.py", "goal", "Close the open rows of the plan.", "--rows",
                  args.rows, "--turns", "15", "--hours", "2"), ("tickets.py", "next")):
        print(run(project, "python3", f"tools/{tool[0]}", *tool[1:]))


if __name__ == "__main__":
    main()
