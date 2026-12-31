#!/usr/bin/env python3
"""The Steps table of the global plan, and the step record of each row, read in one way.

Three tools show the rows of ``docs/plan/PLAN.md``: ``tools/plan_map.py`` (the plan page),
``tools/notebook.py`` (the research map) and ``tools/report.py`` (the report of a run). All
three import this module, so that one plan cannot show a row on one page and leave it out of
another, or colour it differently on two pages.

The reader never stops at the first defect. It keeps, in plain words, every reason why a
line of the table cannot be read as a row and why a step record cannot be placed on a row,
and it sorts them in two. The plan page refuses on any reason, and the research map lists
every reason at the top of the page and draws no node for the row or record that it
concerns. The report refuses only on the reasons that change what it states: the number of
rows, the status of a row, or which record belongs to which row. It runs in pre-commit and
in CI, so a refusal over a cell that changes no word of the report would block every commit.

A table line inside an HTML comment or a fenced code block is not a row, because Markdown
does not show it as one.

The reader also says which rows may start (``docs/rules/sequencing.md`` 5.1). A row is
ready when every row in its ``Blocked by`` cell is settled, and two ready rows may run at the
same time when the folders in their ``Touches`` cells do not overlap. The Touches column is
optional, so a plan written before it existed still reads, and keeps one row at a time.

The Importance column states how much an error in the row would matter (``change-scope.md``
3.2). It is optional too. A cell that states nothing, and every row of a plan without the
column, is important, and only a cell that says ``marginal`` makes a row marginal.

A row may be broken down into tickets, such as 3.1 and 3.2, in the one table under
``## Tickets`` (``sequencing.md`` 5.12). ``Breakdown`` reads it. A line of that table that is
no whole ticket is named, and the row that it belongs to does not start, so no ticket is left
out in silence. A plan without the section has one ticket for each row.

An important ticket also states its chain to the end goal: what it produces, what uses that, and
what would be lost without it. ``Breakdown.path`` follows the users up to a part of the goal in the
Overview, and so to the user's words in ``CLAUDE.md``. It finds names and links. Whether a claim is
true is for the plan critic and the user to judge.

Standard library only, because the tools run under the system ``python3``.
"""

from __future__ import annotations

import hashlib
import json
import posixpath
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from step_record import DEFAULT_KIND, KINDS, StepRecord

PLAN = Path("docs/plan/PLAN.md")
GOAL_FILE = Path("CLAUDE.md")
STATUSES = ("open", "in progress", "closed", "dropped")
# A row that restarts an earlier one after the scope changed opens its Step cell this way.
RESTARTS = re.compile(r"^\s*\**Restarts row (\d+)\b", re.IGNORECASE)
COLUMNS = ("#", "step", "done when", "status", "blocked by")
MARGINAL, IMPORTANT, LOAD_BEARING = "marginal", "important", "load-bearing"
# What an Importance cell may say. Load-bearing work is important work with more process, so
# the word alone is enough; beside ``marginal`` it is a contradiction, which the row refuses.
IMPORTANCES = {
    frozenset({MARGINAL}): (MARGINAL, False),
    frozenset({IMPORTANT}): (IMPORTANT, False),
    frozenset({LOAD_BEARING}): (IMPORTANT, True),
    frozenset({IMPORTANT, LOAD_BEARING}): (IMPORTANT, True),
    frozenset({MARGINAL, LOAD_BEARING}): (MARGINAL, True),
}
# Paths of every project whose change is load-bearing (change-scope.md 3.2).
LOAD_BEARING_PATHS = (
    "docs/plan/frozen",
    "tools",
    "contracts/selftest.py",
    ".claude/hooks",
    ".claude/settings.json",
    ".github/workflows",
)
NO_BLOCKER = ("", "—", "-", "none")
WIDEST_RANGE = 500
# A Touches cell that names no folder at all, as opposed to one that is not filled in yet.
NO_FOLDER = ("none",)
# A path that does not start inside the repository: absolute, a home folder, a variable, a drive
# letter, or a parent segment that is left once the path is in its plain form.
OUTSIDE = re.compile(r"/|~|\$|[A-Za-z]:|\.\.(/|$)")
UNSTATED = ("", "—", "-", "not-verified", "todo")
# A cell of the chain that states nothing (sequencing.md 5.12).
NO_LINK = (*UNSTATED, "none", "nothing")
CELL_BREAK = re.compile(r"(?<!\\)\|")
EN_DASH = chr(0x2013)
ROW_LIST = re.compile(rf"^(\d+)(?:\s*[-{EN_DASH}]\s*(\d+))?$")
SEPARATOR = re.compile(r"\|?[\s:|-]*-[\s:|-]*\|?")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
BARE_ROW = re.compile(r"^\s*[0-9]+\s*\|.*\|")
ROW_LIKE = re.compile(r"^[\s>]*\|?\s*[0-9]+\s*(?<!\\)\|")


class Visible:
    """The text of a plan as Markdown shows it, with comments and fenced code blanked.

    Fences follow CommonMark: an opening fence is three or more backticks or tildes, the info
    string of a backtick fence holds no backtick, and a closing fence uses the same character
    and is at least as long. A ``<!--`` inside a code span is text. Each line keeps its
    place, so a line number still points at the same line of the file.

    A fence, or a comment that opens a line, that is never closed is named in ``problems``
    and hides nothing, because the tools must never read less of the file than it holds
    without saying so. A ``<!--`` inside a line that is never closed is text, as in
    CommonMark, and is not named.
    """

    def __init__(self, text: str) -> None:
        self.problems: list[str] = []
        literal: set[tuple[int, int]] = set()
        while True:
            result = self._blank(text, literal)
            if isinstance(result, str):
                self.text = result
                return
            line, column, kind = result
            literal.add((line, column))
            if kind == "fence":
                self.problems.append(
                    f"{PLAN} line {line + 1} opens a code fence that is never closed, so "
                    "Markdown shows the rest of the file as code. Close it or remove it."
                )
            elif not text.split("\n")[line][:column].strip():
                self.problems.append(
                    f"{PLAN} line {line + 1} opens an HTML comment that is never closed, so "
                    "Markdown hides the rest of the file. Close it with '-->' or remove it."
                )

    def _blank(self, text: str, literal: set[tuple[int, int]]) -> str | tuple[int, int, str]:
        """Return the blanked text, or where an unclosed fence or comment opens."""
        lines: list[str] = []
        fence: tuple[str, int, int] | None = None
        comment: tuple[int, int] | None = None
        for index, line in enumerate(text.split("\n")):
            if fence is not None:
                lines.append("")
                closing = rf" {{0,3}}{re.escape(fence[0])}{{{fence[1]},}}[ \t]*"
                if re.fullmatch(closing, line):
                    fence = None
                continue
            opener = FENCE.match(line)
            if comment is None and opener and (index, 0) not in literal:
                marks, info = opener.group(1), opener.group(2)
                if marks[0] == "~" or "`" not in info:
                    fence = (marks[0], len(marks), index)
                    lines.append("")
                    continue
            kept, comment = self._comments(line, index, comment, literal)
            lines.append(kept)
        if fence is not None:
            return fence[2], 0, "fence"
        if comment is not None:
            return comment[0], comment[1], "comment"
        return "\n".join(lines)

    @staticmethod
    def _comments(
        line: str, index: int, comment: tuple[int, int] | None, literal: set[tuple[int, int]]
    ) -> tuple[str, tuple[int, int] | None]:
        """Return *line* without its comments, and the comment that is still open after it."""
        position = 0
        if comment is not None:
            end = line.find("-->")
            if end < 0:
                return "", comment
            position = end + 3
        kept: list[str] = []
        while position < len(line):
            if line[position] == "`":
                run = len(line[position:]) - len(line[position:].lstrip("`"))
                closing = re.compile(rf"(?<!`)`{{{run}}}(?!`)").search(line, position + run)
                stop = closing.end() if closing else position + run
                kept.append(line[position:stop])
                position = stop
            elif line.startswith("<!--", position) and (index, position) not in literal:
                end = line.find("-->", position + 4)
                if end < 0:
                    return "".join(kept), (index, position)
                position = end + 3
            else:
                kept.append(line[position])
                position += 1
        return "".join(kept), None


