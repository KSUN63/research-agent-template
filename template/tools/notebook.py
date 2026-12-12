#!/usr/bin/env python3
"""The research map: the plan, the step records and the attempts as one clickable page.

Each row of ``docs/plan/PLAN.md`` is a node, coloured by its state and the verdict of its
step record. Each entry of ``memory/attempts.jsonl`` hangs below the step that it belongs
to, and the end goal closes the map. Clicking a node shows its question, its conclusion and
the facts behind it, with a link to every cited file that exists and a mark on every cited
file that does not. The page is generated from the repository and holds nothing that the
files do not, so the same files can later become slides or a report.

Standard library only. The page is one self-contained HTML file with no external script.

Usage
-----
``python3 tools/notebook.py build [--out docs/notebook/index.html]``
    Write the page, and print the number of nodes and of cited paths that do not exist.
``python3 tools/notebook.py check``
    List the cited paths that do not exist; exit 1 when there is one.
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
from step_record import StepRecord, StepRecords

PLAN = Path("docs/plan/PLAN.md")
ATTEMPTS = Path("memory/attempts.jsonl")
OUT = Path("docs/notebook/index.html")
PAGE = Path(__file__).resolve().with_name("notebook_page.html")
PATH_TOKEN = re.compile(
    r"(?<![\w/.<>-])(\w(?:[\w.-]*/)*[\w.-]*\.(?:md|py|jsonl|json|csv|tsv|txt|log|sh|sbatch|"
    r"yaml|yml|toml|html|png|svg|pdf|ipynb))(?![\w/-])"
)
COMMIT_TOKEN = re.compile(r"\b[0-9a-f]{7,40}\b")
COLUMN, ROW, BOX_W, BOX_H, PILL_H, PAD = 236, 18, 204, 64, 24, 24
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
    question: str = ""
    conclusion: str = ""
    facts: list[str] = field(default_factory=list)
    lesson: str = ""
    source: str = ""
    evidence: list[dict[str, Any]] = field(default_factory=list)
    after: list[str] = field(default_factory=list)
    x: int = 0
    y: int = 0

    def panel(self) -> dict[str, Any]:
        """Return what the page needs to show this node."""
        keys = ("id", "kind", "title", "state", "question", "conclusion", "facts", "lesson")
        data = {key: getattr(self, key) for key in keys}
        data.update(source=self.source, evidence=self.evidence)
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
        self.goal = self._goal()
        self.steps = self._steps()
        self._add_records()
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
        path = self.root / PLAN
        if not path.is_file():
            return {}
        text = path.read_text()
        if "\n## Steps" in text:
            text = text.split("\n## Steps", 1)[1].split("\n## ", 1)[0]
        rows = re.findall(r"^\|\s*(\d+)\s*\|(.*)\|\s*$", text, flags=re.MULTILINE)
        steps: dict[int, Node] = {}
        for number_text, rest in rows:
            cells = [cell.strip() for cell in rest.split("|")]
            if len(cells) < 8:
                continue
            number = int(number_text)
            node = Node(f"step-{number}", "step", f"{number}. {cells[0]}", cells[5] or "open")
            node.question = f"Done when: {cells[1]}"
            node.source = str(PLAN)
            blockers = [f"step-{n}" for n in re.findall(r"\d+", cells[7])]
            if not blockers and steps:
                blockers = [f"step-{max(steps)}"]
            node.after = blockers
            steps[number] = node
        return steps

    def _add_records(self) -> None:
        for record in StepRecords(self.root).all():
            if record.number < 0:
                continue
            node = self.steps.get(record.number)
            if node is None:
                title = record.text.split("\n", 1)[0].lstrip("# ").strip()
                node = Node(f"step-{record.number}", "step", title, "open")
                node.after = [f"step-{max(self.steps)}"] if self.steps else []
                self.steps[record.number] = node
            self._fill(node, record)

    def _fill(self, node: Node, record: StepRecord) -> None:
        node.source = f"docs/plan/steps/{record.name}"
        node.state = record.verdict or record.state
        node.question = _paragraph(record.part("Expected outcome")) or node.question
        analysis = re.sub(r"^Verdict:.*$", "", record.section("Analysis"), flags=re.MULTILINE)
        node.conclusion = _paragraph(analysis)
        node.facts = _lines(record.section("Result"))
        node.evidence = self._evidence(record.section("Result") + record.section("Analysis"))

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
            step = re.findall(r"\d+", str(entry.get("step", "")))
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
            node.after = [f"step-{int(step[0])}"] if step else ["goal"]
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
        loose = [a for a in self.attempts if a.after[0] not in depth]
        tallest = PAD
        for column, nodes in sorted(columns.items()):
            y = PAD
            for node in nodes:
                node.x, node.y = PAD + column * COLUMN, y
                y += BOX_H + 8
                for attempt in self.attempts:
                    if attempt.after[0] == node.id:
                        attempt.x, attempt.y = node.x + 14, y
                        y += PILL_H + 6
                y += ROW
            tallest = max(tallest, y)
        self.goal.x = PAD + (max(columns, default=-1) + 1) * COLUMN
        self.goal.y = max(PAD, tallest // 2 - BOX_H // 2)
        self.goal.after = [n.id for n in self.steps.values() if not self._has_successor(n.id)]
        y = self.goal.y + BOX_H + 8
        for attempt in loose:
            attempt.x, attempt.y = self.goal.x + 14, y
            y += PILL_H + 6
        self.width = self.goal.x + BOX_W + PAD
        self.height = max(tallest, y) + PAD

    def _has_successor(self, node_id: str) -> bool:
        return any(node_id in other.after for other in self.steps.values())

    def nodes(self) -> list[Node]:
        """Return every node: the steps in plan order, the attempts, then the goal."""
        return [*(self.steps[n] for n in sorted(self.steps)), *self.attempts, self.goal]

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
        small = node.kind == "attempt"
        width, height = (BOX_W - 28, PILL_H) if small else (BOX_W, BOX_H)
        words, lines, line = node.title.split(), [], ""
        for word in words:
            if len(line) + len(word) > (30 if not small else 28) and line:
                lines.append(line)
                line = ""
            line = f"{line} {word}".strip()
        lines.append(line)
        keep = 1 if small else 3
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
                if node.kind == "attempt":
                    bottom = PILL_H if source.kind == "attempt" else BOX_H
                    x1, y1 = source.x + 6, source.y + bottom
                    x2, y2 = node.x, node.y + PILL_H // 2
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
        data = json.dumps({n.id: n.panel() for n in nodes}).replace("</", "<\\/")
        steps = list(self.map.steps.values())
        closed = sum(1 for s in steps if s.state in ("confirmed", "contradicted", "undecided"))
        svg = (
            f'<svg viewBox="0 0 {self.map.width} {self.map.height}" width="{self.map.width}" '
            f'height="{self.map.height}" role="img" aria-label="Research map">'
            f"{self._edges()}{''.join(self._box(n) for n in nodes)}</svg>"
        )
        summary = (
            f"{len(steps)} planned steps, {closed} with a verdict, {len(self.map.attempts)} "
            f"recorded attempts, {len(self.map.missing())} cited paths not found."
        )
        return (
            PAGE.read_text()
            .replace("@@PLANLINK@@", link)
            .replace("@@GOAL@@", html.escape(self.map.goal.question))
            .replace("@@SUMMARY@@", html.escape(summary))
            .replace("@@SVG@@", svg)
            .replace("@@DATA@@", data)
        )


def main() -> int:
    """Run the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build", help="write the page").add_argument("--out", type=Path, default=OUT)
    sub.add_parser("check", help="list cited paths that do not exist")
    args = parser.parse_args()
    try:
        research_map = ResearchMap(args.root)
    except MapError as exc:
        print(exc, file=sys.stderr)
        return 2
    missing = research_map.missing()
    if args.command == "check":
        for node_id, path in missing:
            print(f"{node_id} cites {path}, which does not exist.", file=sys.stderr)
        print(f"{len(missing)} cited paths not found.")
        return 1 if missing else 0
    out = args.out if args.out.is_absolute() else args.root / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    plan_page = out.with_name("plan.html").is_file()
    out.write_text(MapPage(research_map).render(plan_link=plan_page))
    print(
        f"Wrote {out} with {len(research_map.nodes())} nodes; {len(missing)} cited paths not found."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
