#!/usr/bin/env python3
"""The plan at a glance: the end goal, its parts and the rows of each part as a mind map.

The page is ``docs/notebook/plan.html``, the subpage of the research map. It is built from
the end goal in ``CLAUDE.md`` and from five parts of ``docs/plan/PLAN.md``: the
``At a glance`` section, which holds a TL;DR and one plain line for each row, the
``Overview`` table, which names the parts of the goal and the rows that serve each part,
the ``Steps`` table, the ``Open decisions`` table and the status line. Every word on a node
and at the top of a panel comes from ``At a glance``; the technical details of a row are
folded at the bottom of its panel. A row's colour comes
from its step record when there is one. Clicking a node shows its gist, and a comment on the
published page reaches the next session (``/notebook``). The page is never edited by hand.

The user reads this map before approving the plan, often instead of reading the plan. A map
that leaves out a row, or shows it as more advanced than the plan says, is worse than no map.
So the tool writes no page, and deletes an earlier one, when the tool itself fails and when
any row cannot be shown as the plan states it: a table line that is not a well-formed row, a
row number that is not a whole number or appears twice, a status that is not one of the
four, a ``Blocked by`` cell that names a row the plan does not have, a row that is in no
part or in two, a part that names a row the plan does not have, a row with more than one
step record, a step record whose file name states no row, a verdict in a record whose
registration nobody approved, and a row with no plain line in ``At a glance``. Plain text
that holds code, a file path or an error of ``tools/unslop.py`` is refused too, because the
user reads it instead of the plan.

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
from plan_steps import (
    PLAN,
    STATUSES,
    WIDEST_RANGE,
    StepRow,
    StepsTable,
    Table,
    joined,
    row_numbers,
    section,
)
from step_record import OUTLINE, StepRecords, plan_approved
from unslop import Checker

OUT = Path("docs/notebook/plan.html")
PAGE = Path(__file__).resolve().with_name("plan_map_page.html")
OPEN_ANSWER = re.compile(
    r"^(?:[-—\u2013?]*|unanswered|unknown|n/a|not-verified|(?:open|undecided|not decided|tbd|"
    r"tbc|todo|pending|awaiting|waiting|ask|none yet|no answer|not yet|to be decided|"
    r"to be confirmed|[-—\u2013]+ *\()\b.*)$"
)
TEMPLATE_PART = "A broken commit fails CI, and one unit runs from input to ledger row"
TEMPLATE_GLANCE = "Make the automatic checks catch a broken change"
GLANCE_COLUMNS = ("row", "in plain words", "why it is needed", "how it helps", "needed or optional")
# The gist runs to the end of its paragraph: a blank line, a table, a heading or a comment.
TLDR = re.compile(
    r"^\s*(?:\*\*)?TL;DR[.:]?(?:\*\*)?[ \t]*(.+(?:\n(?![ \t]*(?:\||#|<!--))[ \t]*\S.*)*)",
    re.MULTILINE | re.IGNORECASE,
)
CODE_OR_PATH = re.compile(
    r"`|(?<![\w])[\w.-]+/[\w./-]+|\b[\w-]+\.(?:py|md|json|jsonl|toml|ya?ml|csv|html|sh)\b"
)
PLACEHOLDER = re.compile(r"@@(GOAL|TLDR|SUMMARY|WAITING|SVG|DATA)@@")
GOAL_W, PART_W, ROW_W, GAP, PAD = 220, 200, 340, 48, 20
ROW_H, ROW_GAP, PART_GAP, PART_H = 62, 8, 22, 58
SUB = ' class="sub"'


class PlanMapError(Exception):
    """The plan cannot be drawn without leaving out or changing a row."""


def _is_open(answer: str) -> bool:
    """Return whether an Answer cell still waits for the user: empty, a dash or a placeholder."""
    return bool(OPEN_ANSWER.match(answer.strip().strip("`*_~ .()[]").lower()))


def _plain(text: str) -> str:
    """Remove HTML comments and join the lines of the first paragraph."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).strip()
    return " ".join(text.split("\n\n", 1)[0].split()) if text else ""


@dataclass
class Part:
    """One part of the end goal and the rows that serve it, from the Overview table."""

    index: int
    name: str
    settles: str
    rows: list[int] = field(default_factory=list)