def steps_header(names: list[str]) -> bool:
    """Return whether a table header is that of a table of steps.

    It is when ``#`` comes first and the header has the columns that make a step: a status,
    a done-condition and the rows that block it. A numbered list of risks or decisions with a
    status is not one.
    """
    plain = [name.strip("`* ").lower() for name in names]
    wanted = ("status", "done when", "blocked by")
    return (
        bool(plain) and plain[0] == "#" and all(any(n.startswith(w) for n in plain) for w in wanted)
    )


def cells(line: str) -> list[str]:
    """Split a table line into its cells; an escaped ``\\|`` stays inside its cell."""
    inner = line.strip()
    inner = inner[1:] if inner.startswith("|") else inner
    inner = inner[:-1] if inner.endswith("|") and not inner.endswith("\\|") else inner
    return [cell.strip().replace("\\|", "|") for cell in CELL_BREAK.split(inner)]


def section(text: str, title: str) -> tuple[str, int] | None:
    """Return the body of the first ``## <title>`` and the line number where it starts."""
    found = re.search(rf"^## {re.escape(title)}[ \t]*$", text, flags=re.MULTILINE)
    if not found:
        return None
    rest = text[found.end() :]
    following = re.search(r"^## ", rest, flags=re.MULTILINE)
    body = rest[: following.start()] if following else rest
    return body, text[: found.end()].count("\n") + 1


def row_numbers(cell: str) -> list[int] | None:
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


def end_goal(root: Path) -> str:
    """Return the end goal in the user's words, the quoted lines of ``CLAUDE.md``, or ``""``."""
    path = root / GOAL_FILE
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    after = text.split("## The end goal", 1)[1] if "## The end goal" in text else ""
    lines = after.split("\n## ", 1)[0].splitlines()
    return " ".join(" ".join(ln.lstrip(">").split()) for ln in lines if ln.startswith(">"))


def goal_parts(visible: str) -> dict[str, list[int]]:
    """Return the parts of the end goal in the Overview, each with the rows that serve it.

    A line that cannot be read gives no part. ``tools/plan_map.py`` names the reason.
    """
    found = section(visible, "Overview")
    if found is None:
        return {}
    table = Table.read("Overview", found[0], found[1], [])
    name, rows = table.column("part", []), table.column("rows", [])
    if name < 0 or rows < 0:
        return {}
    return {
        line[name]: row_numbers(line[rows].strip("`* ")) or []
        for _, line in table.rows
        if line[name]
    }


def joined(text: str) -> str:
    """Remove HTML comments and join every line of *text* into one."""
    return " ".join(re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).split())


def part_text(text: str, heading: str) -> str:
    """Return the whole text under ``#### <heading>`` in *text*, on one line, or ``""``."""
    found = re.search(
        rf"^#### {re.escape(heading)}[ \t]*\n(.*?)(?=^#{{2,4}} |\Z)",
        text,
        flags=re.MULTILINE | re.DOTALL | re.IGNORECASE,
    )
    return joined(found.group(1)) if found else ""


def folders(cell: str) -> tuple[str, ...] | None:
    """Return the folders that a Touches cell lists, or ``None`` when it lists none yet.

    Folders are separated by commas, semicolons or spaces, and backticks are ignored.
    ``none`` is an empty list: the row changes no folder beyond its own record and plan
    cells. An empty or ``not-verified`` cell gives ``None``, which overlaps every folder, so
    a row whose folders are not stated runs alone. ``.`` stands for the whole repository.

    Each path is put in its plain form, so ``src/../tools`` is ``tools`` and ``src/..`` is the
    whole repository. A path outside the repository keeps its leading ``..`` or ``/``.
    """
    plain = cell.replace("`", "").replace("*", "").strip()
    if plain.lower() in UNSTATED:
        return None
    if plain.lower() in NO_FOLDER:
        return ()
    found = []
    for token in re.split(r"[,;\s]+", plain):
        token = token.strip()
        if not token:
            continue
        token = posixpath.normpath(re.sub(r"[/\\]+", "/", token))
        found.append("" if token == "." else token)
    return tuple(found) if found else None


def shared_folders(first: tuple[str, ...] | None, second: tuple[str, ...] | None) -> list[str]:
    """Return the folders that two Touches cells share; an unstated cell shares everything.

    A folder overlaps another when it is the same folder or lies inside it, so ``src`` and
    ``src/model`` overlap and ``src/a`` and ``src/ab`` do not.
    """
    if first is None or second is None:
        return ["every folder, because a Touches cell is not filled in"]
    shared = []
    for one in first:
        for other in second:
            inside = (
                one == other
                or not one
                or not other
                or other.startswith(one + "/")
                or one.startswith(other + "/")
            )
            if inside:
                widest = min((one, other), key=len)
                name = widest or "the whole repository"
                if name not in shared:
                    shared.append(name)
    return shared


def importance(cell: str) -> tuple[str, bool] | None:
    """Return the importance that a cell states and whether it says load-bearing.

    An unstated cell is ``important``. ``None`` means that the cell says something else, and
    the caller names it, so that no misspelling passes as ``marginal``.
    """
    plain = cell.replace("`", "").replace("*", "").strip().lower()
    if plain in UNSTATED:
        return IMPORTANT, False
    return IMPORTANCES.get(frozenset(word for word in re.split(r"[,;\s]+", plain) if word))


