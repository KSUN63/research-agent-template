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
that holds code or a file path is refused too, because the user reads it instead of the
plan. An error of ``tools/unslop.py`` in plain text is printed as a note and the page is
still written, because that check is a writing guideline and clear text is what counts.

The plan is approved only as ``tools/step_record.py`` reads it, and a verdict colours a row
only after a person has accepted its record; until then the row is marked as waiting, and
"Waiting on you" lists it.

Standard library only. The page is one self-contained HTML file with no external script.

Usage
-----
``python3 tools/plan_map.py build [--out docs/notebook/plan.html]``
    Write the page, or list every reason why it cannot be written and exit 1. Notes on the
    wording are printed with ``NOTE`` and never stop the build.
``python3 tools/plan_map.py check``
    List the same reasons and notes without writing anything; exit 1 when there is a
    reason.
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
    end_goal,
    joined,
    row_numbers,
    section,
)
from step_record import OUTLINE, StepRecords, plan_approved, undeclared_tests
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
PLACEHOLDER = re.compile(r"@@(GOAL|TLDR|SUMMARY|WAITING|FOLDNOTE|SVG|DATA)@@")
GOAL_W, PART_W, ROW_W, GAP, PAD, CORNER = 220, 250, 340, 56, 20, 8
ROW_H, ROW_GAP, PART_GAP, PART_H, BAR_Y = 62, 10, 18, 88, 60
# A plan of more rows than this starts with the rows of every part folded.
FOLD_ABOVE = 12
# The page lays the tree out again with these numbers when a part is folded or unfolded.
GEOMETRY = {
    "pad": PAD,
    "gap": GAP,
    "goalW": GOAL_W,
    "partW": PART_W,
    "partH": PART_H,
    "partGap": PART_GAP,
    "rowW": ROW_W,
    "rowH": ROW_H,
    "rowGap": ROW_GAP,
    "corner": CORNER,
}
# The groups that the bar of a part counts, in the order of the bar, with their color.
# Every state of ``StepRow.state`` is in exactly one group.
GROUPS = (
    ("finished", ("closed", "confirmed"), "ok"),
    ("dead end", ("dead end",), "dead"),
    ("contradicted", ("contradicted",), "bad"),
    ("undecided", ("undecided",), "mid"),
    ("waiting for you", ("awaiting",), "await"),
    ("in progress", ("in progress",), "work"),
    ("open", ("open",), "open"),
    ("dropped", ("dropped",), "drop"),
)
SUB = ' class="sub"'
BOLD = ' class="b"'


class PlanMapError(Exception):
    """The plan cannot be drawn without leaving out or changing a row."""


def _is_open(answer: str) -> bool:
    """Return whether an Answer cell still waits for the user: empty, a dash or a placeholder."""
    return bool(OPEN_ANSWER.match(answer.strip().strip("`*_~ .()[]").lower()))


