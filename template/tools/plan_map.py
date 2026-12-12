#!/usr/bin/env python3
"""The plan at a glance: the end goal, its parts and the rows of each part as a mind map.

The page is ``docs/notebook/plan.html``, the subpage of the research map. It is built from
the end goal in ``CLAUDE.md`` and from four parts of ``docs/plan/PLAN.md``: the
``Overview`` table, which names the parts of the goal and the rows that serve each part,
the ``Steps`` table, the ``Open decisions`` table and the status line. A row's colour comes
from its step record when there is one. Clicking a node shows its gist, and a comment on the
published page reaches the next session (``/notebook``). The page is never edited by hand.

The user reads this map before approving the plan, often instead of reading the plan. A map
that leaves out a row, or shows it as more advanced than the plan says, is worse than no map.
So the tool writes no page, and deletes an earlier one, when the tool itself fails and when
any row cannot be shown as the plan states it: a table line that is not a well-formed row, a
row number that is not a whole number or appears twice, a status that is not one of the
four, a ``Blocked by`` cell that names a row the plan does not have, a row that is in no
part or in two, a part that names a row the plan does not have, a row with more than one
step record, a step record whose file name states no row, and a verdict in a record whose
registration nobody approved.

The plan is approved only as ``tools/step_record.py`` reads it, and a verdict colours a row
only after a person has accepted its record; until then the row is marked as waiting, and
"Waiting on you" lists it.

Standard library only. The page is one self-contained HTML file with no external script.

Usage
-----
``python3 tools/plan_map.py build [--out docs/notebook/plan.html]``
    Write the page, or list every reason why it cannot be written and exit 1.
``python3 tools/plan_map.py check``
    List the same reasons without writing anything; exit 1 when there is one.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from step_record import StepRecord, StepRecords, plan_approved

PLAN = Path("docs/plan/PLAN.md")
OUT = Path("docs/notebook/plan.html")
PAGE = Path(__file__).resolve().with_name("plan_map_page.html")
STATUSES = ("open", "in progress", "closed", "dropped")
OPEN_ANSWER = re.compile(
    r"^(?:[-—\u2013?]*|unanswered|unknown|n/a|not-verified|(?:open|undecided|not decided|tbd|"
    r"tbc|todo|pending|awaiting|waiting|ask|none yet|no answer|not yet|to be decided|"
    r"to be confirmed|[-—\u2013]+ *\()\b.*)$"
)
TEMPLATE_PART = "A broken commit fails CI, and one unit runs from input to ledger row"
WIDEST_RANGE = 500
PLACEHOLDER = re.compile(r"@@(GOAL|SUMMARY|WAITING|SVG|DATA)@@")
CELL_BREAK = re.compile(r"(?<!\\)\|")
EN_DASH = chr(0x2013)
ROW_LIST = re.compile(rf"^(\d+)(?:\s*[-{EN_DASH}]\s*(\d+))?$")
GOAL_W, PART_W, ROW_W, GAP, PAD = 220, 200, 340, 48, 20
ROW_H, ROW_GAP, PART_GAP, PART_H = 62, 8, 22, 58
SUB = ' class="sub"'


class PlanMapError(Exception):
    """The plan cannot be drawn without leaving out or changing a row."""


@dataclass
class Table:
    """One Markdown table of a plan section, read by the names of its columns."""

    section: str
    header: list[str]
    rows: list[tuple[int, list[str]]]

    @classmethod
    def read(cls, section: str, body: str, first_line: int, problems: list[str]) -> Table:
        """Return the table of *body*, adding to *problems* each line that is not a row.

        Every line of the section that starts with ``|`` belongs to the table, whatever the
        blank lines or the prose between them, so no row is dropped silently.
        """
        lines = [
            (first_line + offset, line.strip())
            for offset, line in enumerate(body.splitlines())
            if line.strip().startswith("|")
        ]
        if len(lines) < 2 or not re.fullmatch(r"\|?[\s:|-]+\|?", lines[1][1]):
            problems.append(f"{PLAN} '## {section}' holds no table with a header row.")
            return cls(section, [], [])
        header = [cell.lower() for cell in _cells(lines[0][1])]
        rows = []
        for number, line in lines[2:]:
            cells = _cells(line)
            if len(cells) != len(header):
                problems.append(
                    f"{PLAN} line {number}: a row of '{section}' has {len(cells)} cells and "
                    f"its header has {len(header)}, so the map cannot tell which cell is which."
                )
                continue
            rows.append((number, cells))
        return cls(section, header, rows)

    def column(self, name: str, problems: list[str]) -> int:
        """Return the index of the column whose header starts with *name*, or -1."""
        for index, title in enumerate(self.header):
            if title.strip("`*") == name or title.startswith(name):
                return index
        if self.header:
            problems.append(f"{PLAN} '## {self.section}' has no column '{name}'.")
        return -1


def _cells(line: str) -> list[str]:
    """Split a table line into its cells; an escaped ``\\|`` stays inside its cell."""
    inner = line.strip()
    inner = inner[1:] if inner.startswith("|") else inner
    inner = inner[:-1] if inner.endswith("|") and not inner.endswith("\\|") else inner
    return [cell.strip().replace("\\|", "|") for cell in CELL_BREAK.split(inner)]


def _section(text: str, title: str) -> tuple[str, int] | None:
    """Return the body of ``## <title>`` and the line number where it starts."""
    found = re.search(rf"^## {re.escape(title)}[ \t]*$", text, flags=re.MULTILINE)
    if not found:
        return None
    rest = text[found.end() :]
    following = re.search(r"^## ", rest, flags=re.MULTILINE)
    body = rest[: following.start()] if following else rest
    return body, text[: found.end()].count("\n") + 1