@dataclass
class Table:
    """One Markdown table of a plan section, read by the names of its columns."""

    section: str
    header: list[str]
    rows: list[tuple[int, list[str]]]
    skipped: dict[int, str] = field(default_factory=dict)

    @classmethod
    def read(cls, section: str, body: str, first_line: int, problems: list[str]) -> Table:
        """Return the table of *body*, adding to *problems* each line that is not a row.

        Every line of the section that starts with ``|``, after any indentation, belongs to
        the table, whatever the blank lines, the prose or the subheadings between them, so no
        row is dropped silently. The header and separator lines of a second table in the
        section are not rows either, so they are named rather than read as steps.
        """
        lines = [
            (first_line + offset, line.strip())
            for offset, line in enumerate(body.splitlines())
            if line.strip().startswith("|")
        ]
        if len(lines) < 2 or not re.fullmatch(r"\|?[\s:|-]+\|?", lines[1][1]):
            problems.append(f"{PLAN} '## {section}' holds no table with a header row.")
            return cls(section, [], [])
        header = [cell.lower() for cell in cells(lines[0][1])]
        rows = []
        skipped: dict[int, str] = {}
        for number, line in lines[2:]:
            found = cells(line)
            if len(found) != len(header):
                skipped[number] = (
                    f"{PLAN} line {number}: a row of '{section}' has {len(found)} cells and "
                    f"its header has {len(header)}, so its cells cannot be matched to the columns."
                )
                problems.append(skipped[number])
                continue
            rows.append((number, found))
        return cls(section, header, rows, skipped)

    def column(self, name: str, problems: list[str]) -> int:
        """Return the index of the column whose header starts with *name*, or -1."""
        for index, title in enumerate(self.header):
            if title.strip("`*") == name or title.startswith(name):
                return index
        if self.header:
            problems.append(f"{PLAN} '## {self.section}' has no column '{name}'.")
        return -1


@dataclass
class StepRow:
    """One row of the Steps table, with its step record when it has one."""

    number: int
    line: int
    step: str
    done_when: str
    status: str
    blocked_by: list[int] = field(default_factory=list)
    # The Blocked by cell when it is not a list of row numbers, or "". Such a row does not
    # start, because the rows that it waits for are not known.
    unread_blockers: str = ""
    budget: str = ""
    # The Tests cell, or "" in a plan without the column.
    tests: str = ""
    # The Kind cell, or "" in a plan written before the column existed (change-scope.md 3.2).
    kind: str = ""
    # The folders that the Touches cell lists; ``None`` when the cell or the column is absent.
    touches: tuple[str, ...] | None = None
    # The Tier cell of a plan written before the Importance column existed, or "".
    tier: str = ""
    # How much an error in the row would matter, and whether the row is load-bearing.
    importance: str = IMPORTANT
    load_bearing: bool = False
    # Why the importance that the row states cannot hold, or "". Such a row does not start.
    importance_problem: str = ""
    expected: str = ""
    registered: bool = False
    record: StepRecord | None = None
    # The task that the Task cell names, or ``None`` in a plan without the column (5.8).
    task: int | None = None

    @property
    def state(self) -> str:
        """Return the class that colours the row on both pages.

        A dropped row stays dropped. A verdict colours the row only once a person has
        accepted its record, and a result that waits for acceptance has a colour of its own,
        so no page shows as settled a result that the user has not read.

        A row that the plan marks closed while its record is still in work is shown in work,
        because the plan cannot close a step whose record has not been closed.

        A closed record whose analysis, or a later amendment, says that the step no longer
        leads to the end goal makes the row a dead end, whatever its verdict.
        """
        if self.status == "dropped" or self.record is None:
            return self.status
        if self.record.state == "closed" and self.record.reaches_goal == "no":
            return "dead end"
        if self.record.state == "closed" and self.record.verdict:
            return self.record.verdict
        if self.record.state == "awaiting acceptance":
            return "awaiting"
        if self.status == "closed" and self.record.state != "closed":
            return "in progress"
        return self.status

    @property
    def settled(self) -> bool:
        """Return whether the rows that list this one under Blocked by may start.

        A row is settled when its record is closed, or waits only for a person to accept a
        ``confirmed`` result (5.8), or, for a row without a record, when the plan marks it
        closed. A dead end, a dropped row and a ``contradicted`` or ``undecided`` result that
        nobody has read are not settled, so they hold up the rows that wait for them and no
        other row.
        """
        record = self.record
        if record is None:
            return self.status == "closed"
        if record.reaches_goal == "no":
            return False
        if record.state == "closed":
            return True
        return record.state == "awaiting acceptance" and record.verdict == "confirmed"

    @property
    def concluded_in_task(self) -> bool:
        """Return whether an agent concluded this row inside a task that the user approved.

        The rows of the same task may then start whatever the verdict is, because inside an
        approved task the agent decides how the work goes on (5.8). A dead end and a dropped
        row settle nothing.
        """
        record = self.record
        if record is None or not record.task or self.status == "dropped":
            return False
        return record.state == "awaiting acceptance" and record.reaches_goal != "no"

    def waits_for(self, rows: dict[int, StepRow]) -> list[int]:
        """Return the rows of its Blocked by cell that are not settled yet, or not in *rows*.

        A row of the same task counts as settled once it is concluded, also when its result
        is ``contradicted`` or ``undecided``.
        """
        waiting = []
        for number in self.blocked_by:
            other = rows.get(number)
            same_task = other is not None and self.task is not None and other.task == self.task
            if other is None or not (other.settled or (same_task and other.concluded_in_task)):
                waiting.append(number)
        return waiting

    def ready(self, rows: dict[int, StepRow]) -> bool:
        """Return whether this row may start now, as far as the plan and its records say.

        It is ready when it is neither closed nor dropped, has no step record yet, and every
        row that it waits for is settled. A row whose Blocked by cell cannot be read is not
        ready, because nothing says what it waits for. Whether it may start beside the rows
        in work is a question of the cap and the Touches cells, which ``step_record.py``
        answers.
        """
        open_row = self.status in ("open", "in progress")
        known = not self.unread_blockers and not self.waits_for(rows)
        return open_row and self.record is None and known

    @property
    def importance_label(self) -> str:
        """Return the importance in words, such as ``important, load-bearing``."""
        return f"{self.importance}, {LOAD_BEARING}" if self.load_bearing else self.importance

    def set_importance(self, cell: str) -> None:
        """Read the Importance cell, and say why it cannot hold when it cannot.

        A cell that cannot be read gives the strictest reading: important and load-bearing.
        The kind, the Touches cell and the Tier cell of the row are read before this one.
        """
        stated = importance(cell)
        self.importance, load_bearing = stated or (IMPORTANT, True)
        self.load_bearing = self.load_bearing or load_bearing
        if stated is None:
            self.importance_problem = (
                f"{self.name} has the importance '{cell}', which is not '{MARGINAL}', "
                f"'{IMPORTANT}' or '{IMPORTANT}, {LOAD_BEARING}', so its process is not known"
            )
        elif self.importance == MARGINAL and (why := self._not_marginal()):
            self.importance_problem = f"{self.name} cannot be {MARGINAL}: {why}"

    def _not_marginal(self) -> str:
        """Return why this row cannot be a marginal one, or ``""``."""
        if self.kind not in KINDS:
            return f"it states no known kind, so it counts as {DEFAULT_KIND}"
        if self.kind == DEFAULT_KIND:
            return f"it is a {DEFAULT_KIND} row"
        if self.load_bearing:
            return f"it is marked {LOAD_BEARING}"
        if self.touches is None:
            return "its Touches cell states no folder, so it could change a load-bearing one"
        if outside := [path for path in self.touches if OUTSIDE.match(path)]:
            return f"it changes {', '.join(outside)}, which is outside the repository"
        # `Tools` is `tools` on a file system that ignores case, as on many laptops.
        lowered = tuple(path.lower() for path in self.touches)
        if shared := shared_folders(lowered, LOAD_BEARING_PATHS):
            return f"it changes {', '.join(shared)}, which holds {LOAD_BEARING} files"
        return ""

    @property
    def name(self) -> str:
        """Return what a message calls this row."""
        return f"row {self.number}"

    @property
    def restarts(self) -> int | None:
        """Return the row that this row restarts, from a step that opens "Restarts row <n>".

        A planning session restarts a finished or dead-end step after the scope changed by
        adding a new row, so the old row and its record stay as they were.
        """
        found = RESTARTS.match(self.step)
        return int(found.group(1)) if found else None

    @property
    def label(self) -> str:
        """Return the status line of the row: the plan's status, then what its record states.

        A verdict that no person has accepted says so, so the label never claims more than
        the record does.
        """
        label = f"row {self.number} · {self.status}"
        record = self.record
        if record is None:
            return label
        if record.state == "closed" and record.kind == "setup":
            return f"{label} · setup done"
        if record.state == "closed":
            end = " · dead end" if record.reaches_goal == "no" else ""
            return f"{label} · {record.verdict or 'record closed'}{end}"
        if record.verdict:
            waiting = "to accept" if record.state == "awaiting acceptance" else "not yet accepted"
            return f"{label} · {record.verdict}, {waiting}"
        return f"{label} · record {record.state}"


