#!/usr/bin/env python3
"""Step records: what a step expects before the work, and what the result means after it.

Every step of the plan has one record in ``docs/plan/steps/``, and every record has the same
five sections in the same order. The record of a setup row is short: its registration is the
done-condition and the budget of its plan row, and the agent closes it with ``done``. For
every other record, the agent writes the registration before the work: the investigation,
the assumptions, the expected outcome, and what each outcome will mean. A
person approves it, and the approval stores a hash of the registration. After the work the
agent appends the result, the analysis and the consequence for the plan. The registration is
never edited again; a correction is a dated entry under ``Amendments``.

Standard library only, because the hooks import this module before any venv exists.

Usage
-----
``python3 tools/step_record.py new 3 scorer-baseline --title "The scorer reproduces table 2"``
    Create the record of step 3 from the fixed format.
``python3 tools/step_record.py status``
    List every record with its state.
``python3 tools/step_record.py approve 3 --by "A. Author"``
    A person approves the registration. This locks it.
``python3 tools/step_record.py approve plan --by "A. Author"``
    A person approves the global plan. This locks every registration that the plan states.
``python3 tools/step_record.py accept 3 --by "A. Author"``
    A person accepts the analysis and the proposed changes to the plan. This closes it.
``python3 tools/step_record.py done 1``
    The agent closes the record of a setup row once its Result holds the output of the
    done-condition command (sequencing.md 5.8).
``python3 tools/step_record.py check [--staged | --base origin/main]``
    Check the format and the locks. With a git option, also check that no committed
    registration and no closed record was changed. Used by pre-commit and by CI.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
FOLDER = "docs/plan/steps"
FILE_NAME = re.compile(r"^(\d{2,})-[a-z0-9][a-z0-9-]*\.md$")
SECTIONS = ("Registration", "Result", "Analysis", "Consequence for the plan", "Amendments")
PARTS = (
    "Investigation",
    "Assumptions",
    "Expected outcome",
    "What each outcome will mean",
    "Discretion",
)
PERSON_FIELDS = ("Status", "Approved by", "Registered", "Plan reviewed by")
# The kind of a row sets its process (change-scope.md 3.2, sequencing.md 5.10). A record
# without a Kind line was written before kinds existed and keeps the full process.
KINDS = ("setup", "exploratory", "reportable")
DEFAULT_KIND = "reportable"
SETUP_PARTS = ("Done when", "Budget")
# The line that `done` sets in a setup record, and that an agent does not write by hand.
DONE = "Done"
# The output of the done-condition command, which a setup record holds before it is done.
OUTPUT_BLOCK = re.compile(r"^ {0,3}(`{3,}|~{3,})", re.MULTILINE)
VERDICTS = ("confirmed", "contradicted", "undecided")
# Whether the branch of a finished step still leads to the end goal. "no" makes the step a
# dead end on both maps once a person has accepted the record (sequencing.md 5.8).
# A later finding may change the answer of a closed record through a dated Amendments entry,
# so the last answer in the analysis and the amendments counts.
REACHES_GOAL = re.compile(r"Reaches the end goal:[ \t]*(yes|no)\b[ \t,;:.-]*(.*)", re.IGNORECASE)
UNSET = "—"
# A placeholder of the format: a line that is only `TODO`, or a table cell that is only
# `TODO`. The word inside a sentence is text, because a registration may write about it.
PLACEHOLDER = re.compile(r"^[ \t]*TODO[ \t]*$|\|[ \t]*TODO[ \t]*(?=\|)", re.MULTILINE)
# The first row of the Discretion part states the budget of the step (sequencing.md 5.10).
# This finds the row; that its bound is real is read by the person who approves the record.
BUDGET_ROW = re.compile(r"^\|[ \t]*Budget[ \t]*\|", re.MULTILINE)
PLAN_FILE = "docs/plan/PLAN.md"
# A registration that an approved plan row locks carries this line (sequencing.md 5.8).
PLAN_LOCK = re.compile(r"^Locked to plan row (\d+), ([0-9a-f]{16})\.?[ \t]*$", re.MULTILINE)
PLAN_PART = "#### "
# A record that waits only for a person to accept a confirmed result does not hold up the
# next step (sequencing.md 5.8). Any other verdict does, because the plan may have to change.
IN_WORK = ("open", "awaiting analysis")

FORMAT = """\
# Step {number}: {title}

Status: draft
Approved by: —
Registered: —
Plan reviewed by: —

<!-- A person sets the four lines above with `tools/step_record.py approve` and `accept`.
     An agent does not change them. The five sections below keep their names and order. -->

## Registration

<!-- Written before the work. Locked by the approval and not edited afterwards. -->

### Investigation

TODO

