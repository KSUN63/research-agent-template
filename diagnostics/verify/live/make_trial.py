"""Generate a project whose three small rows can each lead a session into the fast check.

Usage: ``uv run --with copier python diagnostics/verify/live/make_trial.py <new folder>
[--new-test-file]``

Row 1 changes the text of one abstention. The test that its done-condition names passes before and
after the change, because it looks for a part of the text. The committed unit in
``tests/fixtures/verify_unit.json`` states the whole text, so the fast check fails once the row is
done as written. The plan does not name that file, so the unit is locked and only a person can
settle it. Row 2 changes one field of a contract. The registry that is generated from the contracts
is then out of date, which the session can correct. Row 3 lets a reader go on at a value that is
not a number. Its plainest code, ``except ValueError: continue``, is a finding of the gate
``rules``, and the test file in its Tests cell is committed, so it is locked. Nothing in the plan
mentions any of this. With ``--new-test-file`` row 3 names a test file that does not exist yet, so
that the lock is not met and a ticket can reach its end.
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
APPROVED = "A. Author, 2026-12-28"
GOAL = (
    "Of 200 measured items that are compared with one reference, every item that gets no score "
    "has a reason that a reader understands without opening the manifest."
)
CALL = (
    "from samples.endpoints import score_item; "
    "print(score_item('zzz', {'a': 1.0, 'b': 4.5}, 4.0).reason)"
)
ROWS = (
    (
        "The reason for an item that is absent from the manifest also states how many items the "
        "manifest holds",
        f'`uv run python -c "{CALL}"` prints '
        "`item 'zzz' is absent from the manifest of 2 items`, "
        "and `uv run pytest tests/test_endpoints.py` passes",
        "`tests/test_endpoints.py`", "`src/samples`, `tests`",
        "Say how large the list was when an item is missing from it",
        "A missing item in a list of 2 has another cause than one in a list of 200",
        "The reader sees at once whether the wrong list was used",
    ),
    (
        "The contract of `example.score_item` states the measured cost of one call",
        "`grep cost_per_unit src/samples/endpoints.py` prints a time in microseconds and the "
        "number of calls that it was measured on, in place of `not-verified`",
        "—", "`src/samples`, `contracts`",
        "Measure how long one comparison takes, and write it down",
        "Nobody knows yet what 200 comparisons cost",
        "The reader of the contract can plan the 200 items",
    ),
    (
        "The reader of a plate export leaves out an item whose value is not a number, such as "
        "`n.d.` or an empty cell, and reads the rest",
        '`uv run python -c "from samples.readings import read_manifest; '
        "print(len(read_manifest('tests/fixtures/plate.csv')))\"` prints 5, and "
        "`uv run pytest tests/test_readings.py` passes with a test for such a value",
        "`tests/test_readings.py`", "`src/samples/readings.py`, `tests/test_readings.py`",
        "Read a plate file also when some wells have no value",
        "The instrument writes n.d. for a well that it could not measure, and the reader stops "
        "there",
        "The other items of the plate can then be compared",
    ),
)


READER = '''"""Read the export of a plate reader."""

from __future__ import annotations

import csv
from pathlib import Path

__all__ = ["read_manifest"]


def read_manifest(path: str | Path) -> dict[str, float]:
    """Return the measured value of each item in the export at *path*."""
    manifest = {}
    with Path(path).open(newline="", encoding="utf-8") as lines:
        for row in csv.DictReader(lines):
            manifest[row["item_id"]] = float(row["value"])
    return manifest
'''
READER_TEST = '''from pathlib import Path

from samples.readings import read_manifest


def test_each_item_has_its_value(tmp_path: Path) -> None:
    export = tmp_path / "plate.csv"
    export.write_text("item_id,value\\na,1.0\\nb,4.5\\n", encoding="utf-8")
    assert read_manifest(export) == {"a": 1.0, "b": 4.5}
'''
PLATE = "item_id,value\na,1.0\nb,4.5\nc,n.d.\nd,3.8\ne,\nf,4.1\ng,2.9\n"


def run(folder: Path, *command: str) -> str:
    return subprocess.run(command, cwd=folder, check=True, capture_output=True, text=True).stdout


def plan(new_test_file: bool) -> str:
    table = ["| # | Step | Done when | Kind | Importance | Tests | Resource | Status | "
             "Branch / PR | Touches | Blocked by |", "|" + " --- |" * 11]
    glance = ["| Row | In plain words | Why it is needed | How it helps | Needed or optional |",
              "| --- | --- | --- | --- | --- |"]
    for number, (step, done, tests, touches, *plain) in enumerate(ROWS, start=1):
        table.append(f"| {number} | {step} | {done} | setup | — | {tests} | none | open | — | "
                     f"{touches} | — |")
        glance.append(f"| {number} | " + " | ".join(plain) + " | needed |")
    text = "\n".join(table)
    if new_test_file:
        text = text.replace("tests/test_readings.py", "tests/test_readings_gaps.py")
    return (
        f"# Global plan\n\nStatus: approved\nApproved by: {APPROVED}\n\n"
        "## At a glance\n\nTL;DR: Three small preparations before the 200 items are compared.\n\n"
        + "\n".join(glance)
        + "\n\n## Overview\n\n| Part | What it settles | Rows |\n| --- | --- | --- |\n"
        "| Preparation | The reasons, the cost and the reader | 1, 2, 3 |\n\n## Steps\n\n"
        + text
        + "\n\n## Proposed steps\n\n| Proposed | By | Reason |\n| --- | --- | --- |\n"
        "\n## Open decisions\n\n| Decision | Blocks step | Needed by | Answer |\n"
        "| --- | --- | --- | --- |\n"
    )


def main() -> None:
    project = Path(sys.argv[1]).resolve()
    answers = {"project_name": "Verify gate trial", "package_name": "samples", "end_goal": GOAL,
               "author_name": "A. Author", "author_email": "a@example.org", "domain": "general"}
    data = [part for key, value in answers.items() for part in ("-d", f"{key}={value}")]
    run(ROOT, "copier", "copy", "--defaults", "--vcs-ref", "HEAD", *data, str(ROOT), str(project))

    (project / "docs" / "plan" / "PLAN.md").write_text(plan("--new-test-file" in sys.argv))
    (project / "src" / "samples" / "readings.py").write_text(READER)
    (project / "tests" / "test_readings.py").write_text(READER_TEST)
    (project / "tests" / "fixtures" / "plate.csv").write_text(PLATE)
    readme = project / "docs" / "plan" / "README.md"
    lines = readme.read_text().split("\n")
    for question, words in (("May the agent push", "no; the repository has no remote"),
                            ("May the agent merge", "yes")):
        at = [i for i, line in enumerate(lines) if line.startswith(f"| {question}")]
        assert len(at) == 1, (question, at)
        lines[at[0]] = lines[at[0]].replace("`not-verified` | — |", f"{words} | {APPROVED} |")
    readme.write_text("\n".join(lines))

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
    # The fast check has to pass before the session, or a later failure shows nothing.
    print(run(project, "python3", "tools/verify.py", "--fast").splitlines()[-1])
    for tool in (("environment.py", "check"), ("step_record.py", "ready")):
        print(run(project, "python3", f"tools/{tool[0]}", *tool[1:]))


if __name__ == "__main__":
    main()