# The columns of the table under ``## Tickets``. It holds these and no other. A table written
# before the chain existed holds none of the chain columns, and its tickets are not asked for one.
CHAIN_COLUMNS = ("used by", "lost without it")
OLDER_TICKET_COLUMNS = ("#", "ticket", "done when", "importance", "touches", "waits for")
TICKET_COLUMNS = (*OLDER_TICKET_COLUMNS, *CHAIN_COLUMNS)
TICKET_ID = re.compile(r"^(0|[1-9][0-9]*)\.([1-9][0-9]*)$")
TICKET_LIKE = re.compile(r"^[\s>]*(?:<!--)?\s*\|?\s*([0-9]+\.[0-9]+)\s*(?<!\\)\|")


@dataclass
class TicketRow(StepRow):
    """One ticket of a row that is broken down. Its ``number`` is the number of that row.

    The kind and the load-bearing mark come from the row, so the reasons that refuse a marginal
    row refuse a marginal ticket too.
    """

    part: int = 0
    # The tickets of the same row that this one waits for, by their second number.
    waits: list[int] = field(default_factory=list)
    # The chain: the ids of the rows and tickets that use what this one produces, the parts of the
    # end goal that use it directly, and what would be lost without it. Empty when unstated.
    used_by: list[str] = field(default_factory=list)
    serves: list[str] = field(default_factory=list)
    lost: str = ""

    @property
    def users(self) -> str:
        """Return what uses this ticket, in words, or ``""`` when it states nothing."""
        named = [f"{'ticket' if '.' in ident else 'row'} {ident}" for ident in self.used_by]
        return ", ".join([*named, *(f"the part '{part}' of the end goal" for part in self.serves)])

    @property
    def id(self) -> str:
        """Return the id, such as ``3.1``."""
        return f"{self.number}.{self.part}"

    @property
    def name(self) -> str:
        """Return what a message calls this ticket."""
        return f"ticket {self.id}"

    @property
    def wait_ids(self) -> list[str]:
        """Return the ids of the tickets that this one waits for."""
        return [f"{self.number}.{part}" for part in self.waits]


