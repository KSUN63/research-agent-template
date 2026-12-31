#!/usr/bin/env python3
"""The research map: the plan, its runs, records and attempts as one clickable page.

Each row of ``docs/plan/PLAN.md`` is a node, coloured by its status and, once a person has
accepted its step record, by the verdict of that record. The rows and the records are read
by ``tools/plan_steps.py``, as the plan page reads them, so the two pages show every row
alike. A row or a record that the map cannot show gets no node, and the page names it at the
top in plain words. Each run of ``memory/runs.jsonl`` (``tools/runs.py``) and each entry of
``memory/attempts.jsonl`` hangs below the step that it belongs to, and the end goal closes
the map. A box above the map states what is happening now: the runs that are running or
planned, the steps in work, and the results that wait for the user. Clicking a node shows
its question, its conclusion and the facts behind it, with a link to every cited file that
exists and a mark on every cited file that does not. The page is generated from the
repository and holds nothing that the files do not, so the same files can later become
slides or a report.

Standard library only. The page is one self-contained HTML file with no external script.

Usage
-----
``python3 tools/notebook.py build [--out docs/notebook/index.html]``
    Write the page, and print the number of nodes, of rows or records that the map cannot
    show, and of cited paths that do not exist.
``python3 tools/notebook.py check``
    List the rows or records that the map cannot show and the cited paths that do not exist;
    exit 1 when there is one.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plan_steps import PLAN, StepRow, StepsTable
from runs import LOG_PATH, UNKNOWN, Run, RunLog, RunsError
from step_record import StepRecord, StepRecords, rows_cap

ATTEMPTS = Path("memory/attempts.jsonl")
OUT = Path("docs/notebook/index.html")
PAGE = Path(__file__).resolve().with_name("notebook_page.html")
PATH_TOKEN = re.compile(
    r"(?<![\w/.<>-])(\w(?:[\w.-]*/)*[\w.-]*\.(?:md|py|jsonl|json|csv|tsv|txt|log|sh|sbatch|"
    r"yaml|yml|toml|html|png|svg|pdf|ipynb))(?![\w/-])"
)
COMMIT_TOKEN = re.compile(r"\b[0-9a-f]{7,40}\b")
DECISIONS = Path("docs/plan/README.md")
LIMIT = re.compile(r"^Limit:[ \t]*(\S.*)$", re.MULTILINE)
PLACEHOLDER = re.compile(r"@@(PLANLINK|GOAL|SUMMARY|NOW|PROBLEMS|SVG|DATA)@@")
VERDICTS = ("confirmed", "contradicted", "undecided")
COLUMN, ROW, BOX_W, BOX_H, PILL_H, PAD = 236, 18, 204, 64, 24, 24
SMALL = ("run", "attempt")
HEIGHTS = {"run": 38, "attempt": PILL_H}
STEP_LABEL = re.compile(r"(?:(?:row|step)[ \t]*#?[ \t]*|#)?(\d+)|step/(\d+)(?:-[\w.-]*)?", re.I)
MAX_LISTED = 4
MAX_FACTS = 10
MAX_TEXT = 900


class MapError(Exception):
    """A source file exists but cannot be read."""


@dataclass
class Node:
    """One node of the map, with what the side panel shows when it is clicked."""

    id: str
    kind: str
    title: str
    state: str
    label: str = ""
    question: str = ""
    conclusion: str = ""
    facts: list[str] = field(default_factory=list)
    lesson: str = ""
    source: str = ""
    evidence: list[dict[str, Any]] = field(default_factory=list)
    after: list[str] = field(default_factory=list)
    x: int = 0
    y: int = 0

    @property
    def height(self) -> int:
        """Return the height of the node on the map, in pixels."""
        return HEIGHTS.get(self.kind, BOX_H)

    def panel(self) -> dict[str, Any]:
        """Return what the page needs to show this node."""
        keys = ("id", "kind", "title", "state", "label", "question", "conclusion", "facts")
        data = {key: getattr(self, key) for key in keys}
        data.update(lesson=self.lesson, source=self.source, evidence=self.evidence)
        return data


def _clip(text: str, limit: int = MAX_TEXT) -> str:
    """Join wrapped lines, keep one line per list item, and cut the text at *limit*."""
    lines: list[str] = []
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if not line:
            continue
        if lines and not re.match(r"^[-*] |^\d+\. ", line):
            lines[-1] += " " + line
        else:
            lines.append(line)
    text = "\n".join(lines)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _count(number: int, noun: str) -> str:
    """Return *number* and *noun*, with the noun in the plural unless the number is one."""
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def _when(recorded_at: str) -> str:
    """Return the time of an entry without seconds, or ``""`` when there is none."""
    return f"{recorded_at[:16].replace('T', ' ')} UTC" if recorded_at else ""


def _paragraph(text: str) -> str:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).strip()
    return _clip(text.split("\n\n", 1)[0]) if text else ""


def _lines(text: str) -> list[str]:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    items = [re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", ln) for ln in _clip(text, 10**6).splitlines()]
    return [_clip(item, 400) for item in items if item and not item.startswith("|")][:MAX_FACTS]


class ResearchMap:
    """The nodes and edges of one repository, read from its files."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._names: dict[str, list[str]] | None = None
        self.problems: list[str] = []
        self.planned = 0
        self.parallel = False
        self.goal = self._goal()
        self.steps = self._steps()
        self.effort = ""
        self.as_of = ""
        self.runs = self._runs()
        self.attempts = self._attempts()
        self._layout()

    def _goal(self) -> Node:
        text = (self.root / "CLAUDE.md").read_text() if (self.root / "CLAUDE.md").is_file() else ""
        after = text.split("## The end goal", 1)[1] if "## The end goal" in text else ""
        section = after.split("\n## ", 1)[0].splitlines()
        quoted = [ln.lstrip(">").strip() for ln in section if ln.startswith(">")]
        goal = _clip(" ".join(quoted), 400) or "not-verified"
        return Node("goal", "goal", "End goal", "goal", question=goal, source="CLAUDE.md")

    def _steps(self) -> dict[int, Node]:
        """Return a node for each row that the plan page can also show, in plan order.

        The rows and their records are read by ``tools/plan_steps.py``, as the plan page
        reads them. A row or a record that a reason concerns gets no node, because the map
        cannot show it as the plan states it; the reason is kept in ``problems`` and shown at
        the top of the page.
        """
        if not (self.root / PLAN).is_file():
            self.problems.append(f"{PLAN} does not exist, so the map shows no rows.")
        table = StepsTable.load(self.root)
        self.problems.extend(table.problems)
        try:
            records = StepRecords(self.root).all()
        except OSError as exc:
            raise MapError(f"The step records cannot be read: {exc}") from exc
        self.problems.extend(table.attach(records))
        self.planned = table.planned
        shown = {n: row for n, row in table.rows.items() if n not in table.faulty}
        steps: dict[int, Node] = {}
        for number, row in shown.items():
            node = self._node(row)
            blockers = [f"step-{n}" for n in row.blocked_by if n in shown]
            # In a plan with a Touches column, rows without a blocker may run side by side
            # (sequencing.md 5.1), so the map does not draw them one after another.
            chained = [] if table.touches_column else [f"step-{max(steps)}"] if steps else []
            node.after = blockers or chained
            steps[number] = node
        self.parallel = table.touches_column
        return steps

    def _node(self, row: StepRow) -> Node:
        node = Node(f"step-{row.number}", "step", f"{row.number}. {row.step}", row.state)
        node.label = row.label
        node.question = f"Done when: {row.done_when}"
        node.source = str(PLAN)
        if row.record is not None:
            self._fill(node, row.record)
        return node

    def _fill(self, node: Node, record: StepRecord) -> None:
        node.source = f"docs/plan/steps/{record.name}"
        node.question = _paragraph(record.part("Expected outcome")) or node.question
        analysis = re.sub(r"^Verdict:.*$", "", record.section("Analysis"), flags=re.MULTILINE)
        node.conclusion = _paragraph(analysis)
        node.facts = _lines(record.section("Result"))
        node.evidence = self._evidence(record.section("Result") + record.section("Analysis"))

    def _runs(self) -> list[Node]:
        """Return a node for each run, below the step that it serves.

        A record that breaks its format gives no nodes, and a run whose step the map does not
        show hangs below the end goal. The page names both at the top.
        """
        try:
            log = RunLog(self.root)
            runs = log.runs()
        except (OSError, RunsError) as exc:
            self.problems.append(f"The runs cannot be read. {exc}")
            return []
        if runs:
            self.effort = f"{log.effort()} {self._budget()}"
            self.as_of = log.last_entry()
        return [self._run(run) for run in runs]

    def _budget(self) -> str:
        """Return the budget that the user gave, or that none is recorded, in one sentence."""
        path = self.root / DECISIONS
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        section = text.split("\n## Budget\n", 1)[-1].split("\n## ", 1)[0]
        found = LIMIT.search(section)
        cap = rows_cap(self.root) if self.parallel else None
        rows = f" At most {cap} rows are in work at once." if cap else ""
        if found is None or UNKNOWN in found.group(1):
            return "No budget is recorded." + rows
        return f"The budget is: {found.group(1).strip().rstrip('.')}.{rows}"

    def _run(self, run: Run) -> Node:
        node = Node(f"run-{run.id}", "run", f"{run.id}. {run.purpose}", run.state)
        node.label = f"run · {run.state}"
        node.question = run.purpose
        node.conclusion = run.result
        node.facts = [
            f"{name}: {value}"
            for name, value in (
                ("Where", run.where),
                ("Estimated cost", run.estimate),
                ("Actual cost", run.cost),
                ("Started", _when(run.started)),
                ("Started by", run.by),
                ("Ended", _when(run.ended)),
            )
            if value
        ]
        node.source = str(LOG_PATH)
        node.evidence = self._evidence(run.evidence) if run.evidence != UNKNOWN else []
        node.after = [f"step-{run.step}"]
        if run.step not in self.steps:
            node.after = ["goal"]
            self.problems.append(
                f"The run {run.id} belongs to step {run.step}, which the map does not show. The "
                "run is drawn below the end goal."
            )
        return node

    def _attempt_step(self, attempt: str, step: object) -> list[str]:
        """Return the node that an attempt hangs under, from the ``step`` field of its entry.

        The field names a plan row, such as ``2``, ``row 2`` or ``#2``, or the branch of the
        step, ``step/2-<name>`` (``change-scope.md`` 3.4). Any other label goes under the end
        goal. A label that holds a number and is not one of these is named, because a digit
        inside a label, as in ``stage-1 replay``, says nothing about the row.
        """
        label = str(step or "").strip()
        found = STEP_LABEL.fullmatch(label)
        number = int(found.group(1) or found.group(2)) if found else None
        if number is not None and number in self.steps:
            return [f"step-{number}"]
        if re.search(r"\d", label):
            self.problems.append(
                f"The attempt {attempt} names the step '{label}', which is not a row that the "
                "map shows, written as the row number or as the branch step/<row>-<name>. The "
                "attempt is drawn below the end goal."
            )
        return ["goal"]

    def _attempts(self) -> list[Node]:
        path = self.root / ATTEMPTS
        if not path.is_file():
            return []
        nodes = []
        for number, raw in enumerate(path.read_text().splitlines(), start=1):
            if not raw.strip():
                continue
            try:
                entry = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise MapError(f"{ATTEMPTS} line {number} is not JSON: {exc}") from exc
            evidence = entry.get("evidence") or []
            cited = " ".join(evidence) if isinstance(evidence, list) else str(evidence)
            node = Node(
                f"attempt-{entry.get('id', number)}",
                "attempt",
                _clip(str(entry.get("goal", "")), 160),
                str(entry.get("outcome", "not-verified")),
                question=_clip(str(entry.get("approach", ""))),
                conclusion=_clip(str(entry.get("interpretation", ""))),
                facts=[_clip(str(entry.get("observed", "")))],
                lesson=_clip(str(entry.get("lesson", ""))),
                source=str(ATTEMPTS),
                evidence=self._evidence(cited),
            )
            node.after = self._attempt_step(str(entry.get("id", number)), entry.get("step"))
            if entry.get("supersedes"):
                node.after.append(f"attempt-{entry['supersedes']}")
            nodes.append(node)
        return nodes

    def _evidence(self, text: str) -> list[dict[str, Any]]:
        """Return the cited files and commits of *text*.

        A path with a folder is checked, and marked when it does not exist. A bare file name
        is linked only when exactly one tracked file has that name; otherwise it is a mention
        and is left out.
        """
        found: list[dict[str, Any]] = []
        for token in dict.fromkeys(PATH_TOKEN.findall(text)):
            if "/" in token:
                found.append({"path": token, "exists": (self.root / token).exists()})
                continue
            matches = self._by_name().get(token, [])
            if len(matches) == 1:
                found.append({"path": matches[0], "exists": True})
        for token in dict.fromkeys(COMMIT_TOKEN.findall(text)):
            if self._is_commit(token):
                found.append({"commit": token})
        return found

    def _by_name(self) -> dict[str, list[str]]:
        """Return the tracked files of the repository by file name."""
        if self._names is None:
            self._names = {}
            try:
                done = subprocess.run(
                    ["git", "ls-files"],
                    cwd=self.root,
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                tracked = done.stdout.splitlines() if done.returncode == 0 else []
            except (OSError, subprocess.SubprocessError):
                tracked = []
            for path in tracked:
                self._names.setdefault(Path(path).name, []).append(path)
        return self._names

    def _is_commit(self, token: str) -> bool:
        try:
            done = subprocess.run(
                ["git", "cat-file", "-e", f"{token}^{{commit}}"],
                cwd=self.root,
                capture_output=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        return done.returncode == 0

    def _layout(self) -> None:
        depth: dict[str, int] = {}
        for number in sorted(self.steps):
            node = self.steps[number]
            known = [depth[a] for a in node.after if a in depth]
            depth[node.id] = 1 + max(known) if known else 0
        columns: dict[int, list[Node]] = {}
        for number in sorted(self.steps):
            columns.setdefault(depth[self.steps[number].id], []).append(self.steps[number])
        small = [*self.runs, *self.attempts]
        loose = [n for n in small if n.after[0] not in depth]
        tallest = PAD
        for column, nodes in sorted(columns.items()):
            y = PAD
            for node in nodes:
                node.x, node.y = PAD + column * COLUMN, y
                y += BOX_H + 8
                for pill in small:
                    if pill.after[0] == node.id:
                        pill.x, pill.y = node.x + 14, y
                        y += pill.height + 6
                y += ROW
            tallest = max(tallest, y)
        self.goal.x = PAD + (max(columns, default=-1) + 1) * COLUMN
        self.goal.y = max(PAD, tallest // 2 - BOX_H // 2)
        self.goal.after = [n.id for n in self.steps.values() if not self._has_successor(n.id)]
        y = self.goal.y + BOX_H + 8
        for pill in loose:
            pill.x, pill.y = self.goal.x + 14, y
            y += pill.height + 6
        self.width = self.goal.x + BOX_W + PAD
        self.height = max(tallest, y) + PAD

    def _has_successor(self, node_id: str) -> bool:
        return any(node_id in other.after for other in self.steps.values())

    def nodes(self) -> list[Node]:
        """Return every node: the steps in plan order, the runs, the attempts, the goal."""
        steps = [self.steps[n] for n in sorted(self.steps)]
        return [*steps, *self.runs, *self.attempts, self.goal]

    def missing(self) -> list[tuple[str, str]]:
        """Return each cited path that does not exist, with the node that cites it.

        An attempt entry is never edited, so a wrong path is corrected by a later entry whose
        ``supersedes`` names it (6.2). The page still shows the earlier entry; this check
        reads the correction instead.
        """
        nodes = self.nodes()
        superseded = {
            target
            for node in nodes
            if node.kind == "attempt"
            for target in node.after
            if target.startswith("attempt-")
        }
        return [
            (node.id, item["path"])
            for node in nodes
            if node.id not in superseded
            for item in node.evidence
            if "path" in item and not item["exists"]
        ]


class MapPage:
    """The HTML page of a ``ResearchMap``: an SVG map and a side panel."""

    def __init__(self, research_map: ResearchMap) -> None:
        self.map = research_map

    def _box(self, node: Node) -> str:
        small = node.kind in SMALL
        width, height = BOX_W - 28 if small else BOX_W, node.height
        words, lines, line = node.title.split(), [], ""
        for word in words:
            if len(line) + len(word) > (30 if not small else 22) and line:
                lines.append(line)
                line = ""
            line = f"{line} {word}".strip()
        lines.append(line)
        keep = {"run": 2, "attempt": 1}.get(node.kind, 3)
        if len(lines) > keep:
            lines = lines[:keep]
            lines[-1] = lines[-1].rstrip(" ,.;:") + "…"
        text = "".join(
            f'<tspan x="{node.x + 10}" dy="{0 if i == 0 else 15}">{html.escape(t)}</tspan>'
            for i, t in enumerate(lines)
        )
        top = node.y + (16 if small else 20)
        return (
            f'<g class="node {node.kind} s-{re.sub(r"[^a-z]", "", node.state.lower())}" '
            f'data-id="{html.escape(node.id)}" tabindex="0" role="button">'
            f'<rect x="{node.x}" y="{node.y}" width="{width}" height="{height}" rx="8"/>'
            f'<text x="{node.x + 10}" y="{top}">{text}</text></g>'
        )

    def _edges(self) -> str:
        where = {node.id: node for node in self.map.nodes()}
        paths = []
        for node in self.map.nodes():
            for source_id in node.after:
                source = where.get(source_id)
                if source is None:
                    continue
                if node.kind in SMALL:
                    x1, y1 = source.x + 6, source.y + source.height
                    x2, y2 = node.x, node.y + node.height // 2
                    paths.append(f'<path class="edge thin" d="M{x1},{y1} V{y2} H{x2}"/>')
                    continue
                x1, y1 = source.x + BOX_W, source.y + BOX_H // 2
                x2, y2 = node.x, node.y + BOX_H // 2
                mid = (x1 + x2) // 2
                curve = f"M{x1},{y1} C{mid},{y1} {mid},{y2} {x2},{y2}"
                paths.append(f'<path class="edge" d="{curve}"/>')
        return "".join(paths)

    def render(self, plan_link: bool = False) -> str:
        """Return the page as one HTML document.

        With *plan_link*, the header links to ``plan.html``, the plan at a glance that
        ``tools/plan_map.py`` writes beside this page.
        """
        link = (
            '<nav><a href="plan.html">The plan at a glance: the goal, its parts and every row '
            "→</a></nav>"
            if plan_link
            else ""
        )
        nodes = self.map.nodes()
        data = json.dumps({n.id: n.panel() for n in nodes}).replace("<", "\\u003c")
        steps = list(self.map.steps.values())
        accepted = sum(1 for s in steps if s.state in (*VERDICTS, "dead end"))
        waiting = sum(1 for s in steps if s.state == "awaiting")
        svg = (
            f'<svg viewBox="0 0 {self.map.width} {self.map.height}" width="{self.map.width}" '
            f'height="{self.map.height}" role="img" aria-label="Research map">'
            f"{self._edges()}{''.join(self._box(n) for n in nodes)}</svg>"
        )
        summary = (
            f"The plan has {_count(self.map.planned, 'row')}, and the map shows {len(steps)} "
            f"of them: {accepted} with a result that you accepted and {waiting} with a result "
            f"waiting for you to accept. {_count(len(self.map.runs), 'run')}, "
            f"{_count(len(self.map.attempts), 'recorded attempt')} "
            f"and {_count(len(self.map.missing()), 'cited path')} not found."
        )
        values = {
            "PLANLINK": link,
            "GOAL": html.escape(self.map.goal.question),
            "SUMMARY": html.escape(summary),
            "NOW": self._now(),
            "PROBLEMS": self._problems(),
            "SVG": svg,
            "DATA": data,
        }
        return PLACEHOLDER.sub(lambda m: values[m.group(1)], PAGE.read_text(encoding="utf-8"))

    def _now(self) -> str:
        """Return the box that states what is running, in work, planned and waiting."""
        steps = list(self.map.steps.values())
        groups = (
            ("Running", [n for n in self.map.runs if n.state == "running"]),
            ("In work", [n for n in steps if n.state == "in progress"]),
            ("Waiting for you to accept", [n for n in steps if n.state == "awaiting"]),
            ("Planned runs", [n for n in self.map.runs if n.state == "planned"]),
        )
        rows = "".join(
            f"<li><strong>{name}:</strong> {self._listed(nodes)}</li>"
            for name, nodes in groups
            if nodes
        )
        if not rows and not self.map.effort:
            return ""
        rows = rows or "<li>Nothing is running, in work or waiting for you.</li>"
        as_of = f"<p>{html.escape(self.map.effort)}" if self.map.effort else "<p>"
        if self.map.as_of:
            as_of += f" The last entry about a run is from {html.escape(_when(self.map.as_of))}."
        title = "<h2>What is happening now</h2>"
        return f'<section class="now">{title}<ul>{rows}</ul>{as_of}</p></section>'

    def _listed(self, nodes: list[Node]) -> str:
        """Return the first few nodes as buttons, and how many more the map shows."""
        more = len(nodes) - MAX_LISTED
        tail = f", and {more} more on the map" if more > 0 else ""
        return "; ".join(self._jump(n) for n in nodes[:MAX_LISTED]) + tail

    @staticmethod
    def _jump(node: Node) -> str:
        """Return a button that selects *node* on the map."""
        return (
            f'<button type="button" data-go="{html.escape(node.id)}">'
            f"{html.escape(_clip(node.title, 90))}</button>"
        )

    def _problems(self) -> str:
        """Return the box that names each row or record the map cannot show, or ``""``."""
        if not self.map.problems:
            return ""
        items = "".join(f"<li>{html.escape(p)}</li>" for p in self.map.problems)
        return (
            '<section class="problems"><h2>What this map cannot show</h2><p>The map leaves '
            "out, or cannot read, each row or step record named below. Fix it in the plan or "
            f"in the record, then build the map again.</p><ul>{items}</ul></section>"
        )


def main() -> int:
    """Run the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build", help="write the page").add_argument("--out", type=Path, default=OUT)
    sub.add_parser("check", help="list what the map cannot show and cited paths not found")
    args = parser.parse_args()
    try:
        research_map = ResearchMap(args.root)
    except MapError as exc:
        print(exc, file=sys.stderr)
        return 2
    missing = research_map.missing()
    problems = research_map.problems
    for problem in problems:
        print(f"The map cannot show this: {problem}", file=sys.stderr)
    if args.command == "check":
        for node_id, path in missing:
            print(f"{node_id} cites {path}, which does not exist.", file=sys.stderr)
        print(
            f"{len(problems)} rows or records the map cannot show; "
            f"{len(missing)} cited paths not found."
        )
        return 1 if missing or problems else 0
    out = args.out if args.out.is_absolute() else args.root / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    plan_page = out.with_name("plan.html").is_file()
    out.write_text(MapPage(research_map).render(plan_link=plan_page), encoding="utf-8")
    print(
        f"Wrote {out} with {len(research_map.nodes())} nodes; {len(problems)} rows or records "
        f"it cannot show, listed at the top of the page; {len(missing)} cited paths not found."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