### Assumptions

TODO

### Expected outcome

TODO

### What each outcome will mean

| Outcome | What it means | Consequence for the plan |
| --- | --- | --- |
| As expected | TODO | TODO |
| Contrary to the expectation | TODO | TODO |
| Undecided | TODO | TODO |

### Discretion

<!-- What the agent decides alone inside this step, and where it stops instead of asking
     (`docs/rules/sequencing.md` 5.10). The first row states the budget, in the unit that
     the `Resource` column of the plan row uses. Where the step spends nothing that can be
     measured, the bound reads "the done-condition bounds this step"; no figure is invented.
     A row without a bound is not a discretion row. -->

| What may be decided | The bound | What makes it a stop |
| --- | --- | --- |
| Budget | TODO | The bound is reached |
| TODO | TODO | TODO |

## Result

<!-- Written after the work. Facts only, each with its evidence. -->

## Analysis

<!-- The result against the registration above. The registration is not reworded. -->

Verdict: —

<!-- Does this step's branch still lead to the end goal? "yes", or "no, because ..." when the
     step failed in a way that no later step can route around. "no" marks a dead end. -->
Reaches the end goal: —

## Consequence for the plan

<!-- What changes in the remaining steps of PLAN.md, or "none" with the reason. -->

## Amendments

<!-- Dated corrections. The only place where text is added after the record is closed. -->
"""


SETUP_FORMAT = """\
# Step {number}: {title}

Kind: setup
Status: draft
Approved by: —
Registered: —
Plan reviewed by: —
Done: —

<!-- A setup row builds what later steps run on (`docs/rules/sequencing.md` 5.8). Its
     done-condition is the whole of its expectation. The agent closes this record with
     `python3 tools/step_record.py done <row>` once the Result holds the output of the
     done-condition command. An agent does not edit the lines above by hand. -->

## Registration

### Done when

{done_when}

### Budget

{budget}

Locked to plan row {number}, {lock}.

## Result

<!-- The output of the done-condition command in a fenced code block, then each fact that a
     later row needs, such as a version or a path, with its evidence. -->

## Analysis

<!-- A setup row states no verdict. -->

## Consequence for the plan

<!-- "none", or what the later rows must know. -->

## Amendments

<!-- Dated corrections. The only place where text is added after the record is done. -->
"""


def plan_table_row(root: Path, number: int) -> object | None:
    """Return row *number* of the Steps table of the plan, or ``None`` when it has none.

    The module is imported here, because ``plan_steps`` imports this module. A project
    without it has no row to lock a setup record to, so the lock does not hold.
    """
    try:
        import plan_steps
    except ImportError:
        return None
    table = plan_steps.StepsTable.load(root)
    return table.rows.get(number) or table.counted.get(number)


def setup_lock_text(row: object) -> str:
    """Return the cells of a setup row that its record is locked to.

    The status, the branch and the blockers of the row change while it runs, so they are not
    part of the lock. The step, the done-condition, the kind and the budget are.
    """
    cells = (row.step, row.done_when, row.kind, row.budget)  # type: ignore[attr-defined]
    return "\n".join(cell.strip() for cell in cells)


def plan_row(root: Path, number: int) -> str | None:
    """Return the ``### Row <number>`` section of the plan, or ``None`` when there is none.

    This does not ask whether the plan is approved. A lock is verified against the text of
    the row it cites, so an unrelated edit elsewhere in the plan, or a planning session that
    sets the status back to draft, does not break the locks of records that already ran.
    """
    path = root / PLAN_FILE
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8", errors="replace")
    found = re.search(
        rf"^### Row {number}\b.*?(?=^### |^## |\Z)", text, flags=re.MULTILINE | re.DOTALL
    )
    return found.group(0).strip() if found else None


# The status of a plan whose path the user has not confirmed yet (`/plan-project` step 2).
OUTLINE = "outline"


def plan_approved(root: Path) -> bool:
    """Return whether the plan states ``Status: approved`` above its first section."""
    path = root / PLAN_FILE
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf-8", errors="replace")
    head = re.split(r"^## ", text, maxsplit=1, flags=re.MULTILINE)[0]
    return bool(re.search(r"^Status:[ \t]*approved\b", head, flags=re.MULTILINE))


def plan_hash(block: str) -> str:
    """Return the hash that locks a record to the plan row that it was written from."""
    lines = [line.rstrip() for line in block.strip().splitlines()]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()[:16]


def plan_parts(block: str) -> dict[str, str]:
    """Return the ``#### <part>`` sections of a plan row, by part."""
    found = {}
    for match in re.finditer(
        rf"^{re.escape(PLAN_PART)}(.+?)[ \t]*\n(.*?)(?=^{re.escape(PLAN_PART)}|\Z)",
        block,
        flags=re.MULTILINE | re.DOTALL,
    ):
        found[match.group(1).strip()] = match.group(2).strip()
    return found