class Breakdown:
    """The tickets of the plan's rows, and why a line under ``## Tickets`` is not one.

    Each problem names the row that it belongs to, or ``None`` when no row can be told. A
    problem without a row holds back every row, because any of them could be the one whose
    ticket would be left out.
    """

    def __init__(self, visible: str, raw: str, rows: dict[int, StepRow], goal: str) -> None:
        self.rows = rows
        self.goal = goal
        self.parts = goal_parts(visible)
        # Whether the table states chains; one written before they existed does not.
        self.chained = False
        self.stated: list[tuple[TicketRow, str]] = []
        self.tickets: dict[int, list[TicketRow]] = {}
        self.problems: list[tuple[int | None, str]] = []
        found = section(visible, "Tickets")
        body, first = found or ("", 0)
        lines = range(first, first + len(body.split("\n"))) if found else range(0)
        self._other_tables(visible, lines)
        if found:
            read = self._read(body, first)
            self._left_out(visible, raw, lines, read)
            self._waits()
            self._chains()

    def of(self, number: int) -> list[TicketRow]:
        """Return the tickets of row *number*, by id, or none when it is not broken down."""
        return sorted(self.tickets.get(number, []), key=lambda t: t.part)

    def gaps(self, number: int) -> list[str]:
        """Return why the breakdown of row *number* cannot be trusted, or none."""
        return [text for row, text in self.problems if row in (None, number)]

    def _note(self, first_cell: str, text: str) -> None:
        """Keep a problem, with the row that the id in *first_cell* names when it exists."""
        found = TICKET_ID.match(first_cell)
        number = int(found.group(1)) if found else None
        self.problems.append((number if number in self.rows else None, text))

    def _other_tables(self, text: str, own: range) -> None:
        """Name each table of tickets that stands outside the section that is read."""
        lines = text.split("\n")
        for index, line in enumerate(lines[:-1]):
            if index + 1 in own or not line.strip().startswith("|"):
                continue
            names = [name.strip("`* ").lower() for name in cells(line)]
            if {"#", "ticket", "waits for"} <= set(names) and SEPARATOR.fullmatch(
                lines[index + 1].strip()
            ):
                self._note(
                    "",
                    f"{PLAN} line {index + 1} holds a table of tickets outside the first "
                    "'## Tickets', so no tool reads it. Move its lines into that table.",
                )

    def _read(self, body: str, first: int) -> set[int]:
        """Read the table, and return the numbers of the lines that were judged."""
        if not any(line.strip().startswith("|") for line in body.split("\n")):
            return set()
        problems: list[str] = []
        table = Table.read("Tickets", body, first, problems)
        names = [name.strip("`* ") for name in table.header]
        self.chained = sorted(names) == sorted(TICKET_COLUMNS)
        if not self.chained and sorted(names) != sorted(OLDER_TICKET_COLUMNS):
            wanted = ", ".join(TICKET_COLUMNS)
            self._note(
                "", f"{PLAN} '## Tickets' needs one table with exactly the columns {wanted}."
            )
            return set()
        source = body.split("\n")
        for line, text in table.skipped.items():
            self._note(cells(source[line - first])[0], text)
        for line, found in table.rows:
            self._ticket(line, dict(zip(names, found)))
        return {line for line, _ in table.rows} | set(table.skipped)

    def _left_out(self, visible: str, raw: str, lines: range, read: set[int]) -> None:
        """Name each line that looks like a ticket and that the table does not hold.

        The section is searched as the file holds it, so a ticket inside a comment, a code
        fence or a quote is named too.
        """
        shown, held = visible.split("\n"), raw.split("\n")
        for line in lines:
            text = held[line - 1]
            like = TICKET_LIKE.match(text)
            bare = shown[line - 1].strip()
            loose = not bare.startswith("|") and len(CELL_BREAK.findall(bare)) >= 3
            if line not in read and (like or loose):
                self._note(
                    like.group(1) if like else "",
                    f"{PLAN} line {line} looks like a ticket, and the table of '## Tickets' does "
                    "not hold it. Make it a line of the table or remove it.",
                )

    def _ticket(self, line: int, cell: dict[str, str]) -> None:
        """Add the ticket of one line, or name every reason why the line is not one."""
        ident, where = cell["#"], f"{PLAN} line {line}"
        found = TICKET_ID.match(ident)
        row = self.rows.get(int(found.group(1))) if found else None
        if found is None or row is None:
            why = (
                f"belongs to row {found.group(1)}, which the plan does not have"
                if found
                else "is not a row and a number, such as 3.1"
            )
            self._note(ident, f"{where}: the ticket id '{ident}' {why}.")
            return
        ticket = TicketRow(
            number=row.number,
            line=line,
            step=cell["ticket"],
            done_when=cell["done when"],
            status="open",
            budget=row.budget,
            kind=row.kind,
            touches=folders(cell["touches"]),
            load_bearing=row.load_bearing,
            part=int(found.group(2)),
        )
        ticket.set_importance(cell["importance"])
        reasons = [
            f"states no '{name}'"
            for name in ("ticket", "done when", "touches")
            if cell[name].strip("`* ").lower() in UNSTATED
        ]
        if any(t.part == ticket.part for t in self.of(row.number)):
            reasons.append("appears more than once")
        if ticket.importance_problem:
            reasons.append(f"cannot start: {ticket.importance_problem}")
        elif ticket.load_bearing and not row.load_bearing:
            reasons.append(
                f"is {LOAD_BEARING} and row {row.number} is not. A person approves the pull "
                "request of the row, so the row says it"
            )
        reasons += self._outside(ticket, row)
        waits = cell["waits for"].strip("`* ")
        for token in [] if waits.lower() in NO_BLOCKER else waits.split(","):
            other = TICKET_ID.match(token.strip())
            if other is None or int(other.group(1)) != row.number:
                reasons.append(
                    f"waits for '{token.strip()}', which is no ticket id of row {row.number}. A "
                    "wait for another row stands in the Blocked by cell of the row"
                )
            else:
                ticket.waits.append(int(other.group(2)))
        for reason in reasons:
            self._note(ident, f"{where}: ticket {ident} {reason}.")
        self.tickets.setdefault(row.number, []).append(ticket)
        if self.chained:
            lost = cell["lost without it"]
            ticket.lost = "" if lost.strip("`* ").lower() in NO_LINK else lost
            self.stated.append((ticket, cell["used by"].strip("`* ")))

    @staticmethod
    def _outside(ticket: TicketRow, row: StepRow) -> list[str]:
        """Return why the folders of a ticket are not folders that its row may change.

        The user approved the folders of the row, and other rows are kept off them, so a
        ticket stays inside.
        """
        if row.touches is None:
            return [f"has a row whose Touches cell states no folder, so row {row.number} needs one"]
        beyond = [
            path or "the whole repository"
            for path in ticket.touches or ()
            if OUTSIDE.match(path)
            or not any(not own or path == own or path.startswith(own + "/") for own in row.touches)
        ]
        if not beyond:
            return []
        return [f"changes {', '.join(beyond)}, which the Touches cell of row {row.number} lacks"]

    def _waits(self) -> None:
        """Name each wait for a ticket that does not exist, and each circle of waits."""
        for number in self.tickets:
            tickets = {t.part: t for t in self.of(number)}
            for ticket in tickets.values():
                for part in ticket.waits:
                    if part not in tickets:
                        self._note(
                            ticket.id,
                            f"{PLAN} line {ticket.line}: ticket {ticket.id} waits for ticket "
                            f"{number}.{part}, which the plan does not have.",
                        )
            circle = [t.id for t in tickets.values() if t.part in self._behind(tickets, t.part)]
            if circle:
                self._note(
                    circle[0],
                    f"{PLAN}: the waits of ticket(s) {', '.join(circle)} form a circle, so none "
                    "of them could start.",
                )

    def _chains(self) -> None:
        """Name each ticket whose chain has a wrong link, or a missing one that it needs.

        A user that does not exist is an error in any ticket. The three parts, and the way up to
        the end goal, are asked of important tickets only (change-scope.md 3.2).
        """
        unknown = {id(ticket): self._link(ticket, cell) for ticket, cell in self.stated}
        for ticket, _ in self.stated:
            reasons = [
                f"is used by '{name}', which is no row, no ticket and no part of '## Overview' in "
                "the plan"
                for name in unknown[id(ticket)]
            ]
            if ticket.importance != MARGINAL:
                if not ticket.users and not reasons:
                    reasons.append(
                        "names nothing that uses it. Its Used by cell names a ticket, a row or a "
                        "part of '## Overview'"
                    )
                elif not reasons and (stop := self.path(ticket.id)[1]):
                    reasons.append(f"has a chain that does not reach the end goal: {stop}")
                if not ticket.lost:
                    reasons.append("does not say what would be lost without it")
            for reason in reasons:
                self._note(ticket.id, f"{PLAN} line {ticket.line}: ticket {ticket.id} {reason}.")

    def _link(self, ticket: TicketRow, cell: str) -> list[str]:
        """File each user that a Used by cell names, and return the names that do not exist.

        Commas or semicolons separate the users. A part whose own name holds a comma is known
        when it stands alone or between semicolons.
        """

        def plain(name: str) -> str:
            return " ".join(name.strip("`* ").split())

        parts = {plain(name).lower(): name for name in self.parts}
        ids = {str(n) for n in self.rows} | {t.id for held in self.tickets.values() for t in held}
        names: list[str] = []
        for piece in cell.split(";"):
            names += [piece] if plain(piece).lower() in parts else piece.split(",")
        unknown = []
        for name in map(plain, names):
            if name in ids:
                ticket.used_by.append(name)
            elif name.lower() in parts:
                ticket.serves.append(parts[name.lower()])
            elif name.lower() not in NO_LINK:
                unknown.append(name)
        return unknown

    def part_of(self, number: int) -> str:
        """Return the part of the end goal that row *number* serves, or ``""``."""
        return next((name for name, rows in self.parts.items() if number in rows), "")

    def path(self, ident: str) -> tuple[list[str], str]:
        """Return the shortest way from a row or ticket up to a part of the goal, or why none is.

        The way lists the ids and ends with the name of the part. One user that leads there is
        enough. A ticket goes on through its users, and a row through its part of the Overview.
        """
        ways, seen, stops = [[ident]], {ident}, []
        for way in ways:  # the list grows while it is read, so the shortest way is found first
            row, _, part = way[-1].partition(".")
            if part:
                ticket = next(t for t in self.of(int(row)) if t.part == int(part))
                ends, onward = ticket.serves, ticket.used_by
                stop = f"ticket {ticket.id}, which names no user that exists"
            else:
                dropped = self.rows[int(row)].status == "dropped"
                name = "" if dropped else self.part_of(int(row))
                ends, onward = [name] if name else [], []
                why = "is dropped" if dropped else "is in no part of '## Overview'"
                stop = f"row {row}, which {why}"
            if ends and self.goal.lower() not in UNSTATED:
                return [*way, ends[0]], ""
            if ends:
                return [], f"{GOAL_FILE} states no end goal as quoted lines in '## The end goal'"
            if not onward:
                stops.append(stop)
            for user in onward:
                if user not in seen:
                    seen.add(user)
                    ways.append([*way, user])
        if stops:
            return [], f"it stops at {' and at '.join(stops)}"
        return [], f"it runs in a circle through {', '.join(sorted(seen))}"

    @staticmethod
    def _behind(tickets: dict[int, TicketRow], part: int) -> set[int]:
        """Return every ticket that *part* waits for, directly or through another one."""
        found: set[int] = set()
        todo = list(tickets[part].waits)
        while todo:
            other = todo.pop()
            if other in tickets and other not in found:
                found.add(other)
                todo += tickets[other].waits
        return found


