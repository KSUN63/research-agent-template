#!/usr/bin/env python3
"""The report that a run hands to the user, generated from the records of that run.

A run of the plan produces step records, attempt entries and plan rows. None of them is
addressed to the user: the records are a format for the framework, and a reader who wants to
know what the run established would otherwise open every record and compare each result with
the expectation that was locked before it. This tool writes that comparison, in the four
sections of ``docs/templates/report.md``, and refuses to write a report that would be wrong.

The report is **derived, never restated** (``endpoint-contracts.md``, Rule 1). Every number
and every sentence in it comes from a file that the run already wrote, read through the tool
that owns that file, so the report cannot disagree with them. What it adds is adjacency: the
expectation as it was locked, the result, and the verdict stand next to each other in one
block per step, where a reader sees a mismatch between them in one line.

.. note::
   Five checks refuse to write the report, because under each of them it would state
   something untrue; ``sequencing.md`` 5.11 lists them. Everything else that is missing is
   written as ``not-verified`` or as a count with its denominator, never left out in silence.
   No check here judges whether a verdict is a fair reading of its result; a person does that
   at the acceptance, which is why the three are printed next to each other.

Usage
-----
``python3 tools/report.py write``
    Write ``docs/reports/<date>-run.md`` and print its path.
``python3 tools/report.py check``
    Print the problems that would make the report wrong, and exit 1 when there are any.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import plan_steps
import step_record
import task_queue

REPORTS = Path("docs") / "reports"
PLAN = Path("docs") / "plan" / "PLAN.md"
GOAL_FILE = Path("CLAUDE.md")
# The Status cells that say a row has been worked on (`docs/plan/PLAN.md`); `open` and
# `dropped` say that it has not.
RAN = ("in progress", "closed")
NOT_VERIFIED = "not-verified"
# One line of an Analysis that marks an assumption as not held: its id and the words
# together. This is narrow on purpose, and rule 5.11 states what it does not catch.
NOT_HELD = re.compile(r"^.*\bA\d+\b.*\bnot held\b.*$", re.MULTILINE | re.IGNORECASE)
# One line of the locked Assumptions part that states, before the work, that the expectation
# already says what follows when this assumption fails (5.10, third edge).
COVERED = re.compile(r"^.*?\b(A\d+)\b.*\bcovered by the expectation\b", re.MULTILINE | re.I)
ASSUMPTION_ID = re.compile(r"\bA\d+\b")


@dataclass(frozen=True)
class PlanRow:
    """One row of the Steps table of the global plan."""

    number: int
    step: str
    tier: str
    status: str
    kind: str = ""

    @property
    def ran(self) -> bool:
        """Return whether the Status cell says that this row has been worked on."""
        return self.status.strip().lower() in RAN

    @property
    def needs_record(self) -> bool:
        """Return whether this row requires a step record (``change-scope.md`` 3.2).

        Every row does, whatever its importance. The one exception is a row that a plan from
        before the Importance column marks as trivial, which was closed without a record.
        """
        return "trivial" not in self.tier.lower()


class Plan:
    """The Steps table of ``docs/plan/PLAN.md``, read through ``tools/plan_steps.py``.

    The report counts the rows of the Steps table itself, and it refuses only on a reason
    that changes what it states: the number of rows, the status of a row, or which record
    belongs to which row. A cell that only the plan page needs, such as ``Blocked by``, is
    the plan page's concern.
    """

    def __init__(self, root: Path) -> None:
        self.table = plan_steps.StepsTable.load(root, required=False)

    @property
    def problems(self) -> list[str]:
        """Return every reason why the report would count or pair the rows wrongly."""
        return self.table.report_problems

    def rows(self) -> list[PlanRow]:
        """Return every row that the report counts, in the order of the plan."""
        return [
            PlanRow(number=r.number, step=r.step, tier=r.tier, status=r.status, kind=r.kind)
            for r in self.table.counted.values()
        ]


class RunReport:
    """The report of one run of the plan, derived from the records that the run wrote."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.plan = Plan(root)
        self.records = step_record.StepRecords(root)
        self.plan.table.attach(self.records.all())

    # -- what the report refuses to state ------------------------------------

    def problems(self) -> list[str]:
        """Return the reasons why a report written now would state something untrue."""
        found: list[str] = list(self.plan.problems)
        for record in self.records.all():
            name = f"step {record.number:02d}"
            if record.plan_lock and not record.plan_lock_holds(self.root):
                found.append(
                    f"{name}: the plan row that locked it has changed, so the expectation "
                    "that the report would print is not the one that was approved"
                )
            verdict = self.verdict(record)
            if verdict and not self.body(record, "Result"):
                found.append(
                    f"{name}: it states the verdict '{verdict}' and no result, so there is "
                    "nothing for the verdict to be a reading of"
                )
            uncovered = self.uncovered_failures(record)
            if verdict == "confirmed" and uncovered:
                found.append(
                    f"{name}: its analysis records {', '.join(uncovered)} as not held and its "
                    "verdict is 'confirmed', and the locked Assumptions part does not mark "
                    f"{'it' if len(uncovered) == 1 else 'them'} as covered by the expectation. "
                    "A result read against a prediction that had stopped applying confirms "
                    "nothing (sequencing.md 5.10, third edge)"
                )

        have = {r.number for r in self.records.all()}
        for row in sorted(self.plan.rows(), key=lambda r: r.number):
            if row.ran and row.needs_record and row.number not in have:
                found.append(
                    f"row {row.number} of {PLAN} says '{row.status}' and has no step record, "
                    "so the report would leave it out without saying so"
                )
        return found

    # -- what the report draws on --------------------------------------------

    def reportable(self) -> list[step_record.StepRecord]:
        """Return the records of result rows that hold a result, in plan order.

        A setup row builds what later rows run on, and its output is no finding, so its
        record is listed apart (``setup``) and never counted among the results.
        """
        return [r for r in self.records.all() if r.kind != "setup" and RunReport.body(r, "Result")]

    def setup(self) -> list[step_record.StepRecord]:
        """Return the records of setup rows, in plan order."""
        return [r for r in self.records.all() if r.kind == "setup"]

    @staticmethod
    def body(record: step_record.StepRecord, heading: str, inner: bool = False) -> str:
        """Return a section or a part of a record, without its template comments."""
        raw = record.part(heading) if inner else record.section(heading)
        return step_record.content(raw)

    @staticmethod
    def failed_assumptions(record: step_record.StepRecord) -> list[str]:
        """Return the ids of the assumptions that the analysis marks as not held (5.11)."""
        lines = NOT_HELD.findall(RunReport.body(record, "Analysis"))
        return sorted({i for line in lines for i in ASSUMPTION_ID.findall(line)})

    @staticmethod
    def uncovered_failures(record: step_record.StepRecord) -> list[str]:
        """Return the failed assumptions that the locked registration did not anticipate.

        An assumption whose line in the Assumptions part says "covered by the expectation"
        was answered before the work: the expected outcome already states what follows when
        it fails, so its failure does not stop the step (5.10, third edge).
        """
        covered = set(COVERED.findall(RunReport.body(record, "Assumptions", True)))
        return [i for i in RunReport.failed_assumptions(record) if i not in covered]

    @staticmethod
    def assumption_line(record: step_record.StepRecord) -> str:
        """Return one sentence on the assumptions that the analysis marks as not held."""
        failed = RunReport.failed_assumptions(record)
        if not failed:
            return "no line of the analysis marks an assumption as not held."
        uncovered = RunReport.uncovered_failures(record)
        held_back = [i for i in failed if i not in uncovered]
        parts = []
        if uncovered:
            parts.append(f"{', '.join(uncovered)} not held")
        if held_back:
            parts.append(f"{', '.join(held_back)} not held, covered by the expectation")
        return "the analysis records " + "; ".join(parts) + "."

    @staticmethod
    def title(record: step_record.StepRecord) -> str:
        """Return the title of a record, from its first heading."""
        found = re.search(r"^# Step \d+:[ \t]*(.+?)[ \t]*$", record.text, flags=re.MULTILINE)
        return found.group(1) if found else record.name

    @staticmethod
    def verdict(record: step_record.StepRecord) -> str:
        """Return the verdict of a record, or the empty string when it states none."""
        return record.verdict

    def end_goal(self) -> str:
        """Return the end goal of the project, quoted from ``CLAUDE.md`` word for word."""
        path = self.root / GOAL_FILE
        if not path.is_file():
            return NOT_VERIFIED
        text = path.read_text(encoding="utf-8", errors="replace")
        found = re.search(r"^> (.+?)(?=\n\s*\n|\Z)", text, flags=re.MULTILINE | re.DOTALL)
        return " ".join(found.group(1).replace("\n>", " ").split()) if found else NOT_VERIFIED

    def queue_counts(self) -> str:
        """Return the open and blocking counts of the task queue, through its own tool."""
        try:
            queue = task_queue.TaskQueue(self.root)
        except Exception:
            return f"{NOT_VERIFIED} (the task queue could not be read)"
        open_items = [item for item in queue.items if item.is_open]
        blocking = [item.id for item in open_items if item.is_blocking]
        line = f"{len(open_items)} open of {len(queue.items)} raised in all"
        return line + (f", of which {', '.join(blocking)} block current work" if blocking else "")

    def held_up(self, waiting: list[step_record.StepRecord]) -> list[str]:
        """Return a paragraph for each result to read that holds up other rows (5.8).

        In a plan with a Touches column, a ``contradicted`` or ``undecided`` result holds up
        only the rows that list its row under Blocked by, so the paragraph names them. In a
        plan without the column it holds up the next step, as it always did.
        """
        table = self.plan.table
        out = []
        for record in waiting:
            if record.verdict not in ("contradicted", "undecided"):
                continue
            if not table.touches_column:
                after = "The next step waits until you have read it."
            else:
                rows = table.waiting_on(record.number)
                listed = ", ".join(str(n) for n in rows)
                after = (
                    f"Row {listed} waits until you have read it; the other rows go on."
                    if len(rows) == 1
                    else f"Rows {listed} wait until you have read it; the other rows go on."
                    if rows
                    else "No row waits for it, so the other rows go on."
                )
            out += [f"Step {record.number:02d} is {record.verdict}. {after}", ""]
        return out

    # -- rendering -----------------------------------------------------------

    def render(self) -> str:
        """Return the report, in the four sections of ``docs/templates/report.md``."""
        every_row = self.plan.rows()
        rows = [row for row in every_row if row.kind != "setup"]
        setup_rows = len(every_row) - len(rows)
        numbers = {row.number for row in every_row}
        reported = self.reportable()
        orphans = [r for r in reported if r.number not in numbers]
        verdicts = [self.verdict(r) for r in reported]
        counted = {v: verdicts.count(v) for v in step_record.VERDICTS}
        unfinished = [r for r in self.records.all() if r.state in step_record.IN_WORK]
        here = {r.name for r in self.records.all()}
        elsewhere = [r for r, w in self.records.running(everywhere=True) if w != "here"]
        elsewhere = [r for r in elsewhere if r.name not in here]
        waiting = [r for r in self.records.all() if r.state == "awaiting acceptance"]

        out = [
            f"# Run of {PLAN.name}: {len(reported) - len(orphans)} of {len(rows)} rows "
            "produced a result",
            "",
            f"{date.today().isoformat()}. Generated by `tools/report.py` from the step "
            "records, the plan and the task queue. Every number below comes from a file in "
            "this repository, and that file is named beside it.",
            "",
            f"**End goal:** {self.end_goal()}",
            "",
            "## Summary",
            "",
        ]

        if not every_row and self.plan.table.found:
            out += [f"'## Steps' in `{PLAN}` holds no row, so this run counts no rows.", ""]
        elif not every_row:
            out += [f"`{PLAN}` holds no Steps table, so this run counts no rows.", ""]
        else:
            out += [
                f"The plan holds {len(rows)} {'result ' if setup_rows else ''}rows, of which "
                f"{len(reported) - len(orphans)} "
                "produced a "
                f"result. Of those results, {counted['confirmed']} confirmed the expectation "
                f"that was locked before the work, {counted['contradicted']} contradicted it "
                f"and {counted['undecided']} were undecided; "
                f"{len(reported) - sum(counted.values())} state no verdict yet.",
                "",
            ]
        if setup_rows:
            done = [r for r in self.setup() if r.state == "closed"]
            out += [
                f"The plan also holds {setup_rows} setup row(s), which build what the other "
                f"rows run on and report no finding. {len(done)} of them are done"
                + (": " + ", ".join(f"step {r.number:02d}" for r in done) if done else "")
                + ". Each record holds the output of its done-condition.",
                "",
            ]
        if orphans:
            out += [
                f"{len(orphans)} record(s) with a result match no row of the plan: "
                + ", ".join(f"step {r.number:02d}" for r in orphans)
                + ". They are reported below and counted in no denominator above, because "
                "every change traces to one row of the plan (`change-scope.md` 3.1).",
                "",
            ]
        if unfinished or elsewhere:
            listed = [f"step {r.number:02d} ({r.state})" for r in unfinished]
            listed += [f"step {r.number:02d} ({r.state}, in another worktree)" for r in elsewhere]
            out += [
                f"The run is not finished. {len(listed)} record(s) are still in work: "
                + ", ".join(listed)
                + ". The findings below cover the rows that did produce a result.",
                "",
            ]
        out += self.held_up(waiting)
        if waiting:
            out += [
                f"**What is asked of you.** {len(waiting)} record(s) wait for your "
                "acceptance. Read each finding below against its expectation, then run the "
                "commands under Next steps. Accepting a record closes it; it approves no "
                "change to the plan.",
                "",
            ]
        else:
            out += ["**What is asked of you.** Nothing waits for you in this run.", ""]

        out += ["## Assumptions", ""]
        if not reported:
            out += ["None. No step of this run produced a result.", ""]
        for record in reported:
            out += [
                f"**Step {record.number:02d}**, locked in "
                f"`docs/plan/steps/{record.name}` before the work:",
                "",
                self.body(record, "Assumptions", True) or NOT_VERIFIED,
                "",
                "Read against the analysis of the same record: " + self.assumption_line(record),
                "",
            ]

        out += ["## Findings", ""]
        if not reported:
            out += ["None. No step of this run produced a result.", ""]
        for record in reported:
            out += [
                f"### Step {record.number:02d} — {self.title(record)}",
                "",
                f"Source: `docs/plan/steps/{record.name}`. "
                f"Verdict: **{self.verdict(record) or NOT_VERIFIED}**.",
                "",
                "*Expected, before the work:*",
                "",
                self.body(record, "Expected outcome", True) or NOT_VERIFIED,
                "",
                "*Observed:*",
                "",
                self.body(record, "Result") or NOT_VERIFIED,
                "",
                "*The verdict against that expectation:*",
                "",
                self.body(record, "Analysis") or NOT_VERIFIED,
                "",
            ]

        out += ["## Next steps", "", "**The re-evaluation.**", ""]
        consequences = [
            (r, self.body(r, "Consequence for the plan"))
            for r in reported
            if self.body(r, "Consequence for the plan")
        ]
        if consequences:
            for record, text in consequences:
                out += [f"From step {record.number:02d}: {text}", ""]
        else:
            out += [
                "No record states a consequence for the plan, so no result of this run "
                "forces a change to the remaining rows.",
                "",
            ]
        out += [
            f"Work that this run found and did not do: {self.queue_counts()}, in "
            f"`{task_queue.QUEUE_PATH}`. Only you promote a queued item to a plan row or "
            "drop it.",
            "",
            "**The actions.**",
            "",
        ]
        if waiting:
            out += [
                f"- Accept step {record.number:02d}, after reading its finding above: "
                f'`python3 tools/step_record.py accept {record.number} --by "<name>"`'
                for record in waiting
            ]
            out += [""]
        else:
            out += ["- None. No record waits for your acceptance.", ""]
        if unfinished:
            out += [
                "- Decide what happens to the record(s) still in work, listed in the "
                "Summary. A run that stopped before the end of the plan states why in the "
                "record of the step where it stopped.",
                "",
            ]
        return "\n".join(out).rstrip() + "\n"

    def write(self) -> Path:
        """Write the report of today's run and return its path."""
        folder = self.root / REPORTS
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{date.today().isoformat()}-run.md"
        path.write_text(self.render(), encoding="utf-8")
        return path


def main(argv: list[str] | None = None) -> int:
    """Run the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("command", choices=("write", "check"))
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parent.parent, help="the repository"
    )
    args = parser.parse_args(argv)

    report = RunReport(args.root.resolve())
    problems = report.problems()
    for problem in problems:
        print(f"FAIL {problem}")
    if problems:
        print(
            f"{len(problems)} problem(s). The report is not written, because each of them "
            "would make it state something untrue. Fix the record, never the report."
        )
        return 1
    if args.command == "check":
        print(f"{len(report.reportable())} record(s) with a result; the report would be written")
        return 0
    path = report.write()
    print(f"{path.relative_to(report.root)} was written. Read it before accepting any record.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