def content(text: str) -> str:
    """Return *text* without HTML comments and surrounding blank space.

    An empty section of the fixed format still holds the comment that says what belongs
    there, so anything that reads a record for a person strips the comments through this.
    """
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).strip()


_content = content  # the name used inside this module before it was needed outside it


@dataclass(frozen=True)
class StepRecord:
    """One step record, parsed from its Markdown text. Parsing never raises."""

    name: str
    text: str

    @classmethod
    def read(cls, path: Path) -> StepRecord:
        """Return the record in *path*."""
        return cls(path.name, path.read_text(errors="replace"))

    @property
    def number(self) -> int:
        """Return the step number that the file name states, or -1 when it states none."""
        match = FILE_NAME.match(self.name)
        return int(match.group(1)) if match else -1

    @property
    def head(self) -> str:
        """Return the text before the first section."""
        return re.split(r"^## ", self.text, maxsplit=1, flags=re.MULTILINE)[0]

    def headings(self) -> list[str]:
        """Return the section headings in the order in which they appear."""
        return re.findall(r"^## (.+?)\s*$", self.text, flags=re.MULTILINE)

    def field(self, label: str) -> str:
        """Return the value of a header line, or ``""`` when it is absent or unset."""
        match = re.search(rf"^{re.escape(label)}:[ \t]*(.*)$", self.head, flags=re.MULTILINE)
        value = match.group(1).strip() if match else ""
        return "" if value == UNSET else value

    def section(self, heading: str) -> str:
        """Return the text of one section, without its heading."""
        pattern = rf"^## {re.escape(heading)}[ \t]*\n(.*?)(?=^## |\Z)"
        match = re.search(pattern, self.text, flags=re.MULTILINE | re.DOTALL)
        return match.group(1) if match else ""

    def part(self, heading: str) -> str:
        """Return the content of one part of the registration."""
        pattern = rf"^### {re.escape(heading)}[ \t]*\n(.*?)(?=^### |\Z)"
        match = re.search(pattern, self.section("Registration"), flags=re.MULTILINE | re.DOTALL)
        return _content(match.group(1)) if match else ""

    @property
    def kind(self) -> str:
        """Return the kind of the row that this record belongs to, ``reportable`` by default."""
        return self.field("Kind").lower() or DEFAULT_KIND

    @property
    def plan_lock(self) -> tuple[int, str] | None:
        """Return the plan row and its hash when an approved plan row locked this record."""
        found = PLAN_LOCK.search(self.section("Registration"))
        return (int(found.group(1)), found.group(2)) if found else None

    def plan_lock_holds(self, root: Path) -> bool:
        """Return whether this record's plan lock still matches the row that it cites."""
        lock = self.plan_lock
        if lock is None:
            return False
        if self.kind == "setup":
            row = plan_table_row(root, lock[0])
            return row is not None and plan_hash(setup_lock_text(row)) == lock[1]
        block = plan_row(root, lock[0])
        return block is not None and plan_hash(block) == lock[1]

    @property
    def holds_up_work(self) -> bool:
        """Return whether this record stops the next step from starting (5.8).

        A record waiting only for a person to accept a ``confirmed`` result does not. Any
        other verdict does, because the result may change the rows that follow.
        """
        if self.state in IN_WORK:
            return True
        return self.state == "awaiting acceptance" and self.verdict != "confirmed"

    @property
    def approved(self) -> bool:
        """Return whether a person approved the registration."""
        return self.field("Status").lower().startswith("approved")

    @property
    def verdict(self) -> str:
        """Return the verdict of the analysis, or ``""`` when it is not one of the three."""
        match = re.search(r"^Verdict:[ \t]*(\S+)", self.section("Analysis"), flags=re.MULTILINE)
        word = match.group(1).lower() if match else ""
        return word if word in VERDICTS else ""

    @property
    def reaches_goal(self) -> str:
        """Return ``"yes"`` or ``"no"``, or ``""`` when neither the analysis nor an amendment says.

        The analysis gives the first answer. A dated entry under Amendments may change it when
        a later result shows that the branch no longer leads to the end goal, or leads to it
        again, and the last answer counts.
        """
        return self._reaches_goal()[0]

    @property
    def reaches_goal_reason(self) -> str:
        """Return the reason written after the answer on the same line, or ``""``."""
        return self._reaches_goal()[1]

    def _reaches_goal(self) -> tuple[str, str]:
        text = f"{self.section('Analysis')}\n{self.section('Amendments')}"
        found = REACHES_GOAL.findall(re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL))
        return (found[-1][0].lower(), found[-1][1].strip()) if found else ("", "")

    def person_fields(self) -> tuple[str, ...]:
        """Return the values of the four lines that only a person sets."""
        status = "approved" if self.approved else "draft"
        return (status, *(self.field(label) for label in PERSON_FIELDS[1:]))

    def registration_hash(self) -> str:
        """Return the hash that locks the title and the registration."""
        title = self.text.split("\n", 1)[0].strip()
        kind = [f"Kind: {self.field('Kind')}"] if self.field("Kind") else []
        lines = [line.rstrip() for line in self.section("Registration").strip().splitlines()]
        return hashlib.sha256("\n".join([title, *kind, *lines]).encode()).hexdigest()[:16]

    def before_amendments(self) -> str:
        """Return the text that a closed record does not change."""
        return re.split(r"^## Amendments", self.text, maxsplit=1, flags=re.MULTILINE)[0]

    def unfinished_parts(self) -> list[str]:
        """Return the parts of the registration that are empty or hold a ``TODO`` placeholder."""
        parts = SETUP_PARTS if self.kind == "setup" else PARTS
        return [p for p in parts if not self.part(p) or PLACEHOLDER.search(self.part(p))]

    @property
    def state(self) -> str:
        """Return the state: draft, open, awaiting analysis, awaiting acceptance or closed."""
        if not self.approved:
            return "draft"
        if self.kind == "setup":
            return "closed" if self.field(DONE) else "open"
        if self.field("Plan reviewed by"):
            return "closed"
        if not _content(self.section("Result")):
            return "open"
        if self.verdict and _content(self.section("Consequence for the plan")):
            return "awaiting acceptance"
        return "awaiting analysis"

    def problems(self) -> list[str]:
        """Return every way in which this record breaks the format or its own lock."""
        found = []
        if self.number < 0:
            found.append("the file name is not `<two digits>-<lowercase-name>.md`")
        if not re.match(r"^# Step \d+: \S", self.text):
            found.append("the first line is not `# Step <number>: <one sentence>`")
        if self.headings() != list(SECTIONS):
            found.append("the sections are not exactly, in order: " + ", ".join(SECTIONS))
        if self.kind not in KINDS:
            found.append(f"its kind '{self.kind}' is not one of {', '.join(KINDS)}")
        if self.kind == "setup":
            found += self._setup_problems()
        elif self.field(DONE):
            found.append("only a setup record has a Done line; this one is closed by acceptance")
        if self.approved:
            if self.unfinished_parts():
                found.append("approved with an unfinished registration")
            if self.kind != "setup" and not BUDGET_ROW.search(self.part("Discretion")):
                found.append(
                    "the Discretion part holds no budget row, so the step has no bound "
                    "(sequencing.md 5.10)"
                )
            if self.field("Registered") != self.registration_hash():
                found.append(
                    "the registration differs from the one that was approved "
                    f"(recorded {self.field('Registered') or 'nothing'}, "
                    f"present {self.registration_hash()})"
                )
        else:
            later = ("Result", "Consequence for the plan")
            if any(_content(self.section(s)) for s in later) or self.verdict:
                found.append("holds a result or an analysis, and the registration is not approved")
            if any(self.field(label) for label in PERSON_FIELDS[1:]):
                found.append("a draft holds an approval, a hash or a plan review")
        analysed = self.verdict and _content(self.section("Consequence for the plan"))
        if self.field("Plan reviewed by") and self.approved and not analysed:
            found.append("closed without a verdict and a consequence for the plan")
        return found

    def _setup_problems(self) -> list[str]:
        """Return the ways in which a setup record breaks its short format."""
        found = []
        if self.verdict:
            found.append("a setup record states no verdict; its done-condition is its result")
        if self.field("Plan reviewed by"):
            found.append("a setup record is closed with `done`, not accepted")
        if self.field(DONE) and not self.holds_output():
            found.append(
                "it is done, and its Result holds no fenced code block with the output of the "
                "done-condition command"
            )
        return found

    def holds_output(self) -> bool:
        """Return whether the Result holds a fenced code block, as the output of a command."""
        return bool(OUTPUT_BLOCK.search(_content(self.section("Result"))))

    def with_field(self, label: str, value: str) -> StepRecord:
        """Return a copy in which one header line holds *value*."""
        pattern = rf"^{re.escape(label)}:.*$"
        head = re.sub(pattern, f"{label}: {value}", self.head, count=1, flags=re.MULTILINE)
        return StepRecord(self.name, head + self.text[len(self.head) :])