def _goal_note(reaches: str) -> str:
    """Return what the analysis says about the end goal, for the list of what waits."""
    if reaches == "no":
        return " Its analysis says the step no longer leads to the end goal: a dead end."
    if reaches == "yes":
        return ""
    return " Its analysis does not yet say whether the step still leads to the end goal."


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
    in ``problems``, so that one run names them all. Advice on the wording of the plain text
    is kept in ``notes``, which never stop the map from being drawn.
    """

    def __init__(self, root: Path) -> None:
        self.root = root
        self.problems: list[str] = []
        self.notes: list[str] = []
        self.text = self._read(root / PLAN)
        self.goal = self._goal()
        self.goal_test = _plain((section(self.text, "End goal and its test") or ("", 0))[0])
        self.status, self.approved_by = self._status()
        self.approved = plan_approved(root)
        self.part_of: dict[int, str] = {}
        self.steps = StepsTable(self.text, goal=self.goal)
        self.rows = self._rows()
        self.restarted_as = self._restarts()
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
        goal = end_goal(self.root)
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

    def _restarts(self) -> dict[int, list[int]]:
        """Return, for each restarted row, the rows that restart it, and refuse a bad link.

        A row restarts an earlier one when its step opens with "Restarts row <n>". Only a step
        that finished or was dropped can be restarted, because an open step is changed by a
        planning session instead.
        """
        restarted: dict[int, list[int]] = {}
        for number, row in sorted(self.rows.items()):
            old = row.restarts
            if old is None:
                continue
            where = f"{PLAN} row {number}"
            if old == number:
                self.problems.append(f"{where} restarts itself.")
            elif old not in self.rows:
                self.problems.append(f"{where} restarts row {old}, which Steps does not have.")
            elif self.rows[old].status not in ("closed", "dropped"):
                self.problems.append(
                    f"{where} restarts row {old}, which is {self.rows[old].status}. A row "
                    "restarts only a step that finished or was dropped; a planning session "
                    "changes an unfinished step instead."
                )
            else:
                restarted.setdefault(old, []).append(number)
        return restarted

    def _plain_text(self, where: str, label: str, text: str) -> None:
        """Refuse reader text that holds code or a file path, and note an unslop error.

        The unslop finding is advice: a clear line may keep it.
        """
        if CODE_OR_PATH.search(text):
            self.problems.append(
                f"{where}: the {label} holds code or a file path ('{text[:60]}'). The map is "
                "read instead of the plan, so say what the step does in plain words."
            )
        for finding in Checker().check(text):
            if finding.severity == "error":
                self.notes.append(
                    f"{where}: the {label} may have {finding.rule} ('{finding.excerpt}'). "
                    "Reword it if that makes it clearer; tools/unslop.py check explains the rule."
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
                    + _goal_note(record.reaches_goal)
                )
            elif record.state == "awaiting acceptance":
                items.append(
                    f"{name}: its verdict is {record.verdict}, so {self._held_up(number)} "
                    f"until you have read {path}." + _goal_note(record.reaches_goal)
                )
        return items

    def _held_up(self, number: int) -> str:
        """Return which steps a result that waits to be read holds up (5.8).

        In a plan with a Touches column, only the rows that list it under Blocked by wait.
        """
        if not self.steps.touches_column:
            return "the next step waits"
        rows = self.steps.waiting_on(number)
        if not rows:
            return "no step waits for it, and the others go on"
        if len(rows) == 1:
            return f"step {rows[0]} waits for it"
        return "steps " + ", ".join(str(n) for n in rows) + " wait for it"

    def cut_off(self) -> list[str]:
        """Return a sentence for each unfinished row that waits for a dead-end row."""
        items = []
        for number in sorted(self.rows):
            row = self.rows[number]
            if row.status in ("closed", "dropped"):
                continue
            for dead in row.blocked_by:
                if self.rows[dead].state != "dead end":
                    continue
                again = self.restarted_as.get(dead)
                if again:
                    items.append(
                        f"Step {number} waits for step {dead}, a dead end that step {again[-1]} "
                        f"restarts. A planning session points step {number} at step "
                        f"{again[-1]}, or drops it."
                    )
                else:
                    items.append(
                        f"Step {number} waits for step {dead}, which is a dead end. A planning "
                        f"session decides whether to restart step {dead}, reach step "
                        f"{number} another way, or drop it."
                    )
        return items

    def not_reevaluated(self) -> list[int]:
        """Return the rows whose closed record does not say whether they reach the end goal."""
        return [
            n
            for n, row in sorted(self.rows.items())
            if row.status != "dropped"
            and row.record is not None
            and row.record.state == "closed"
            and not row.record.reaches_goal
        ]

    def counts(self) -> dict[str, int]:
        """Return the number of rows in each status, in the order of ``STATUSES``."""
        found = {status: 0 for status in STATUSES}
        for row in self.rows.values():
            found[row.status] = found.get(row.status, 0) + 1
        return found


@dataclass
class Box:
    """A node of the tree, where it is drawn when every part is unfolded, and its panel."""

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


def _elbow(x1: float, y1: float, x2: float, y2: float) -> str:
    """Return a connector that leaves a parent to the right and turns once to reach a child.

    ``plan_map_page.html`` draws the same path again after a part is folded or unfolded.
    """
    turn = x1 + (x2 - x1) / 2
    if abs(y2 - y1) < 2 * CORNER:
        return f"M{x1:g},{y1:g} H{turn:g} V{y2:g} H{x2:g}"
    s = 1 if y2 > y1 else -1
    return (
        f"M{x1:g},{y1:g} H{turn - CORNER:g} Q{turn:g},{y1:g} {turn:g},{y1 + s * CORNER:g} "
        f"V{y2 - s * CORNER:g} Q{turn:g},{y2:g} {turn + CORNER:g},{y2:g} H{x2:g}"
    )


class MindMap:
    """The tree of a ``PlanOverview``: the goal, its parts, and the rows of each part.

    Every row has a node, also when its part starts folded, and the count below is the check.
    A plan of more than ``FOLD_ABOVE`` rows starts with every part folded, so the overview
    reads at a glance; a click on a part shows its rows.
    """

    def __init__(self, overview: PlanOverview) -> None:
        if overview.problems:
            raise PlanMapError("\n".join(overview.problems))
        self.overview = overview
        self.boxes: list[Box] = []
        self.folded = len(overview.rows) > FOLD_ABOVE
        self._layout()
        shown = sum(1 for box in self.boxes if box.kind == "row")
        if shown != len(overview.rows):
            raise PlanMapError(f"The map shows {shown} of the plan's {len(overview.rows)} rows.")
        for part in overview.parts:
            if sum(self.tally(part).values()) != len(part.rows):
                raise PlanMapError(f"The counts of the part '{part.name}' leave out a row.")

    def _layout(self) -> None:
        """Place every node as if every part were unfolded; the page folds them."""
        plan = self.overview
        part_x = PAD + GOAL_W + GAP
        row_x = part_x + PART_W + GAP
        y = PAD
        for part in plan.parts:
            stack = len(part.rows) * (ROW_H + ROW_GAP) - ROW_GAP
            block = max(stack, PART_H)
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
            row_y = y + max(0, (block - stack) // 2)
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

    def tally(self, part: Part) -> dict[str, int]:
        """Return how many rows of *part* are in each group of ``GROUPS``, in that order."""
        found = {name: 0 for name, _, _ in GROUPS}
        for number in part.rows:
            state = self.overview.rows[number].state
            group = next((name for name, states, _ in GROUPS if state in states), None)
            if group is None:
                raise PlanMapError(f"Row {number} has the state '{state}', which no count holds.")
            found[group] += 1
        return found

    def tally_text(self, part: Part) -> str:
        """Return the counts of *part* as words, such as "3 finished, 1 dead end, 2 open"."""
        return ", ".join(
            f"{n} {name}s" if name == "dead end" and n > 1 else f"{n} {name}"
            for name, n in self.tally(part).items()
            if n
        )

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
                ["Steps by state", self.tally_text(part)],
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

    def _reaches_goal(self, row: StepRow) -> str:
        """Return whether the row's branch still leads to the end goal, as its record says."""
        record = row.record
        finished = ("closed", "awaiting acceptance")
        if record is None or row.status == "dropped" or record.state not in finished:
            return ""
        said = {
            "yes": "Yes, the analysis says this branch still leads to the end goal.",
            "no": "No. The analysis says this branch cannot reach the end goal, so it is a "
            "dead end. A planning session can restart it if the scope changes.",
        }.get(record.reaches_goal, "Not re-evaluated: the record does not say yet.")
        if record.reaches_goal and record.reaches_goal_reason:
            said += f" The record says: {record.reaches_goal_reason}"
        if record.state == "awaiting acceptance" and record.reaches_goal:
            said += " You have not accepted the analysis yet."
        return said

    def _touches(self, row: StepRow) -> str:
        """Return the folders that a row changes, as its Touches cell states them."""
        if row.touches is None:
            return "not stated, so this step runs alone"
        return ", ".join(f"`{folder or '.'}`" for folder in row.touches) or "no folder"

    def _importance(self, row: StepRow) -> list[Any]:
        """Return the importance of a row, or its tier in a plan that still states tiers."""
        if row.tier and not self.overview.steps.importance_column:
            return ["Tier", row.tier]
        return ["Importance", row.importance_label]

    def _tickets(self, row: StepRow) -> list[str]:
        """Return one line for each ticket of a row that is broken down (sequencing.md 5.12).

        A finished handoff note is the tracked sign that a ticket ended. The notes arrive in
        the main version with the branch of the row, so the line names what this checkout holds.
        """
        inside = self.overview.steps.breakdown.of(row.number)
        if not inside:
            return []
        from tickets import HANDOFFS, handoff_gaps

        lines = []
        for ticket in inside:
            notes = sorted(
                (self.overview.root / HANDOFFS).glob(f"{row.number:02d}.{ticket.part}-*")
            )
            ended = [note.name for note in notes if not handoff_gaps(note)]
            state = (
                f"ended, with its handoff note `{HANDOFFS}/{ended[0]}`"
                if ended
                else "no finished handoff note in this checkout"
            )
            waits = f" Waits for {', '.join(ticket.wait_ids)}." if ticket.waits else ""
            waits += f" Used by {ticket.users}." if ticket.users else ""
            waits += f" Without it: {ticket.lost.rstrip('.')}." if ticket.lost else ""
            lines.append(
                f"{ticket.id}: {ticket.step}. Done when: {ticket.done_when}. "
                f"{ticket.importance_label.capitalize()}. Changes {self._touches(ticket)}."
                f"{waits} State: {state}."
            )
        return lines

    def _row_panel(self, row: StepRow) -> dict[str, Any]:
        plan = self.overview
        rows = plan.rows
        glance = plan.glance[row.number]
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
            ["Kind", row.kind or "not stated"],
            self._importance(row),
            ["Registration", self._registration(row)],
        ]
        if self.overview.steps.touches_column:
            details.insert(5, ["Touches", self._touches(row)])
        if tickets := self._tickets(row):
            details.append(["Tickets", tickets])
        if record is not None:
            verdict = f", verdict {record.verdict}" if record.verdict else ""
            details.append(
                ["Step record", f"`docs/plan/steps/{record.name}`: {record.state}{verdict}"]
            )
        details.append(["Source", f"`{PLAN}`, row {row.number}"])
        restarts = [row.restarts] if row.restarts is not None else []
        return {
            "title": self._title(row.number),
            "tag": row.label,
            "sections": [
                ["What it does", glance.plain],
                ["Why it is needed", glance.why],
                ["How it helps the goal", glance.helps],
                ["Reaches the end goal", self._reaches_goal(row)],
                ["Part", plan.part_of.get(row.number, "")],
                ["Waits for", [f"{self._title(n)} ({rows[n].status})" for n in row.blocked_by]],
                ["Restarts", [f"{self._title(n)} ({rows[n].state})" for n in restarts]],
                [
                    "Restarted as",
                    [
                        f"{self._title(n)} ({rows[n].status})"
                        for n in plan.restarted_as.get(row.number, [])
                    ],
                ],
            ],
            "details": details,
        }


