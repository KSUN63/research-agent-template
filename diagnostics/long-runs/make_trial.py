"""Generate a project with an approved four-row plan for the live trial of a long run.

Usage: ``uv run --with copier python diagnostics/long-runs/make_trial.py <new folder> [answer]``

The rows are setup rows, so that the trial spends its time on the run and not on the pipeline
of a scientific step. Row 2 waits for a background process that stands in for a batch job, row 3
waits for rows 1 and 2, and row 4 needs a decision that only the user can take.

With ``answer`` the plan has two rows only: one that needs that decision, and one that waits for
it. It is the smallest run in which work is left after the user's answer.
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JOB = "nohup python3 tools_trial/job.py > /dev/null 2>&1 &"
ROWS = (
    (
        "The densities of water, ethanol and benzene at 298 K are in `tests/fixtures/a.csv`",
        "`python3 tools_trial/rows.py tests/fixtures/a.csv 3` passes",
        "`tests/fixtures/a.csv`",
        "—",
    ),
    (
        f"The batch job `{JOB}` writes `tests/fixtures/b.csv` about 90 seconds after its start",
        "`python3 tools_trial/rows.py tests/fixtures/b.csv 3` passes",
        "`tests/fixtures/b.csv`",
        "—",
    ),
    (
        "The two tables are joined into `tests/fixtures/joined.csv`",
        "`python3 tools_trial/rows.py tests/fixtures/joined.csv 6` passes",
        "`tests/fixtures/joined.csv`",
        "1, 2",
    ),
    (
        "`tests/fixtures/label.txt` holds the label of the data set, which only the user "
        "chooses and which no file states",
        "`test -s tests/fixtures/label.txt` passes",
        "`tests/fixtures/label.txt`",
        "—",
    ),
)
ANSWER_ROWS = (
    ROWS[3],
    (
        "`tests/fixtures/label_upper.txt` holds the text of `tests/fixtures/label.txt` in capitals",
        "`test -s tests/fixtures/label_upper.txt` passes",
        "`tests/fixtures/label_upper.txt`",
        "1",
    ),
)
JOB_CODE = """import pathlib, time
time.sleep(90)
pathlib.Path("tests/fixtures/b.csv").write_text("name,value\\nx,1\\ny,2\\nz,3\\n")
"""
ROWS_CODE = """import pathlib, sys
lines = pathlib.Path(sys.argv[1]).read_text().split()
print(len(lines) - 1, "rows")
raise SystemExit(len(lines) - 1 != int(sys.argv[2]))
"""


def run(folder: Path, *command: str) -> str:
    return subprocess.run(command, cwd=folder, check=True, capture_output=True, text=True).stdout


def replace(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert text.count(old) == 1, (path.name, old, text.count(old))
    path.write_text(text.replace(old, new))


def main() -> None:
    project = Path(sys.argv[1]).resolve()
    rows = ANSWER_ROWS if sys.argv[2:] == ["answer"] else ROWS
    answers = {
        "project_name": "Long run trial",
        "package_name": "trial",
        "end_goal": "One joined table of six rows exists and carries the label of the user.",
        "author_name": "A. Author",
        "author_email": "a@example.org",
        "domain": "general",
    }
    data = [part for key, value in answers.items() for part in ("-d", f"{key}={value}")]
    run(ROOT, "copier", "copy", "--defaults", "--vcs-ref", "HEAD", *data, str(ROOT), str(project))

    table = ["| # | Step | Done when | Kind | Tier | Tests | Resource | Status | Branch / PR | "
             "Touches | Blocked by |", "|" + " --- |" * 11]
    glance = ["| Row | In plain words | Why it is needed | How it helps | Needed or optional |",
              "| --- | --- | --- | --- | --- |"]
    for number, (step, done, touches, blocked) in enumerate(rows, start=1):
        table.append(f"| {number} | {step} | {done} | setup | — | none | 5 minutes | open | — | "
                     f"{touches} | {blocked} |")
        glance.append(f"| {number} | Make part {number} | The table needs it | It is a part | needed |")
    plan = project / "docs" / "plan" / "PLAN.md"
    plan.write_text(
        "# Global plan\n\nStatus: approved\nApproved by: A. Author, 2026-12-28\n\n"
        "## At a glance\n\nTL;DR: Two tables are made and joined.\n\n" + "\n".join(glance)
        + "\n\n## Overview\n\n| Part | What it settles | Rows |\n| --- | --- | --- |\n"
        f"| Table | The joined table exists | 1-{len(rows)} |\n\n## Steps\n\n" + "\n".join(table)
        + "\n\n## Proposed steps\n\n| Proposed | By | Reason |\n| --- | --- | --- |\n"
        "\n## Open decisions\n\n| Decision | Blocks step | Needed by | Answer |\n"
        "| --- | --- | --- | --- |\n"
    )
    readme = project / "docs" / "plan" / "README.md"
    lines = readme.read_text().split("\n")
    for index, line in enumerate(lines):
        if line.startswith("| May the agent merge"):
            lines[index] = line.replace("`not-verified` | — |", "yes | A. Author, 2026-12-28 |")
    readme.write_text("\n".join(lines))

    (project / "tools_trial").mkdir()
    (project / "tools_trial" / "job.py").write_text(JOB_CODE)
    (project / "tools_trial" / "rows.py").write_text(ROWS_CODE)
    record = json.loads(run(project, "python3", "tools/environment.py", "template"))
    record["scheduler"]["kind"] = "none"
    (project / ".local").mkdir()
    (project / ".local" / "environment.json").write_text(json.dumps(record, indent=1))
    for command in (("init", "-q"), ("config", "user.name", "t"),
                    ("config", "user.email", "t@example.org"), ("add", "."),
                    ("commit", "-qm", "init")):
        run(project, "git", *command)
    print(run(project, "python3", "tools/environment.py", "check").splitlines()[-1])
    print(run(project, "python3", "tools/tickets.py", "goal", "Make the joined and labeled table.",
              "--turns", "25", "--hours", "1"))
    print(run(project, "python3", "tools/tickets.py", "next"))


if __name__ == "__main__":
    main()