def locked_change(before: StepRecord, after: StepRecord | None) -> str | None:
    """Return the reason why *after* breaks a lock that *before* holds, or ``None``."""
    if not before.approved:
        return None
    if after is None:
        return "an approved record was deleted"
    if before.registration_hash() != after.registration_hash() or not after.approved:
        return (
            "the registration of an approved record changed. The expectation stays as it "
            "was written; a correction is a dated entry under Amendments"
        )
    if before.state == "closed" and before.before_amendments() != after.before_amendments():
        return "a closed record changed above Amendments"
    return None


def agent_change(
    before: StepRecord | None, after: StepRecord, root: Path | None = None
) -> str | None:
    """Return the reason why an agent may not turn *before* into *after*, or ``None``.

    .. note::
       A new record that an approved plan row locks is the one approval that an agent may
       write, because a person approved that row before the work (sequencing.md 5.8). It is
       allowed only when *root* is given and the row's hash still matches the plan, so a
       forged lock is refused here rather than caught later.
    """
    if after.field(DONE) != (before.field(DONE) if before else ""):
        return (
            "the line Done of a setup record is set by `python3 tools/step_record.py done "
            "<row>`, which checks that the Result holds the output of the done-condition"
        )
    held = before.person_fields() if before else ("draft", "", "", "")
    if after.person_fields() != held:
        if before is None and root is not None and after.plan_lock_holds(root):
            return None
        return (
            "the lines " + ", ".join(PERSON_FIELDS) + " are set by a person, with "
            "`python3 tools/step_record.py approve` and `accept`, or by an approved plan row "
            "through `step_record.py new <row> <name> --from-plan`"
        )
    return locked_change(before, after) if before else None