def _code(text: str) -> str:
    """Escape *text* for HTML, and show spans between backquotes or double stars as marked."""
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(text))
    return re.sub(r"\*\*([^*<>]+)\*\*", r"<strong>\1</strong>", text)


class MindMapPage:
    """The HTML page of a ``MindMap``: the goal and gist above, the tree and a side panel."""

    def __init__(self, mind_map: MindMap) -> None:
        self.map = mind_map

    def _text(self, box: Box, bold: int = 0) -> str:
        """Return the lines of *box* as one text element; the last line is the quiet one."""
        last = len(box.lines) - 1 if box.kind != "goal" else -1
        spans = "".join(
            f'<tspan x="12" y="{20 + 16 * i}"'
            f"{SUB if i == last else (BOLD if i < bold else '')}>{html.escape(line)}</tspan>"
            for i, line in enumerate(box.lines)
        )
        return f"<text>{spans}</text>"

    def _bar(self, part: Part) -> str:
        """Return the bar of a part: one colored piece for each group, with its count."""
        width = PART_W - 24
        total = max(len(part.rows), 1)
        x = 12.0
        pieces = [f'<rect class="track" x="12" y="{BAR_Y}" width="{width}" height="16" rx="4"/>']
        color = {name: css for name, _, css in GROUPS}
        for name, n in self.map.tally(part).items():
            css = color[name]
            if not n:
                continue
            w = width * n / total
            pieces.append(
                f'<g class="piece"><rect class="c-{css}" x="{x:.1f}" y="{BAR_Y}" '
                f'width="{w:.1f}" height="16"><title>{n} {name}</title></rect>'
            )
            if w >= 16:
                pieces.append(
                    f'<text class="count" x="{x + w / 2:.1f}" y="{BAR_Y + 12}">{n}</text>'
                )
            pieces.append("</g>")
            x += w
        return "".join(pieces)

    def _node(self, box: Box) -> str:
        state = re.sub(r"[^a-z]", "", box.state.lower())
        label = " ".join(box.lines)
        extra = ""
        inner = f'<rect class="box" width="{box.w}" height="{box.h}" rx="9"/>'
        if box.kind == "part":
            part = self.map.overview.parts[int(box.id.split("-")[1]) - 1]
            label = f"{label}. {len(part.rows)} steps: {self.map.tally_text(part)}"
            extra = f' data-part="{box.id}" aria-expanded="true"'
            inner += (
                f'<g class="badge"><rect x="{box.w - 52}" y="9" width="40" height="22" rx="11"/>'
                f'<text x="{box.w - 32}" y="25"><tspan class="n">{len(part.rows)}</tspan>'
                f'<tspan class="fold"> ▾</tspan></text><title>{len(part.rows)} steps</title></g>'
                f"{self._text(box, bold=len(box.lines) - 1)}{self._bar(part)}"
            )
        else:
            if box.kind == "row":
                extra = f' data-part="{box.parent}"'
                number = int(box.id.split("-")[1])
                again = self.map.overview.restarted_as.get(number)
                if self.map.overview.rows[number].restarts is not None or again:
                    inner += (
                        f'<text class="mark" x="{box.w - 12}" y="20">↻<title>restarted: see '
                        "the panel</title></text>"
                    )
            inner += self._text(box, bold=1 if box.kind == "goal" else 0)
            if state == "deadend":
                inner += f'<path class="stop" d="M{box.w + 5},8 V{box.h - 8}"/>'
        return (
            f'<g class="node {box.kind} s-{state}" data-id="{box.id}"{extra} tabindex="0" '
            f'role="button" aria-label="{html.escape(label)}" '
            f'transform="translate({box.x},{box.y})">{inner}</g>'
        )

    def _edges(self) -> str:
        where = {box.id: box for box in self.map.boxes}
        paths = []
        for box in self.map.boxes:
            source = where.get(box.parent)
            if source is None:
                continue
            ends = " ends" if box.state in ("dead end", "dropped") else ""
            d = _elbow(source.x + source.w, source.y + source.h / 2, box.x, box.y + box.h / 2)
            paths.append(
                f'<path class="edge{ends}" data-from="{source.id}" data-to="{box.id}" d="{d}"/>'
            )
        return f'<g class="edges">{"".join(paths)}</g>'

    def _summary(self) -> str:
        plan = self.map.overview
        counts = ", ".join(f"{n} {status}" for status, n in plan.counts().items() if n)
        state = f"The plan is not approved: its status line reads '{plan.status}'."
        if plan.approved:
            state = f"The plan is approved by {plan.approved_by}."
        elif plan.status.startswith(OUTLINE):
            state = "This is an outline of the path, and its steps are not worked out yet."
        summary = (
            f"{state} It has {len(plan.rows)} steps in {len(plan.parts)} parts "
            f"({counts}), and every step is on the map."
        )
        unsaid = plan.not_reevaluated()
        if unsaid:
            listed = ", ".join(str(n) for n in unsaid)
            summary += (
                f" {len(unsaid)} finished step(s) ({listed}) do not yet say whether they still "
                "lead to the end goal."
            )
        return summary

    def _fold_note(self) -> str:
        rows = len(self.map.overview.rows)
        if self.map.folded:
            return (
                f"The plan has {rows} steps, more than {FOLD_ABOVE}, so each part starts folded "
                "and shows its counts. Click a part to show its steps."
            )
        return "Click a part to fold its steps or show them again."

    def _waiting(self) -> str:
        plan = self.map.overview
        items = [
            f'<li>{_code(d.text)} <span class="muted">(blocks: {html.escape(d.blocks)}; '
            f"needed by: {html.escape(d.needed_by)})</span></li>"
            for d in plan.decisions
            if d.open
        ]
        items[:0] = [f"<li>{_code(item)}</li>" for item in plan.waiting_records()]
        items.extend(f"<li>{_code(item)}</li>" for item in plan.cut_off())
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
        geo = html.escape(json.dumps(GEOMETRY))
        svg = (
            f'<svg viewBox="0 0 {self.map.width} {self.map.height}" width="{self.map.width}" '
            f'height="{self.map.height}" role="img" aria-label="Tree of the plan" '
            f'data-fold="{int(self.map.folded)}" data-geo="{geo}">'
            f"{self._edges()}{''.join(self._node(b) for b in self.map.boxes)}</svg>"
        )
        values = {
            "GOAL": html.escape(self.map.overview.goal),
            "TLDR": html.escape(self.map.overview.tldr),
            "SUMMARY": html.escape(self._summary()),
            "WAITING": self._waiting(),
            "FOLDNOTE": html.escape(self._fold_note()),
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
        overview = PlanOverview(args.root)
        for note in overview.notes:
            print(f"NOTE {note}")
        held = "" if overview.approved else undeclared_tests(args.root)
        if held:
            print(f"NOTE {PLAN}: {held}. The plan cannot be approved before that.")
        mind_map = MindMap(overview)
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