def _row_numbers(cell: str) -> list[int] | None:
    """Return the rows that a cell such as ``1, 3-5`` names, or ``None`` when it cannot."""
    numbers: list[int] = []
    for token in (t.strip() for t in cell.split(",")):
        found = ROW_LIST.match(token)
        if not found:
            return None
        start, end = int(found.group(1)), int(found.group(2) or found.group(1))
        if end < start or end - start > WIDEST_RANGE:
            return None
        numbers.extend(range(start, end + 1))
    return numbers


def _is_open(answer: str) -> bool:
    """Return whether an Answer cell still waits for the user: empty, a dash or a placeholder."""
    return bool(OPEN_ANSWER.match(answer.strip().strip("`*_~ .()[]").lower()))


def _part_text(text: str, heading: str) -> str:
    """Return the whole text under ``#### <heading>`` in *text*, on one line, or ``""``."""
    found = re.search(
        rf"^#### {re.escape(heading)}[ \t]*\n(.*?)(?=^#{{2,4}} |\Z)",
        text,
        flags=re.MULTILINE | re.DOTALL | re.IGNORECASE,
    )
    return _joined(found.group(1)) if found else ""


def _joined(text: str) -> str:
    """Remove HTML comments and join every line of *text* into one."""
    return " ".join(re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).split())