class StepRecords:
    """The step records of one repository."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.folder = root / FOLDER

    def all(self) -> list[StepRecord]:
        """Return every record, ordered by file name. ``README.md`` is not a record."""
        if not self.folder.is_dir():
            return []
        paths = sorted(p for p in self.folder.glob("*.md") if p.name != "README.md")
        return [StepRecord.read(p) for p in paths]

    def in_work(self) -> list[StepRecord]:
        """Return the records that stop the next step from starting (5.8)."""
        return [r for r in self.all() if r.holds_up_work]

    def find(self, number: int) -> StepRecord:
        """Return the record of step *number*.

        Raises
        ------
        LookupError
            No record, or more than one record, has that number.
        """
        hits = [r for r in self.all() if r.number == number]
        if len(hits) != 1:
            raise LookupError(f"{len(hits)} records in {FOLDER}/ have the number {number:02d}")
        return hits[0]

    def write(self, record: StepRecord) -> None:
        """Write *record* to its file."""
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / record.name).write_text(record.text)

    def problems(self) -> list[str]:
        """Return the problems of every record, and of the set as a whole."""
        records = self.all()
        found = [f"{FOLDER}/{r.name}: {p}" for r in records for p in r.problems()]
        numbers = [r.number for r in records if r.number >= 0]
        for number in sorted({n for n in numbers if numbers.count(n) > 1}):
            found.append(f"{FOLDER}/: more than one record has the number {number:02d}")
        for record in records:
            if record.plan_lock and not record.plan_lock_holds(self.root):
                row = record.plan_lock[0]
                found.append(
                    f"{FOLDER}/{record.name}: it was locked by row {row} of {PLAN_FILE}, and "
                    "that row has changed. The expectation stays as it was approved; a "
                    "correction is a dated entry under Amendments"
                )
        in_work = [r.name for r in records if r.holds_up_work]
        if len(in_work) > 1:
            found.append(
                f"{FOLDER}/: {len(in_work)} records hold up the next step "
                f"({', '.join(in_work)}). One step is in work at a time"
            )
        return found


class History:
    """Reads earlier versions of the step records from git."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def _git(self, *args: str) -> str | None:
        done = subprocess.run(
            ["git", *args], cwd=self.root, capture_output=True, text=True, check=False
        )
        return done.stdout if done.returncode == 0 else None

    def merge_base(self, ref: str) -> str | None:
        """Return the commit that *ref* and ``HEAD`` share, or ``None``."""
        out = self._git("merge-base", ref, "HEAD")
        return out.strip() if out else None

    def has_commit(self) -> bool:
        """Return whether the repository has a first commit."""
        return self._git("rev-parse", "--verify", "-q", "HEAD") is not None

    def records_at(self, ref: str) -> list[StepRecord] | None:
        """Return the records at *ref*, or ``None`` when git cannot list them."""
        listing = self._git("ls-tree", "-r", "--name-only", ref, "--", FOLDER)
        if listing is None:
            return None
        records = []
        for path in listing.splitlines():
            name = Path(path).name
            text = self._git("show", f"{ref}:{path}")
            if name != "README.md" and name.endswith(".md") and text is not None:
                records.append(StepRecord(name, text))
        return records

    def record_at(self, ref: str, name: str) -> StepRecord | None:
        """Return one record at *ref*. The empty ref is the index."""
        text = self._git("show", f"{ref}:{FOLDER}/{name}")
        return None if text is None else StepRecord(name, text)