@dataclass
class Glance:
    """The plain line of one row: what it does, why, how it helps, and whether it is needed."""

    plain: str
    why: str
    helps: str
    optional: bool

    def title(self) -> str:
        """Return the node title, which starts with "Optional:" for an optional row."""
        return f"Optional: {self.plain}" if self.optional else self.plain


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
        self.goal_test = _plain((section(self.text, "End goal and its test") or ("", 0))[0])
        self.status, self.approved_by = self._status()
        self.approved = plan_approved(root)
        self.part_of: dict[int, str] = {}
        self.steps = StepsTable(self.text)
        self.rows = self._rows()
        self.tldr = ""
        self.glance = self._glance()
        self.parts = self._parts()
        self.decisions = self._decisions()
        self.proposed = self._proposed()
        self._attach_records()
        if self.problems and TEMPLATE_GLANCE in self.text:
            self.problems.append(
                f"{PLAN} '## At a glance' still holds the template's example lines. A planning "
                "session (/plan-project) writes the TL;DR and a plain line for each row."
            )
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
        found = section(self.text, title)
        if found is None:
            if required and self.text:
                self.problems.append(
                    f"{PLAN} has no '## {title}' section, so the map cannot be drawn. "
                    "/plan-project writes it."
                )
            return None
        return Table.read(title, found[0], found[1], self.problems)

    def _rows(self) -> dict[int, StepRow]:
        self.problems.extend(self.steps.problems)
        return self.steps.rows

    def _plain_text(self, where: str, label: str, text: str) -> None:
        """Add a problem when reader text holds code, a file path or an unslop error."""
        if CODE_OR_PATH.search(text):
            self.problems.append(
                f"{where}: the {label} holds code or a file path ('{text[:60]}'). The map is "
                "read instead of the plan, so say what the step does in plain words."
            )
        for finding in Checker().check(text):
            if finding.severity == "error":
                self.problems.append(
                    f"{where}: the {label} has {finding.rule} ('{finding.excerpt}'); "
                    "tools/unslop.py check lists the rules."
                )

    def _glance(self) -> dict[int, Glance]:
        """Read the TL;DR and the plain line of each row from '## At a glance'."""
        found = section(self.text, "At a glance")
        if found is None:
            if self.text:
                self.problems.append(
                    f"{PLAN} has no '## At a glance' section, so the map has no plain words to "
                    "show. /plan-project writes a TL;DR and one plain line for each row."
                )
            return {}
        tldr = TLDR.search(found[0])
        self.tldr = " ".join(tldr.group(1).split()) if tldr else ""
        if not self.tldr:
            self.problems.append(
                f"{PLAN} '## At a glance' has no line that starts with 'TL;DR', so the page "
                "cannot open with the gist of the plan."
            )
        else:
            self._plain_text(f"{PLAN} '## At a glance'", "TL;DR", self.tldr)
        table = Table.read("At a glance", found[0], found[1], self.problems)
        at = {name: table.column(name, self.problems) for name in GLANCE_COLUMNS}
        if -1 in at.values():
            return {}
        lines: dict[int, Glance] = {}
        for line, cells in table.rows:
            where = f"{PLAN} line {line}"
            number_cell, plain, why, helps, needed = (cells[at[n]] for n in GLANCE_COLUMNS)
            numbers = row_numbers(number_cell.strip("`* "))
            if numbers is None or len(numbers) != 1:
                self.problems.append(
                    f"{where}: an At a glance line needs one row number; it has '{number_cell}'."
                )
                continue
            number = numbers[0]
            if number not in self.rows:
                self.problems.append(
                    f"{where}: At a glance has a line for row {number}, which Steps does not have."
                )
                continue
            if number in lines:
                self.problems.append(f"{where}: At a glance has two lines for row {number}.")
                continue
            kind = needed.strip("*_ ").lower()
            if kind not in ("needed", "optional"):
                self.problems.append(
                    f"{where}: row {number} must be 'needed' or 'optional'; it has '{needed}'."
                )
                continue
            texts = {"in plain words": plain, "why it is needed": why, "how it helps": helps}
            missing = [label for label, text in texts.items() if not text]
            if missing:
                self.problems.append(
                    f"{where}: the At a glance line of row {number} leaves "
                    f"{', '.join(repr(m) for m in missing)} empty."
                )
                continue
            for label, text in texts.items():
                self._plain_text(where, f"'{label}' of row {number}", text)
            lines[number] = Glance(plain, why, helps, kind == "optional")
        for number in sorted(set(self.rows) - set(lines)):
            self.problems.append(
                f"{PLAN}: row {number} has no line in '## At a glance', so its node would have "
                "no plain words. A planning session writes one."
            )
        return lines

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
            numbers = row_numbers(listed.strip("`* "))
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
                    self.part_of[number] = name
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
        found = section(self.text, "Proposed steps")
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
        self.problems.extend(self.steps.attach(records))

    def waiting_records(self) -> list[str]:
        """Return a sentence for each step record that waits on a person, in row order."""
        items = []
        for number in sorted(self.rows):
            record = self.rows[number].record
            if record is None or self.rows[number].status == "dropped":
                continue
            path = f"`docs/plan/steps/{record.name}`"
            plain = self.glance.get(number)
            name = f"Step {number} ({plain.title()})" if plain else f"Row {number}"
            if record.state == "draft":
                items.append(
                    f"{name}: approve what it expects before the work starts, in {path}, with "
                    f"`python3 tools/step_record.py approve {number}`."
                )
            elif record.state == "awaiting acceptance" and record.verdict == "confirmed":
                items.append(
                    f"{name}: its result confirmed the expectation. Read {path}, then "
                    f"accept it with `python3 tools/step_record.py accept {number}`."
                )
            elif record.state == "awaiting acceptance":
                items.append(
                    f"{name}: its verdict is {record.verdict}, so the next step waits "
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
                        [
                            *_wrap(plan.glance[number].title(), 54, 2),
                            f"Step {number} · {row.label}",
                        ],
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
        text = f"{statuses.count('closed')} of {len(statuses)} steps closed"
        return text + (f", {dropped} dropped" if dropped else "")

    def _title(self, number: int) -> str:
        """Return "Step n: <plain title>" for a row."""
        return f"Step {number}: {self.overview.glance[number].title()}"

    def _goal_panel(self) -> dict[str, Any]:
        plan = self.overview
        goal_test = plan.goal_test or "not-verified"
        if plan.status.startswith(OUTLINE):
            goal_test = "This is worked out after you confirm the path."
        return {
            "title": "End goal",
            "tag": f"plan {plan.status}",
            "sections": [
                ["TL;DR", plan.tldr],
                ["End goal", plan.goal],
                ["How the plan tests it", goal_test],
                ["Parts", [f"{p.name}: {p.settles}" for p in plan.parts]],
                [
                    "Decisions taken",
                    [f"{d.text}: {d.answer}" for d in plan.decisions if not d.open],
                ],
            ],
            "details": [["Approved by", plan.approved_by], ["Source", "`CLAUDE.md`"]],
        }

    def _part_panel(self, part: Part) -> dict[str, Any]:
        rows = self.overview.rows
        return {
            "title": part.name,
            "tag": f"part {part.index} of {len(self.overview.parts)} · {self._progress(part)}",
            "sections": [
                ["What it settles", part.settles or "not stated"],
                ["Steps", [f"{self._title(n)} ({rows[n].status})" for n in sorted(part.rows)]],
            ],
            "details": [["Source", f"`{PLAN}`, Overview"]],
        }

    def _registration(self, row: StepRow) -> str:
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

    def _row_panel(self, row: StepRow) -> dict[str, Any]:
        rows = self.overview.rows
        glance = self.overview.glance[row.number]
        record = row.record
        locked = joined(record.part("Expected outcome")) if record is not None else ""
        if record is not None and locked:
            expected = f"{locked} (as locked in `docs/plan/steps/{record.name}`)"
        else:
            expected = row.expected or (
                "Not stated yet; /register-step writes it, and a person approves it, when the "
                "work starts."
            )
        details: list[list[Any]] = [
            ["The plan row", row.step],
            ["Done when", row.done_when],
            ["Expected outcome", expected],
            ["Budget", row.budget or "not stated"],
            ["Tier", row.tier],
            ["Registration", self._registration(row)],
        ]
        if record is not None:
            verdict = f", verdict {record.verdict}" if record.verdict else ""
            details.append(
                ["Step record", f"`docs/plan/steps/{record.name}`: {record.state}{verdict}"]
            )
        details.append(["Source", f"`{PLAN}`, row {row.number}"])
        return {
            "title": self._title(row.number),
            "tag": row.label,
            "sections": [
                ["What it does", glance.plain],
                ["Why it is needed", glance.why],
                ["How it helps the goal", glance.helps],
                ["Part", self.overview.part_of.get(row.number, "")],
                ["Waits for", [f"{self._title(n)} ({rows[n].status})" for n in row.blocked_by]],
            ],
            "details": details,
        }


def _code(text: str) -> str:
    """Escape *text* for HTML, and show spans between backquotes or double stars as marked."""
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(text))
    return re.sub(r"\*\*([^*<>]+)\*\*", r"<strong>\1</strong>", text)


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
        state = f"The plan is not approved: its status line reads '{plan.status}'."
        if plan.approved:
            state = f"The plan is approved by {plan.approved_by}."
        elif plan.status.startswith(OUTLINE):
            state = "This is an outline of the path, and its steps are not worked out yet."
        return (
            f"{state} It has {len(plan.rows)} steps in {len(plan.parts)} parts "
            f"({counts}), and every step is on the map."
        )

    def _waiting(self) -> str:
        plan = self.map.overview
        items = [
            f'<li>{_code(d.text)} <span class="muted">(blocks: {html.escape(d.blocks)}; '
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
        if plan.status.startswith(OUTLINE):
            items.insert(
                0,
                "<li>Is this your path to the end goal? Tell the agent what to change, or comment "
                "on a step here. The steps are worked out after you confirm the path, and you "
                "approve the plan after that.</li>",
            )
        elif not plan.approved:
            items.insert(
                0,
                "<li>Approve the plan: choose it when the agent asks you in the session, or run "
                "<code>python3 tools/step_record.py approve plan --by "
                '"&lt;your name&gt;"</code>. A comment here does not approve it.</li>',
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
            "TLDR": html.escape(self.map.overview.tldr),
            "SUMMARY": html.escape(self._summary()),
            "WAITING": self._waiting(),
            "SVG": svg,
            "DATA": data,
        }
        return PLACEHOLDER.sub(lambda m: values[m.group(1)], PAGE.read_text(encoding="utf-8"))


def main() -> int:
    """Run the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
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