def _plain(text: str) -> str:
    """Remove HTML comments and join the lines of the first paragraph."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).strip()
    return " ".join(text.split("\n\n", 1)[0].split()) if text else ""


@dataclass
class Row:
    """One row of the Steps table, with the verdict of its step record when there is one."""

    number: int
    step: str
    done_when: str
    tier: str
    status: str
    blocked_by: list[int]
    budget: str
    expected: str
    registered: bool
    record: StepRecord | None = None
    part: str = ""

    @property
    def state(self) -> str:
        """Return the class that colours the node.

        A dropped row stays dropped. A verdict colours the row only once a person has
        accepted its record, and a result that waits for acceptance has a colour of its own,
        so the map never shows as settled a result that the user has not read.
        """
        if self.status == "dropped" or self.record is None:
            return self.status
        if self.record.state == "closed" and self.record.verdict:
            return self.record.verdict
        if self.record.state == "awaiting acceptance":
            return "awaiting"
        return self.status

    @property
    def label(self) -> str:
        """Return the status line under the step, which never claims more than the plan."""
        label = f"row {self.number} · {self.status}"
        if self.record is None or not self.record.verdict:
            return label
        waiting = ", to accept" if self.record.state == "awaiting acceptance" else ""
        return f"{label} · {self.record.verdict}{waiting}"


@dataclass
class Part:
    """One part of the end goal and the rows that serve it, from the Overview table."""

    index: int
    name: str
    settles: str
    rows: list[int] = field(default_factory=list)


@dataclass
class Decision:
    """One open decision that only the user can take."""

    text: str
    blocks: str
    needed_by: str
    answer: str

    @property
    def open(self) -> bool:
        """Return whether the answer is empty, a dash or a placeholder."""
        return _is_open(self.answer)


class PlanOverview:
    """The goal, the parts, the rows and the open decisions of one repository's plan.

    Reading never stops at the first defect. Every reason why a row cannot be shown is kept
    in ``problems``, so that one run names them all.
    """

    def __init__(self, root: Path) -> None:
        self.root = root
        self.problems: list[str] = []
        self.text = self._read(root / PLAN)
        self.goal = self._goal()
        self.goal_test = _plain((_section(self.text, "End goal and its test") or ("", 0))[0])
        self.status, self.approved_by = self._status()
        self.approved = plan_approved(root)
        self.rows = self._rows()
        self.parts = self._parts()
        self.decisions = self._decisions()
        self.proposed = self._proposed()
        self._attach_records()
        if self.problems and TEMPLATE_PART in self.text:
            self.problems.append(
                f"{PLAN} '## Overview' still holds the template's example part. An update of "
                "the template adds it to a plan written before the Overview existed; a planning "
                "session (/plan-project) replaces it with the parts that the user confirmed."
            )

    def _read(self, path: Path) -> str:
        if not path.is_file():
            self.problems.append(f"{PLAN} does not exist; /plan-project writes it.")
            return ""
        return path.read_text(encoding="utf-8", errors="replace")

    def _goal(self) -> str:
        path = self.root / "CLAUDE.md"
        text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
        after = text.split("## The end goal", 1)[1] if "## The end goal" in text else ""
        lines = after.split("\n## ", 1)[0].splitlines()
        goal = " ".join(" ".join(ln.lstrip(">").split()) for ln in lines if ln.startswith(">"))
        if not goal:
            self.problems.append(
                "CLAUDE.md states no end goal as quoted lines in '## The end goal'."
            )
        return goal

    def _status(self) -> tuple[str, str]:
        head = re.split(r"^## ", self.text, maxsplit=1, flags=re.MULTILINE)[0]
        status = re.search(r"^Status:[ \t]*(.*)$", head, flags=re.MULTILINE)
        approver = re.search(r"^Approved by:[ \t]*(.*)$", head, flags=re.MULTILINE)
        return (
            status.group(1).strip() if status else "not stated",
            approver.group(1).strip() if approver else "—",
        )

    def _table(self, title: str, required: bool) -> Table | None:
        found = _section(self.text, title)
        if found is None:
            if required and self.text:
                self.problems.append(
                    f"{PLAN} has no '## {title}' section, so the map cannot be drawn. "
                    "/plan-project writes it."
                )
            return None
        return Table.read(title, found[0], found[1], self.problems)

    def _rows(self) -> dict[int, Row]:
        table = self._table("Steps", required=True)
        if table is None:
            return {}
        names = ("#", "step", "done when", "tier", "status", "blocked by")
        at = {name: table.column(name, self.problems) for name in names}
        if -1 in at.values():
            return {}
        budget = table.column("resource", [])
        rows: dict[int, Row] = {}
        for line, cells in table.rows:
            cell = {name: cells[index] for name, index in at.items()}
            where = f"{PLAN} line {line}"
            if not re.fullmatch(r"[0-9]+", cell["#"]):
                self.problems.append(
                    f"{where}: the row number '{cell['#']}' is not a whole number, so the row "
                    "cannot be placed on the map."
                )
                continue
            number = int(cell["#"])
            if number in rows:
                self.problems.append(f"{where}: row {number} appears more than once in Steps.")
                continue
            status = cell["status"].strip("`* ").lower()
            if status not in STATUSES:
                self.problems.append(
                    f"{where}: row {number} has the status '{cell['status']}', which is not one "
                    f"of {', '.join(STATUSES)}, so the map cannot colour it truthfully."
                )
            if not cell["step"]:
                self.problems.append(f"{where}: row {number} states no step.")
            blocked = cell["blocked by"].strip("`* ")
            none = blocked.lower() in ("", "—", "-", "none")
            numbers: list[int] | None = [] if none else _row_numbers(blocked)
            if numbers is None:
                self.problems.append(
                    f"{where}: row {number} is blocked by '{cell['blocked by']}', which is not "
                    "a list of row numbers."
                )
                numbers = []
            rows[number] = Row(
                number=number,
                step=cell["step"],
                done_when=cell["done when"],
                tier=cell["tier"],
                status=status,
                blocked_by=numbers,
                budget=cells[budget] if budget >= 0 else "",
                expected=self._expected(number),
                registered=bool(re.search(rf"^### Row {number}\b", self.text, re.MULTILINE)),
            )
        if not rows and table.header:
            self.problems.append(f"{PLAN} '## Steps' holds no row.")
        for row in rows.values():
            for other in row.blocked_by:
                if other not in rows:
                    self.problems.append(
                        f"{PLAN}: row {row.number} is blocked by row {other}, which the plan "
                        "does not have."
                    )
        return rows

    def _expected(self, number: int) -> str:
        """Return the expected outcome of the row's registration, or ``""`` when it has none."""
        found = re.search(
            rf"^### Row {number}\b.*?(?=^### |^## |\Z)",
            self.text,
            flags=re.MULTILINE | re.DOTALL,
        )
        return _part_text(found.group(0), "Expected outcome") if found else ""

    def _parts(self) -> list[Part]:
        table = self._table("Overview", required=True)
        if table is None:
            return []
        at = {n: table.column(n, self.problems) for n in ("part", "what it settles", "rows")}
        if -1 in at.values():
            return []
        parts: list[Part] = []
        owner: dict[int, str] = {}
        for line, cells in table.rows:
            name, settles, listed = (cells[at[n]] for n in ("part", "what it settles", "rows"))
            where = f"{PLAN} line {line}"
            numbers = _row_numbers(listed.strip("`* "))
            if not name or numbers is None:
                self.problems.append(
                    f"{where}: the Overview row '{name or '?'}' needs a part name and a list of "
                    f"row numbers such as '1, 3-5', a range of at most {WIDEST_RANGE} rows; "
                    f"it has '{listed}'."
                )
                continue
            if any(name == part.name for part in parts):
                self.problems.append(f"{where}: the part '{name}' appears twice in Overview.")
                continue
            part = Part(len(parts) + 1, name, settles)
            for number in sorted(set(numbers)):
                if numbers.count(number) > 1:
                    self.problems.append(f"{where}: the part '{name}' lists row {number} twice.")
                if number not in self.rows:
                    self.problems.append(
                        f"{where}: the part '{name}' names row {number}, which Steps does not have."
                    )
                elif number in owner:
                    self.problems.append(
                        f"{where}: row {number} is in both '{owner[number]}' and '{name}'; "
                        "a row serves one part."
                    )
                else:
                    owner[number] = name
                    part.rows.append(number)
                    self.rows[number].part = name
            parts.append(part)
        for number in sorted(set(self.rows) - set(owner)):
            self.problems.append(
                f"{PLAN}: row {number} is in no part of the Overview, so the map would leave it "
                "out. A planning session places it in the part that it serves, among the parts "
                "that the user confirmed."
            )
        return parts

    def _decisions(self) -> list[Decision]:
        table = self._table("Open decisions", required=False)
        if table is None:
            return []
        names = ("decision", "blocks", "needed by", "answer")
        at = {name: table.column(name, self.problems) for name in names}
        if -1 in at.values():
            return []
        return [Decision(*(cells[at[name]] for name in names)) for _, cells in table.rows]

    def _proposed(self) -> list[str]:
        """Return the first cell of each row under Proposed steps, which the user decides."""
        found = _section(self.text, "Proposed steps")
        if found is None or not re.search(r"^\s*\|", found[0], flags=re.MULTILINE):
            return []
        table = Table.read("Proposed steps", found[0], found[1], self.problems)
        return [c[0] for _, c in table.rows if c and c[0] and not c[0].startswith("~~")]

    def _attach_records(self) -> None:
        try:
            records = StepRecords(self.root).all()
        except OSError as exc:
            self.problems.append(f"The step records cannot be read: {exc}")
            return
        for record in records:
            if record.number < 0:
                self.problems.append(
                    f"docs/plan/steps/{record.name} is not named as a step record is "
                    "(`<two digits>-<lowercase-name>.md`), so the map cannot tell which row its "
                    "verdict belongs to."
                )
                continue
            if record.approved and record.field("Registered") != record.registration_hash():
                self.problems.append(
                    f"docs/plan/steps/{record.name}: its registration differs from the one that "
                    "was approved, so the map cannot tell which expectation its verdict answers."
                )
            if record.verdict and not record.approved:
                self.problems.append(
                    f"docs/plan/steps/{record.name} states a verdict, and nobody approved its "
                    "registration, so there is no expectation for the verdict to be read against."
                )
            row = self.rows.get(record.number)
            if row is None:
                if self.rows:
                    self.problems.append(
                        f"docs/plan/steps/{record.name} belongs to row {record.number}, which "
                        "Steps does not have. Mark a row dropped instead of deleting it."
                    )
            elif row.record is not None:
                self.problems.append(
                    f"Row {record.number} has two step records, {row.record.name} and "
                    f"{record.name}, so the map cannot tell which verdict holds."
                )
            else:
                row.record = record

    def waiting_records(self) -> list[str]:
        """Return a sentence for each step record that waits on a person, in row order."""
        items = []
        for number in sorted(self.rows):
            record = self.rows[number].record
            if record is None or self.rows[number].status == "dropped":
                continue
            path = f"`docs/plan/steps/{record.name}`"
            if record.state == "draft":
                items.append(
                    f"Row {number}: approve its registration in {path}, with "
                    f"`python3 tools/step_record.py approve {number}`."
                )
            elif record.state == "awaiting acceptance" and record.verdict == "confirmed":
                items.append(
                    f"Row {number}: its result confirmed the expectation. Read {path}, then "
                    f"accept it with `python3 tools/step_record.py accept {number}`."
                )
            elif record.state == "awaiting acceptance":
                items.append(
                    f"Row {number}: its verdict is {record.verdict}, so the next step waits "
                    f"until you have read {path}."
                )
        return items

    def counts(self) -> dict[str, int]:
        """Return the number of rows in each status, in the order of ``STATUSES``."""
        found = {status: 0 for status in STATUSES}
        for row in self.rows.values():
            found[row.status] = found.get(row.status, 0) + 1
        return found