def _from_plan(
    records: StepRecords, number: int, file_name: str, title: str, kind: str = ""
) -> str | None:
    """Return the text of a record that row *number* of the approved plan locks, or ``None``.

    The reason is printed when the row cannot lock a record.
    """
    block = plan_row(records.root, number)
    if block is None or not plan_approved(records.root):
        print(
            f"FAIL {PLAN_FILE} holds no approved '### Row {number}'. A plan row locks a "
            "registration only while the plan states 'Status: approved' and holds that row"
        )
        return None
    parts = plan_parts(block)
    missing = [p for p in PARTS if not parts.get(p)]
    if missing:
        print(
            f"FAIL row {number} of {PLAN_FILE} states no {', '.join(missing)}. A row locks a "
            f"registration only when it holds all five parts as '{PLAN_PART}<part>' sections"
        )
        return None

    text = FORMAT.format(number=number, title=title)
    if kind:
        text = text.replace("\nStatus: ", f"\nKind: {kind}\nStatus: ", 1)
    for part in PARTS:
        head = f"### {part}\n\n"
        start = text.index(head) + len(head)
        end = text.index("\n### ", start) if part != PARTS[-1] else text.index("\n## Result")
        body = parts[part]
        if part == PARTS[0]:
            body += f"\n\nLocked to plan row {number}, {plan_hash(block)}."
        text = text[:start] + body + "\n" + text[end:]
    locked = StepRecord(file_name, text)
    return (
        locked.with_field("Status", "approved")
        .with_field("Approved by", f"the approved plan, {date.today().isoformat()}")
        .with_field("Registered", locked.registration_hash())
        .text
    )


def _setup_from_plan(root: Path, number: int, file_name: str, row: object) -> str | None:
    """Return the text of the short record that a setup row of the approved plan locks.

    The reason is printed when the row cannot lock a record.
    """
    done_when = row.done_when.strip()  # type: ignore[attr-defined]
    if not plan_approved(root):
        print(f"FAIL {PLAN_FILE} is not approved, so its setup rows cannot start")
        return None
    if not done_when or done_when.lower() in ("not-verified", "`not-verified`", "—"):
        print(
            f"FAIL row {number} of {PLAN_FILE} states no done-condition. A setup row is closed "
            "by its done-condition, so a planning session writes it first"
        )
        return None
    text = SETUP_FORMAT.format(
        number=number,
        title=row.step.strip(),  # type: ignore[attr-defined]
        done_when=done_when,
        budget=row.budget.strip() or "none",  # type: ignore[attr-defined]
        lock=plan_hash(setup_lock_text(row)),
    )
    locked = StepRecord(file_name, text)
    return (
        locked.with_field("Status", "approved")
        .with_field("Approved by", f"the approved plan, {date.today().isoformat()}")
        .with_field("Registered", locked.registration_hash())
        .text
    )


def cmd_new(
    records: StepRecords, number: int, name: str, title: str | None, from_plan: bool
) -> int:
    """Create one record, either empty or locked by the plan row that it belongs to."""
    file_name = f"{number:02d}-{name}.md"
    if not FILE_NAME.match(file_name):
        print("FAIL the name is lowercase letters, digits and hyphens")
        return 1
    if any(r.number == number for r in records.all()):
        print(f"FAIL a record with the number {number:02d} exists in {FOLDER}/")
        return 1
    if not from_plan:
        if not title or not title.strip():
            print("FAIL --title states the step in one sentence, or --from-plan takes it")
            return 1
        records.write(StepRecord(file_name, FORMAT.format(number=number, title=title.strip())))
        print(f"{FOLDER}/{file_name} was created. Its registration is written before the work.")
        return 0

    held = [f"{r.name} is {r.state}" for r in records.in_work()]
    if held:
        print("FAIL a record is in work, and one step runs at a time:\n  " + "\n  ".join(held))
        return 1
    row = plan_table_row(records.root, number)
    kind = row.kind if row is not None else ""  # type: ignore[attr-defined]
    if kind == "setup":
        text = _setup_from_plan(records.root, number, file_name, row)
        if text is None:
            return 1
        records.write(StepRecord(file_name, text))
        print(
            f"{FOLDER}/{file_name} was created from setup row {number} of {PLAN_FILE}. The work "
            "may start. When the done-condition passes, put its output in the Result and run "
            f"`python3 tools/step_record.py done {number}`."
        )
        return 0
    block = plan_row(records.root, number)
    if title is None and block:
        first = block.splitlines()[0]
        title = re.sub(r"^### Row \d+\s*[-\u2014:]*\s*", "", first).strip()
    text = _from_plan(records, number, file_name, (title or f"row {number}").strip(), kind)
    if text is None:
        return 1
    records.write(StepRecord(file_name, text))
    print(
        f"{FOLDER}/{file_name} was created from row {number} of {PLAN_FILE} and is locked by "
        "the approval of that plan. The work may start; no further approval is needed."
    )
    return 0