class StepsTable:
    """The rows of the Steps table of one plan, and every reason why a line is not a row.

    The table is read in two views. ``rows`` holds the rows that the two pages show: every
    table line of the section, as the plan page has always read it, and none when a column
    that the pages need is missing. ``counted`` holds the rows that the report counts: the
    lines of the Steps table itself, without any other table that the section holds, read
    whenever the ``#`` and ``Status`` columns exist.

    ``problems`` holds every reason, for the pages. ``report_problems`` holds the reasons
    that change the number of rows, the status of a row, or which record belongs to which
    row, for the report. ``faulty`` holds the rows that a reason concerns, which the research
    map does not draw, and ``unreadable`` the row numbers of lines that cannot be read.
    """

    def __init__(self, text: str, required: bool = True, goal: str = "") -> None:
        """Read the Steps table of the plan *text*.

        With *required*, a plan that has text and no ``## Steps`` section is a problem. The
        report passes ``False``, because it states an absent table in its own text. *goal* is the
        end goal in the user's words, where the chain of each important ticket ends.
        """
        visible = Visible(text)
        self.raw = text
        self.text = visible.text
        self.problems: list[str] = []
        self.report_problems: list[str] = []
        self.named_lines: set[int] = set()
        self.header: list[str] = []
        # Whether the table has a Touches column, which allows rows in parallel (5.1).
        self.touches_column = False
        # Whether the table has an Importance column, which replaces the Tier column (3.2).
        self.importance_column = False
        self.rows: dict[int, StepRow] = {}
        self.counted: dict[int, StepRow] = {}
        self.faulty: set[int] = set()
        self.unreadable: set[int] = set()
        for problem in visible.problems:
            self._note(problem)
        headings = list(re.finditer(r"^## Steps[ \t]*$", self.text, flags=re.MULTILINE))
        self.found = bool(headings)
        self._later_sections(headings[1:])
        if required and text and not self.found:
            self._note(
                f"{PLAN} has no '## Steps' section, so no row can be shown. "
                "/plan-project writes it.",
                report=False,
            )
        self._tables_elsewhere()
        self._read()
        self._uncounted_rows()
        # The tickets of the rows that are broken down. The report states none of them.
        self.breakdown = Breakdown(self.text, text, self.rows, goal)
        for _, problem in self.breakdown.problems:
            self._note(problem, report=False)

    @classmethod
    def load(cls, root: Path, required: bool = True) -> StepsTable:
        """Return the Steps table of the plan in *root*; a plan that does not exist has none."""
        path = root / PLAN
        text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
        return cls(text, required, end_goal(root))

    @property
    def planned(self) -> int:
        """Return how many rows the plan holds: every row number that any view found."""
        return len(set(self.rows) | set(self.counted) | self.unreadable)

    def _note(
        self, text: str, page: bool = True, report: bool = True, line: int | None = None
    ) -> None:
        if page:
            self.problems.append(text)
        if report:
            self.report_problems.append(text)
            if line is not None:
                self.named_lines.add(line)

    def _later_sections(self, headings: list[re.Match[str]]) -> None:
        """Name a second ``## Steps`` section when it holds rows that no tool would read."""
        holding = 0
        for heading in headings:
            rest = self.text[heading.end() :]
            following = re.search(r"^## ", rest, flags=re.MULTILINE)
            body = rest[: following.start()] if following else rest
            if re.search(r"^\s*\|\s*(#|\d+)\s*\|", body, flags=re.MULTILINE):
                holding += 1
        if holding:
            self._note(
                f"{PLAN} has {holding + 1} '## Steps' sections that hold rows. Each tool reads "
                "only the first, so the rows of the others would be left out; join them into "
                "one table."
            )

    def _tables_elsewhere(self) -> None:
        """Name each table of steps that stands under a heading other than ``## Steps``."""
        lines = self.text.split("\n")
        heading = ""
        for index, line in enumerate(lines[:-1]):
            found = re.match(r"^## (.+?)[ \t]*$", line)
            if found:
                heading = found.group(1)
                continue
            following = lines[index + 1].strip()
            if heading == "Steps" or not line.strip().startswith("|"):
                continue
            header = following.startswith("|") and SEPARATOR.fullmatch(following)
            if header and steps_header(cells(line)):
                where = f"under '## {heading}'" if heading else "before any '## ' heading"
                self._note(
                    f"{PLAN} line {index + 1} holds a table of steps {where}, outside "
                    "'## Steps', so no tool reads its rows. Move them into the Steps table."
                )

    def _read(self) -> None:
        found = section(self.text, "Steps")
        if found is None:
            return
        body, first = found
        pipe = [
            (first + offset, line.strip())
            for offset, line in enumerate(body.splitlines())
            if line.strip().startswith("|")
        ]
        messages: list[str] = []
        table = Table.read("Steps", body, first, messages)
        kinds = self._kinds(pipe) if table.header else {}
        for message in messages:
            line = next((n for n, text in table.skipped.items() if text == message), None)
            if line is not None and kinds.get(line) == "other":
                continue  # a line of a note or another table that is no table of steps
            own = bool(pipe) if line is None else kinds.get(line) == "own"
            self._note(message, report=own, line=line)
        if not table.header:
            return
        self.header = table.header
        for number, text in pipe:
            first_cell = cells(text)[0]
            own = number in table.skipped and kinds.get(number) == "own"
            if own and re.fullmatch(r"[0-9]+", first_cell):
                self.unreadable.add(int(first_cell))
        self._bare_rows(body, first, pipe[0][0])
        at: dict[str, int] = {}
        for name in COLUMNS:
            missing: list[str] = []
            at[name] = table.column(name, missing)
            for message in missing:
                self._note(message, report=name in ("#", "status"))
        if at["#"] < 0 or at["status"] < 0:
            return
        complete = -1 not in at.values()
        budget = table.column("resource", [])
        tests = table.column("tests", [])
        kind = table.column("kind", [])
        touches = table.column("touches", [])
        tier = table.column("tier", [])
        weight = table.column("importance", [])
        task = table.column("task", [])
        self.touches_column = touches >= 0
        self.importance_column = weight >= 0
        for line, row_cells in table.rows:
            cell = {name: row_cells[index] if index >= 0 else "" for name, index in at.items()}
            row = self._row(line, cell, complete, kinds.get(line) == "own")
            if row is not None:
                row.budget = row_cells[budget] if budget >= 0 else ""
                row.tests = row_cells[tests] if tests >= 0 else ""
                if kind >= 0:
                    row.kind = self._kind(row, row_cells[kind])
                if touches >= 0:
                    row.touches = folders(row_cells[touches])
                if tier >= 0:
                    row.tier = row_cells[tier]
                    row.load_bearing = LOAD_BEARING in row.tier.lower()
                if weight >= 0:
                    self._importance(row, row_cells[weight])
                if task >= 0:
                    named = re.fullmatch(r"[`* ]*(\d+)[`* ]*", row_cells[task])
                    row.task = int(named.group(1)) if named else None
        if complete and not self.rows:
            self._note(f"{PLAN} '## Steps' holds no row.", report=False)
        for row in self.rows.values():
            for other in row.blocked_by:
                if other not in self.rows:
                    self.faulty.add(row.number)
                    self._note(
                        f"{PLAN}: row {row.number} is blocked by row {other}, which the plan "
                        "does not have.",
                        report=False,
                    )

    def _uncounted_rows(self) -> None:
        """Name each line of Steps that looks like a row and that the report does not count.

        The section is found in the text as Markdown shows it, and its lines are then read
        as the file holds them, without blanking comments or code. So a row hidden by a
        comment, a fence or a quote, or written outside the table, is named and refused by
        the report, never left out in silence. Lines of another table inside the section,
        such as a numbered list of notes, are not rows of Steps.
        """
        found = section(self.text, "Steps")
        if found is None:
            return
        body, first = found
        raw = self.raw.split("\n")[first - 1 : first - 1 + len(body.split("\n"))]
        counted = {row.line for row in self.counted.values()}
        header = self.header
        foreign = False
        for offset, line in enumerate(raw):
            number = first + offset
            following = raw[offset + 1].strip() if offset + 1 < len(raw) else ""
            if line.strip().startswith("|") and SEPARATOR.fullmatch(following):
                foreign = [name.lower() for name in cells(line)] != header
            elif not line.strip():
                foreign = False
            if foreign or not ROW_LIKE.match(line):
                continue
            if number not in counted and number not in self.named_lines:
                self._note(
                    f"{PLAN} line {number} looks like a row of Steps, and the report does not "
                    "count it, so the report would leave it out. A comment, a code fence, a "
                    "quote or a line outside the table hides a row; make it a row of the "
                    "table or remove it.",
                    page=False,
                    line=number,
                )

    def _kinds(self, pipe: list[tuple[int, str]]) -> dict[int, str]:
        """Return, for each table line after the header, which table of the section it is in.

        ``own`` is a line of the Steps table, also after a repeated header; ``head`` is the
        header or separator line of a later table of steps; ``foreign`` is a line of a table
        of steps with other columns; ``other`` is any line of a table that is not a table of
        steps, such as a note or a registration that stands inside the section. A
        table ends where its lines stop, as in Markdown, so a row after a blank line or a
        heading belongs to the Steps table again.
        """
        header = [name.lower() for name in cells(pipe[0][1])]
        kinds: dict[int, str] = {}
        kind = "own"
        index = 2
        while index < len(pipe):
            number, line = pipe[index]
            if number != pipe[index - 1][0] + 1:
                kind = "own"
            following = pipe[index + 1][1] if index + 1 < len(pipe) else ""
            if not SEPARATOR.fullmatch(following):
                kinds[number] = kind
                index += 1
                continue
            names = [name.lower() for name in cells(line)]
            kind = "own" if names == header else "foreign" if steps_header(names) else "other"
            if kind == "foreign":
                self._note(
                    f"{PLAN} line {number}: a second table of steps starts inside '## Steps' "
                    "with other columns, so its rows are not counted with the first. Join the "
                    "two tables.",
                    page=False,
                )
            kinds[number] = kinds[pipe[index + 1][0]] = "other" if kind == "other" else "head"
            index += 2
        return kinds

    def _bare_rows(self, body: str, first: int, header_line: int) -> None:
        """Name each line after the header that is a row without its leading ``|``."""
        for offset, line in enumerate(body.splitlines()):
            number = first + offset
            if number > header_line and not line.strip().startswith("|") and BARE_ROW.match(line):
                self.unreadable.add(int(line.split("|", 1)[0]))
                self._note(
                    f"{PLAN} line {number} looks like a row of Steps without its leading '|', "
                    "so no tool reads it as a row. Start the line with '|'.",
                    line=number,
                )

    def _row(self, line: int, cell: dict[str, str], complete: bool, own: bool) -> StepRow | None:
        """Return the row of one table line and file it in each view it belongs to.

        The pages see it when every column is present, as the plan page has always read the
        table; the report sees it when it is a line of the Steps table itself. A reason that
        concerns only the pages, such as a ``Blocked by`` cell, never reaches the report.
        """
        where = f"{PLAN} line {line}"
        if not re.fullmatch(r"[0-9]+", cell["#"]):
            self._note(
                f"{where}: the row number '{cell['#']}' is not a whole number, so the row "
                "cannot be placed.",
                page=complete,
                report=own,
                line=line,
            )
            return None
        number = int(cell["#"])
        page_twice = complete and number in self.rows
        report_twice = own and number in self.counted
        if page_twice or report_twice:
            self.faulty.add(number)
            self._note(
                f"{where}: row {number} appears more than once in Steps.",
                page=page_twice,
                report=report_twice,
                line=line,
            )
        page, report = complete and not page_twice, own and not report_twice
        if not page and not report:
            return None
        status = cell["status"].strip("`* ").lower()
        if status not in STATUSES:
            self.faulty.add(number)
            self._note(
                f"{where}: row {number} has the status '{cell['status']}', which is not one "
                f"of {', '.join(STATUSES)}, so its progress cannot be shown truthfully.",
                page=page,
                report=report,
            )
        numbers = self._blockers(where, number, cell, page)
        registration = re.search(
            rf"^### Row {number}\b.*?(?=^### |^## |\Z)", self.text, flags=re.MULTILINE | re.DOTALL
        )
        row = StepRow(
            number=number,
            line=line,
            step=cell["step"],
            done_when=cell["done when"],
            status=status,
            blocked_by=numbers or [],
            unread_blockers="" if numbers is not None else cell["blocked by"].strip() or "?",
            expected=part_text(registration.group(0), "Expected outcome") if registration else "",
            registered=registration is not None,
        )
        if page:
            self.rows[number] = row
        if report:
            self.counted[number] = row
        return row

    def _kind(self, row: StepRow, cell: str) -> str:
        """Return the kind that a Kind cell states, and name a cell that states none of them."""
        value = cell.strip("`* ").lower()
        if value not in KINDS:
            self.faulty.add(row.number)
            self._note(
                f"{PLAN} line {row.line}: row {row.number} has the kind '{cell}', which is not "
                f"one of {', '.join(KINDS)}, so the process of the row is not known.",
                line=row.line,
            )
        return value

    def _importance(self, row: StepRow, cell: str) -> None:
        """Give the row its importance, and name a cell that cannot hold.

        The report states no importance, so the reason concerns only the pages. The row
        itself does not start (``step_record.Parallel``).
        """
        row.set_importance(cell)
        if row.importance_problem:
            self.faulty.add(row.number)
            self._note(f"{PLAN} line {row.line}: {row.importance_problem}.", report=False)

    def _blockers(
        self, where: str, number: int, cell: dict[str, str], page: bool
    ) -> list[int] | None:
        """Return the rows that block this one, or ``None`` when the cell cannot be read.

        The pages name a cell that cannot be read. The row itself does not start
        (``StepRow.ready``), because a cell that reads as no blocker would let it start early.
        """
        if page and not cell["step"]:
            self.faulty.add(number)
            self._note(f"{where}: row {number} states no step.", report=False)
        blocked = cell["blocked by"].strip("`* ")
        numbers = [] if blocked.lower() in NO_BLOCKER else row_numbers(blocked)
        if numbers is None:
            if page:
                self.faulty.add(number)
                self._note(
                    f"{where}: row {number} is blocked by '{cell['blocked by']}', which is not "
                    "a list of row numbers.",
                    report=False,
                )
            return None
        return numbers

    def ready_rows(self) -> list[StepRow]:
        """Return the rows that may start now, in row order, before the cap is applied."""
        return [row for _, row in sorted(self.rows.items()) if row.ready(self.rows)]

    def waiting_on(self, number: int) -> list[int]:
        """Return the rows that list row *number* under Blocked by, in row order."""
        return [n for n, row in sorted(self.rows.items()) if number in row.blocked_by]

    def marked_marginal(self, number: int) -> list[str]:
        """Return the names of row *number* and of its tickets that the plan calls marginal."""
        lines = [self.rows[number], *self.breakdown.of(number)] if number in self.rows else []
        return [line.name for line in lines if line.importance == MARGINAL]

    def breakdown_hash(self, number: int) -> str:
        """Return the hash of what the user approves when marginal work skips its review.

        It covers the step, the done-condition, the kind, the importance and the folders of the
        row, and every cell of each of its tickets, so a ticket that is added, removed, changed
        or lowered changes it. The status, the branch, the budget and the blockers of the row do
        not (``change-scope.md`` 3.2).
        """
        row = self.rows[number]
        cells: list[object] = [
            [row.step, row.done_when, row.kind, row.importance_label, row.touches]
        ]
        for part in self.breakdown.of(number):
            stated = [part.id, part.step, part.done_when, part.importance_label, part.touches]
            cells.append([*stated, part.wait_ids, part.users, part.lost])
        return hashlib.sha256(json.dumps(cells).encode()).hexdigest()[:16]

    def attach(self, records: list[StepRecord]) -> list[str]:
        """Give each row its step record, and return why each other record has no place.

        A record whose verdict cannot be read against an approved expectation, and every
        record of a row that has two, are not attached, and the row joins ``faulty``,
        because its colour would come from a verdict that the reason calls into question.
        Every reason except a record of a row that cannot be found also goes to
        ``report_problems``, because it changes which result the report pairs with a row.
        """
        problems: list[str] = []

        def note(text: str, report: bool = True) -> None:
            problems.append(text)
            if report:
                self.report_problems.append(text)

        seen: dict[int, StepRecord] = {}
        for record in records:
            path = f"docs/plan/steps/{record.name}"
            if record.number < 0:
                note(
                    f"{path} is not named as a step record is "
                    "(`<two digits>-<lowercase-name>.md`), so it cannot be paired with a row."
                )
                continue
            number, sound = record.number, True
            edited = record.field("Registered") != record.registration_hash()
            if record.states_approval and edited:
                sound = False
                note(
                    f"{path}: its registration differs from the one that was approved, so it "
                    "is not clear which expectation its verdict answers."
                )
            if record.verdict and not record.approved and not (record.states_approval and edited):
                sound = False
                note(
                    f"{path} states a verdict, and nobody approved its registration, so there "
                    "is no expectation for the verdict to be read against."
                )
            if number in seen:
                sound = False
                note(
                    f"Row {number} has two step records, {seen[number].name} and "
                    f"{record.name}, so it is not clear which verdict holds."
                )
            seen.setdefault(number, record)
            row = self.rows.get(number)
            if row is None:
                if number in self.unreadable:
                    reason = (
                        "whose line in Steps cannot be read, so the record has no place either."
                    )
                elif number in self.counted:
                    reason = (
                        "which the pages cannot show, because '## Steps' lacks a column that "
                        "they need."
                    )
                else:
                    reason = "which Steps does not have. Mark a row dropped instead of deleting it."
                note(f"{path} belongs to row {number}, {reason}", report=False)
            elif sound and number not in self.faulty:
                row.record = record
            else:
                row.record = None
                self.faulty.add(number)
        return problems