@dataclass
class Box:
    """A node of the mind map, where it is drawn and what its panel shows."""

    id: str
    kind: str
    state: str
    lines: list[str]
    x: int
    y: int
    w: int
    h: int
    panel: dict[str, Any]
    parent: str = ""


def _wrap(text: str, width: int, keep: int) -> list[str]:
    """Wrap *text* to *keep* lines of about *width* characters, ending a cut with an ellipsis."""
    lines: list[str] = []
    line = ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = ""
        line = f"{line} {word}".strip()
    lines.append(line)
    if len(lines) > keep:
        lines = lines[:keep]
        lines[-1] = lines[-1].rstrip(" ,.;:") + "…"
    return lines


class MindMap:
    """The layout of a ``PlanOverview``: the goal, then its parts, then the rows of each part."""

    def __init__(self, overview: PlanOverview) -> None:
        if overview.problems:
            raise PlanMapError("\n".join(overview.problems))
        self.overview = overview
        self.boxes: list[Box] = []
        self._layout()
        shown = sum(1 for box in self.boxes if box.kind == "row")
        if shown != len(overview.rows):
            raise PlanMapError(f"The map shows {shown} of the plan's {len(overview.rows)} rows.")

    def _layout(self) -> None:
        plan = self.overview
        part_x = PAD + GOAL_W + GAP
        row_x = part_x + PART_W + GAP
        y = PAD
        for part in plan.parts:
            block = max(len(part.rows) * (ROW_H + ROW_GAP) - ROW_GAP, PART_H)
            part_id = f"part-{part.index}"
            self.boxes.append(
                Box(
                    part_id,
                    "part",
                    "part",
                    [*_wrap(part.name, 24, 2), self._progress(part)],
                    part_x,
                    y + (block - PART_H) // 2,
                    PART_W,
                    PART_H,
                    self._part_panel(part),
                    "goal",
                )
            )
            row_y = y + max(0, (block - len(part.rows) * (ROW_H + ROW_GAP) + ROW_GAP) // 2)
            for number in sorted(part.rows):
                row = plan.rows[number]
                self.boxes.append(
                    Box(
                        f"row-{number}",
                        "row",
                        row.state,
                        [*_wrap(row.step, 54, 2), row.label],
                        row_x,
                        row_y,
                        ROW_W,
                        ROW_H,
                        self._row_panel(row),
                        part_id,
                    )
                )
                row_y += ROW_H + ROW_GAP
            y += block + PART_GAP
        tallest = max(y - PART_GAP, PAD + PART_H)
        lines = ["End goal", *_wrap(plan.goal, 28, 5)]
        goal_h = 22 + 16 * len(lines)
        self.boxes.insert(
            0,
            Box(
                "goal",
                "goal",
                "goal",
                lines,
                PAD,
                max(PAD, (PAD + tallest) // 2 - goal_h // 2),
                GOAL_W,
                goal_h,
                self._goal_panel(),
            ),
        )
        self.width = row_x + ROW_W + PAD
        self.height = max(tallest, self.boxes[0].y + goal_h) + PAD

    def _progress(self, part: Part) -> str:
        """Return how many rows of *part* are closed; a dropped row is counted apart."""
        statuses = [self.overview.rows[n].status for n in part.rows]
        dropped = statuses.count("dropped")
        text = f"{statuses.count('closed')} of {len(statuses)} rows closed"
        return text + (f", {dropped} dropped" if dropped else "")

    def _goal_panel(self) -> dict[str, Any]:
        plan = self.overview
        return {
            "title": "End goal",
            "tag": f"plan {plan.status}",
            "sections": [
                ["Statement", plan.goal],
                ["How the plan tests it", plan.goal_test or "not-verified"],
                ["Parts", [f"{p.name}: {p.settles}" for p in plan.parts]],
                [
                    "Decisions taken",
                    [f"{d.text}: {d.answer}" for d in plan.decisions if not d.open],
                ],
                ["Approved by", plan.approved_by],
            ],
            "source": "CLAUDE.md",
        }

    def _part_panel(self, part: Part) -> dict[str, Any]:
        rows = self.overview.rows
        return {
            "title": part.name,
            "tag": f"part {part.index} of {len(self.overview.parts)} · {self._progress(part)}",
            "sections": [
                ["What it settles", part.settles or "not stated"],
                [
                    "Rows",
                    [f"Row {n} ({rows[n].status}): {rows[n].step}" for n in sorted(part.rows)],
                ],
            ],
            "source": str(PLAN),
        }

    def _registration(self, row: Row) -> str:
        """Return where the row's registration is and who locked it, stating only what holds."""
        record = row.record
        if record is not None and record.approved:
            return (
                f"In `docs/plan/steps/{record.name}`, with the investigation, the assumptions "
                "and the discretion; it was approved, so it is locked."
            )
        if row.registered:
            return (
                f"Under `### Row {row.number}` in `{PLAN}`, with the investigation, the "
                "assumptions and the discretion; the plan's approval locks it."
            )
        if record is not None:
            return f"Drafted in `docs/plan/steps/{record.name}`, and not yet approved."
        return "None yet; /register-step writes one, and a person approves it, when work starts."

    def _row_panel(self, row: Row) -> dict[str, Any]:
        rows = self.overview.rows
        record = row.record
        locked = _joined(record.part("Expected outcome")) if record is not None else ""
        if record is not None and locked:
            expected = f"{locked} (as locked in `docs/plan/steps/{record.name}`)"
        else:
            expected = row.expected or (
                "Not stated yet; /register-step writes it, and a person approves it, when the "
                "work starts."
            )
        sections: list[list[Any]] = [
            ["Part", row.part],
            ["Done when", row.done_when],
            ["Expected outcome", expected],
            ["Budget", row.budget or "not stated"],
            ["Tier", row.tier],
            ["Blocked by", [f"Row {n} ({rows[n].status}): {rows[n].step}" for n in row.blocked_by]],
            ["Registration", self._registration(row)],
        ]
        if record is not None:
            verdict = f", verdict {record.verdict}" if record.verdict else ""
            sections.append(
                ["Step record", f"`docs/plan/steps/{record.name}`: {record.state}{verdict}"]
            )
        return {
            "title": f"Row {row.number}: {row.step}",
            "tag": row.label,
            "sections": sections,
            "source": str(PLAN),
        }


def _code(text: str) -> str:
    """Escape *text* for HTML and show each span between backquotes as code."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(text))


class MindMapPage:
    """The HTML page of a ``MindMap``: the goal and gist above, the map and a side panel."""

    def __init__(self, mind_map: MindMap) -> None:
        self.map = mind_map

    def _node(self, box: Box) -> str:
        top = box.y + 20
        last = len(box.lines) - 1 if box.kind != "goal" else -1
        spans = "".join(
            f'<tspan x="{box.x + 12}" y="{top + 16 * i}"{SUB if i == last else ""}>'
            f"{html.escape(line)}</tspan>"
            for i, line in enumerate(box.lines)
        )
        state = re.sub(r"[^a-z]", "", box.state.lower())
        return (
            f'<g class="node {box.kind} s-{state}" data-id="{box.id}" tabindex="0" '
            f'role="button" aria-label="{html.escape(" ".join(box.lines))}">'
            f'<rect x="{box.x}" y="{box.y}" width="{box.w}" height="{box.h}" rx="9"/>'
            f"<text>{spans}</text></g>"
        )

    def _edges(self) -> str:
        where = {box.id: box for box in self.map.boxes}
        paths = []
        for box in self.map.boxes:
            source = where.get(box.parent)
            if source is None:
                continue
            x1, y1 = source.x + source.w, source.y + source.h // 2
            x2, y2 = box.x, box.y + box.h // 2
            mid = (x1 + x2) // 2
            paths.append(f'<path class="edge" d="M{x1},{y1} C{mid},{y1} {mid},{y2} {x2},{y2}"/>')
        return "".join(paths)

    def _summary(self) -> str:
        plan = self.map.overview
        counts = ", ".join(f"{n} {status}" for status, n in plan.counts().items() if n)
        state = (
            f"The plan is approved by {plan.approved_by}."
            if plan.approved
            else f"The plan is not approved: its status line reads '{plan.status}'."
        )
        return (
            f"{state} It has {len(plan.rows)} rows in {len(plan.parts)} parts "
            f"({counts}), and every row is on the map."
        )

    def _waiting(self) -> str:
        plan = self.map.overview
        items = [
            f'<li>{html.escape(d.text)} <span class="muted">(blocks: {html.escape(d.blocks)}; '
            f"needed by: {html.escape(d.needed_by)})</span></li>"
            for d in plan.decisions
            if d.open
        ]
        items[:0] = [f"<li>{_code(item)}</li>" for item in plan.waiting_records()]
        if plan.proposed:
            items.append(
                f"<li>{len(plan.proposed)} proposed change(s) to the plan wait under "
                "<code>Proposed steps</code> in <code>docs/plan/PLAN.md</code>; a planning "
                "session takes them up with you.</li>"
            )
        if not plan.approved:
            items.insert(
                0,
                "<li>Approve the plan: change its <code>Status</code> line in "
                "<code>docs/plan/PLAN.md</code> to <code>approved</code>, with your name and the "
                "date. A comment here does not approve it.</li>",
            )
        if not items:
            return '<p class="muted">Nothing in the plan is waiting on you.</p>'
        return f"<ul>{''.join(items)}</ul>"

    def render(self) -> str:
        """Return the page as one HTML document."""
        panels = {box.id: box.panel for box in self.map.boxes}
        data = json.dumps(panels).replace("<", "\\u003c")
        svg = (
            f'<svg viewBox="0 0 {self.map.width} {self.map.height}" width="{self.map.width}" '
            f'height="{self.map.height}" role="img" aria-label="Mind map of the plan">'
            f"{self._edges()}{''.join(self._node(b) for b in self.map.boxes)}</svg>"
        )
        values = {
            "GOAL": html.escape(self.map.overview.goal),
            "SUMMARY": html.escape(self._summary()),
            "WAITING": self._waiting(),
            "SVG": svg,
            "DATA": data,
        }
        return PLACEHOLDER.sub(lambda m: values[m.group(1)], PAGE.read_text(encoding="utf-8"))


def main() -> int:
    """Run the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build", help="write the page").add_argument("--out", type=Path, default=OUT)
    sub.add_parser("check", help="list why a row cannot be shown")
    args = parser.parse_args()
    shown: Path = getattr(args, "out", OUT)
    out = shown if shown.is_absolute() else args.root / shown
    try:
        mind_map = MindMap(PlanOverview(args.root))
        page = MindMapPage(mind_map).render() if args.command == "build" else ""
    except Exception as exc:
        reasons = (
            str(exc).splitlines()
            if isinstance(exc, PlanMapError)
            else [f"The tool failed on this plan ({type(exc).__name__}: {exc})."]
        )
        for line in reasons:
            print(f"FAIL {line}", file=sys.stderr)
        if args.command == "build" and out.is_file():
            out.unlink()
            print(f"Deleted the earlier {shown}, which no longer shows the plan.", file=sys.stderr)
        print("The plan map was not written. Fix the plan, then build again.", file=sys.stderr)
        return 1
    rows = len(mind_map.overview.rows)
    parts = len(mind_map.overview.parts)
    if args.command == "check":
        print(f"The plan map can show all {rows} rows in {parts} parts.")
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"Wrote {shown} with {rows} rows in {parts} parts; every row is on the map.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