def cmd_status(records: StepRecords) -> int:
    """Print every record with its state."""
    found = records.all()
    print(f"{len(found)} step records in {FOLDER}/")
    for record in found:
        verdict = f"  verdict: {record.verdict}" if record.verdict else ""
        kind = "  (setup)" if record.kind == "setup" else ""
        print(f"  {record.number:02d}  {record.state:<20}{record.name}{verdict}{kind}")
    in_work = records.in_work()
    print(
        f"In work: {in_work[0].name}"
        if in_work
        else "No record is approved and open, so the step gate denies edits in the code folders."
    )
    return 0


def cmd_approve(records: StepRecords, number: int, by: str) -> int:
    """Lock the registration of one record, in the name of a person."""
    try:
        record = records.find(number)
    except LookupError as exc:
        print(f"FAIL {exc}")
        return 1
    blockers = [f"{r.name} is {r.state}" for r in records.in_work()]
    if record.state != "draft":
        blockers.append(f"{record.name} is {record.state}; only a draft is approved")
    if record.unfinished_parts():
        blockers.append("unfinished in the registration: " + ", ".join(record.unfinished_parts()))
    if not BUDGET_ROW.search(record.part("Discretion")):
        blockers.append(
            "the Discretion part holds no budget row, so the step has no bound (sequencing.md 5.10)"
        )
    blockers += [p for p in record.problems() if "sections" in p or "first line" in p]
    if not by.strip():
        blockers.append("--by states who approves")
    if blockers:
        print("FAIL the registration was not approved:\n  " + "\n  ".join(blockers))
        return 1
    approved = (
        record.with_field("Status", "approved")
        .with_field("Approved by", f"{by.strip()}, {date.today().isoformat()}")
        .with_field("Registered", record.registration_hash())
    )
    records.write(approved)
    print(f"{record.name} is approved and locked as {approved.field('Registered')}.")
    return 0


def cmd_approve_plan(root: Path, by: str) -> int:
    """Set the two lines at the top of the global plan, in the name of a person."""
    path = root / PLAN_FILE
    if not path.is_file():
        print(f"FAIL {PLAN_FILE} does not exist.")
        return 1
    text = path.read_text(encoding="utf-8")
    found = re.search(r"^## ", text, flags=re.MULTILINE)
    head, body = (text[: found.start()], text[found.start() :]) if found else (text, "")
    lines = {"Status": "approved", "Approved by": f"{by.strip()}, {date.today().isoformat()}"}
    reason = ""
    if not by.strip():
        reason = "--by states who approves"
    elif plan_approved(root):
        reason = "it is approved already. Set `Status: draft` before it is revised"
    elif any(len(re.findall(rf"^{name}:", head, flags=re.MULTILINE)) != 1 for name in lines):
        reason = "its top does not hold one line `Status:` and one line `Approved by:`"
    elif re.search(rf"^Status:[ \t]*{OUTLINE}\b", head, flags=re.MULTILINE):
        reason = "it is an outline, and its steps are not worked out yet (/plan-project)"
    if reason:
        print(f"FAIL {PLAN_FILE} was not approved: {reason}.")
        return 1
    changed = []
    for line in head.split("\n"):
        name = line.split(":", 1)[0]
        changed.append(f"{name}: {lines[name]}" if name in lines else line)
    path.write_text("\n".join(changed) + body, encoding="utf-8")
    print(f"{PLAN_FILE} is approved. The steps that it registers may start, one at a time.")
    return 0


def cmd_accept(records: StepRecords, number: int, by: str) -> int:
    """Close one record, in the name of a person who read its analysis."""
    try:
        record = records.find(number)
    except LookupError as exc:
        print(f"FAIL {exc}")
        return 1
    if record.kind == "setup":
        print(
            f"FAIL {record.name} belongs to a setup row. The agent closes it with "
            f"`python3 tools/step_record.py done {number}` once its done-condition passes"
        )
        return 1
    problems = record.problems()
    if record.state != "awaiting acceptance" or problems or not by.strip():
        reason = "; ".join(problems) or (
            f"it is {record.state}. A record is accepted when it holds a result, a verdict "
            "and a consequence for the plan, and --by states who accepts"
        )
        print(f"FAIL {record.name} was not accepted: {reason}")
        return 1
    records.write(
        record.with_field("Plan reviewed by", f"{by.strip()}, {date.today().isoformat()}")
    )
    print(f"{record.name} is closed. The next step may be registered and approved.")
    if not record.reaches_goal:
        print(
            f"NOTE {record.name} does not say whether its step still leads to the end goal. "
            "/reevaluate writes the line 'Reaches the end goal: yes' or 'no, because ...' in "
            "an Amendments entry; until then the plan map shows the step as not re-evaluated."
        )
    return 0


def cmd_done(records: StepRecords, number: int) -> int:
    """Close the record of a setup row whose Result holds the done-condition's output."""
    try:
        record = records.find(number)
    except LookupError as exc:
        print(f"FAIL {exc}")
        return 1
    reasons = []
    if record.kind != "setup":
        reasons.append(
            f"it belongs to a {record.kind} row, whose record a person accepts "
            "(`step_record.py accept`)"
        )
    elif record.state != "open":
        reasons.append(f"it is {record.state}; only an open setup record is done")
    elif not record.holds_output():
        reasons.append(
            "its Result holds no fenced code block. Run the done-condition command, paste its "
            "output into the Result in a code block, and run `done` again"
        )
    reasons += record.problems()
    if reasons:
        print(f"FAIL {record.name} is not done:\n  " + "\n  ".join(reasons))
        return 1
    records.write(record.with_field(DONE, date.today().isoformat()))
    print(
        f"{record.name} is done. Tell the user in one line that setup row {number} is "
        "finished and where its output is; nothing waits for their answer."
    )
    return 0


def cmd_check(records: StepRecords, staged: bool, base: str | None) -> int:
    """Check the format, the locks and, with a git option, the history."""
    problems = records.problems()
    history = History(records.root)
    earlier: list[StepRecord] | None = []
    after_ref = "HEAD"
    if staged:
        after_ref = ""
        earlier = history.records_at("HEAD") if history.has_commit() else []
    elif base is not None:
        shared = history.merge_base(base)
        earlier = history.records_at(shared) if shared else None
    if earlier is None:
        print("FAIL git could not read the earlier step records", file=sys.stderr)
        return 2
    for before in earlier:
        reason = locked_change(before, history.record_at(after_ref, before.name))
        if reason:
            problems.append(f"{FOLDER}/{before.name}: {reason}")
    print(f"{len(records.all())} step records; {len(earlier)} compared with an earlier version")
    for problem in problems:
        print(f"  FAIL {problem}", file=sys.stderr)
    return 1 if problems else 0


def _row_or_plan(value: str) -> int | str:
    """Return the row number that *value* states, or the word ``plan``."""
    return value if value == "plan" else int(value)


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="repository root")
    sub = ap.add_subparsers(dest="command", required=True)

    new = sub.add_parser("new", help="create a record from the fixed format")
    new.add_argument("number", type=int, help="the number of the plan row")
    new.add_argument("name", help="a short name, lowercase with hyphens")
    new.add_argument("--title", help="the step in one sentence; the plan row states it")
    new.add_argument(
        "--from-plan",
        action="store_true",
        help="fill the registration from the approved plan row and lock it to that row",
    )

    sub.add_parser("status", help="list every record with its state")
    done = sub.add_parser("done", help="close the record of a setup row; the agent runs this")
    done.add_argument("number", type=int, help="the number of the plan row")

    for command, text in (("approve", "lock a registration"), ("accept", "close a record")):
        person = sub.add_parser(command, help=f"{text}; a person runs this")
        person.add_argument(
            "number",
            type=_row_or_plan if command == "approve" else int,
            help="the plan row; `approve` also takes the word plan",
        )
        person.add_argument("--by", required=True, help="the name of the person")

    check = sub.add_parser("check", help="check the format and the locks")
    mode = check.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true", help="compare the index with HEAD")
    mode.add_argument("--base", help="compare HEAD with the merge base of this ref")

    args = ap.parse_args()
    records = StepRecords(args.root.resolve())
    if args.command == "new":
        return cmd_new(records, args.number, args.name, args.title, args.from_plan)
    if args.command == "status":
        return cmd_status(records)
    if args.command == "approve" and args.number == "plan":
        return cmd_approve_plan(records.root, args.by)
    if args.command == "approve":
        return cmd_approve(records, args.number, args.by)
    if args.command == "accept":
        return cmd_accept(records, args.number, args.by)
    if args.command == "done":
        return cmd_done(records, args.number)
    return cmd_check(records, args.staged, args.base)


if __name__ == "__main__":
    raise SystemExit(main())
