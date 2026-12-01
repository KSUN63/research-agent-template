#!/usr/bin/env python3
"""Build, check and refresh research-notebook entries from the files of a generated project.

Prototype of plan steps C2 and C3 (second version, after two agents wrote the first entries).
A notebook entry has a summary and eight sections (see ``format.md``). The generated blocks
come from the project's committed files: the step record as last committed, the end goal in
``CLAUDE.md`` at the commit that closed the record, the plan row, the data manifest, the run
ledger and git. Each generated block sits between ``<!-- generated:<name> -->`` and
``<!-- /generated -->``. The agent writes everything outside those blocks.

Usage
-----
``python3 notebook.py skeleton <project> <step> <out_dir>``
    Write a new entry with its generated blocks and marked places for the agent.
``python3 notebook.py refresh <project> <out_dir>``
    Rewrite the generated blocks of every entry and keep the agent's text.
``python3 notebook.py check <project> <out_dir>``
    Fail when a generated block differs from its source, a cited run is not in the ledger,
    or a place for the agent's text is still empty.
``python3 notebook.py index <project> <out_dir>``
    Write ``README.md`` in ``out_dir``: the end goal and every entry with its verdict.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

sys.dont_write_bytecode = True  # importing the project's tool must not write into the project

AGENT = "<!-- AGENT: {} -->"
AGENT_MARK = re.compile(r"<!-- AGENT:")
BLOCK = re.compile(r"<!-- generated:(\w+) -->\n(.*?)<!-- /generated -->", re.DOTALL)
CODE_SPAN = re.compile(r"```.*?```|`[^`\n]*`", re.DOTALL)
RUN_CITATION = re.compile(r"\[run ([^\]\s]+)\]")
UNSET = "—"


class NotebookError(RuntimeError):
    """A project file that the notebook needs is missing or unreadable."""


@dataclass(frozen=True)
class Project:
    """Read-only access to the committed files of one generated project."""

    root: Path

    def __post_init__(self) -> None:
        if not (self.root / "docs/plan/steps").is_dir():
            raise NotebookError(f"{self.root} has no docs/plan/steps/; is it a generated project?")

    def git(self, *args: str) -> str:
        """Return the output of a read-only git command in the project, or ``""``."""
        result = subprocess.run(
            ["git", "-C", str(self.root), *args], capture_output=True, text=True, check=False
        )
        return result.stdout.strip() if result.returncode == 0 else ""

    def tool(self) -> ModuleType:
        """Import the project's own ``tools/step_record.py``, so the format is the project's."""
        path = self.root / "tools/step_record.py"
        spec = importlib.util.spec_from_file_location("project_step_record", path)
        if spec is None or spec.loader is None:
            raise NotebookError(f"cannot import {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module

    def record_path(self, number: int) -> str:
        """Return the path of the record of step *number*, relative to the project."""
        listed = self.git("log", "--all", "--format=", "--name-only", "--", "docs/plan/steps/")
        names = sorted({n for n in listed.splitlines() if Path(n).name.startswith(f"{number:02d}-")})
        if not names:
            raise NotebookError(f"no committed record of step {number} in docs/plan/steps/")
        return names[0]

    def committed(self, rel: str, ref: str = "") -> str:
        """Return a file as last committed on any branch (or at *ref*), never the working tree."""
        ref = ref or self.git("log", "--all", "-1", "--format=%H", "--", rel)
        text = self.git("show", f"{ref}:{rel}") if ref else ""
        if not text:
            raise NotebookError(f"{rel} is not committed")
        return text + "\n"

    def closing_commit(self, rel: str) -> str:
        """Return the commit that set ``Plan reviewed by``, or ``""`` while the record is open."""
        commits = self.git("log", "--all", "--format=%h", "-S", f"Plan reviewed by: {UNSET}", "--", rel)
        found = commits.splitlines()
        return found[0] if len(found) >= 2 else ""

    def end_goal(self, ref: str) -> str:
        """Return the end-goal sentence from ``CLAUDE.md`` at *ref*."""
        text = self.committed("CLAUDE.md", ref)
        match = re.search(r"^## The end goal\s*\n+>\s*(.+?)\n\n", text, re.MULTILINE | re.DOTALL)
        if not match:
            raise NotebookError("no end goal found in CLAUDE.md")
        return " ".join(match.group(1).split())

    def plan_row(self, number: int, ref: str) -> str:
        """Return the step sentence of plan row *number* in ``docs/plan/PLAN.md`` at *ref*."""
        for line in self.committed("docs/plan/PLAN.md", ref).splitlines():
            cells = [c.strip() for c in line.split("|")]
            if len(cells) > 3 and cells[1] == str(number):
                return cells[2]
        return "not found in PLAN.md"

    def ledger_rows(self) -> dict[str, dict]:
        """Return every ledger row under ``runs/``, keyed by ``row_id``."""
        rows: dict[str, dict] = {}
        for path in sorted((self.root / "runs").rglob("*.jsonl")):
            for line in path.read_text().splitlines():
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(row, dict) and "row_id" in row:
                    rows[str(row["row_id"])] = row
        return rows

    def data_named_in(self, text: str) -> list[dict]:
        """Return the manifest entries whose path the record names."""
        path = self.root / "data/manifest.jsonl"
        if not path.exists():
            return []
        entries = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        return [e for e in entries if str(e.get("path", "")) in text]


class Entry:
    """The generated blocks of one entry, computed from the project."""

    def __init__(self, project: Project, number: int) -> None:
        self.project = project
        self.number = number
        self.rel = project.record_path(number)
        self.text = project.committed(self.rel)
        self.record = project.tool().StepRecord(Path(self.rel).name, self.text)
        self.closed_at = project.closing_commit(self.rel)
        self.ref = self.closed_at or project.git("log", "--all", "-1", "--format=%h", "--", self.rel)

    @property
    def title(self) -> str:
        """Return the title of the record without the step number."""
        return self.text.split("\n", 1)[0].split(":", 1)[-1].strip()

    def blocks(self) -> dict[str, str]:
        """Return every generated block by name."""
        return {
            "header": self._header(),
            "question": self._question(),
            "verdict": f"Verdict: **{self.record.verdict or 'not set'}** (from the step record).\n\n" + self._assumptions(),
            "consequence": self._quote(self.record.section("Consequence for the plan")),
        }

    def _header(self) -> str:
        record = self.record
        data = self.project.data_named_in(self.text)
        data_text = "; ".join(f"`{d['path']}`, SHA-256 `{str(d.get('sha256'))[:16]}…`" for d in data)
        first = self.project.git("log", "--all", "--reverse", "--format=%h of %ad", "--date=short", "--", self.rel)
        rows = [
            ("End goal", self.project.end_goal(self.ref)),
            ("Plan row", f"{self.number}: {self.project.plan_row(self.number, self.ref)}"),
            ("Step record", f"`{self.rel}`, first committed in {first.splitlines()[0] if first else '—'}"),
            ("State", record.state),
            ("Approved", f"{record.field('Approved by') or 'not approved'}; registration hash `{record.registration_hash()}`"),
            ("Accepted", record.field("Plan reviewed by") or "not accepted"),
            ("Code version", f"`{self.closed_at}`, the commit that closed the record" if self.closed_at else "not closed"),
            ("Data named in the record", data_text or "none"),
            ("Verdict", f"`{record.verdict or 'not set'}`"),
        ]
        return "| Field | Value |\n| --- | --- |\n" + "".join(f"| {k} | {v} |\n" for k, v in rows)

    def _question(self) -> str:
        record = self.record
        return "\n".join(
            [
                f"The full registration (investigation, assumptions and expectation) is in `{self.rel}`, "
                f"locked under hash `{record.registration_hash()}`. Its expected outcome and the "
                "meaning of each outcome are quoted here word for word.",
                "",
                "**Expected outcome**",
                "",
                self._quote(record.part("Expected outcome")),
                "**What each outcome will mean**",
                "",
                self._quote(record.part("What each outcome will mean")),
            ]
        )

    def _assumptions(self) -> str:
        """Return the assumption table of the record's analysis, or the registered labels."""
        analysis = self.record.section("Analysis")
        table = re.search(r"^(\| *Assumption *\|.*\n(?:\|.*\n)+)", analysis, re.MULTILINE)
        if table:
            return "The state of each assumption, as the record's analysis gives it:\n\n" + table.group(1) + "\n"
        labels = re.findall(r"^- \*\*(A\d+)\.?\*\*\s*(.+)$", self.record.part("Assumptions"), re.MULTILINE)
        rows = "".join(f"| {a} | {t.split('. ')[0].rstrip('.')} | not stated in the record |\n" for a, t in labels)
        return "| Assumption | Registered as | State |\n| --- | --- | --- |\n" + rows + "\n" if rows else ""

    @staticmethod
    def _quote(text: str) -> str:
        body = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).strip()
        return "".join(f"> {line}".rstrip() + "\n" for line in body.splitlines()) + "\n"


class Notebook:
    """The entries in one folder: write, refresh, check and index them."""

    SECTIONS = (
        ("Summary", "agent", "three to five sentences: the question, what was done, the verdict with its main number, and what it means for the end goal"),
        ("1. Header", "header", ""),
        ("2. Question and expectation", "question", ""),
        ("3. Method as run", "agent", "the commands in order, the job scripts, the parameters, and each **Deviation:**"),
        ("4. Results", "agent", "tables and figures; cite each number as [run <row id>], a log path or the command that prints it"),
        ("5. Analysis", "verdict", "the reason for the verdict in one or two sentences, any assumption whose state needs more than the table says, and what the result does not show"),
        ("6. Exploratory analyses", "agent", "work that the registration did not name, each item starting 'Exploratory:'"),
        ("7. Consequence for the plan", "consequence", "the status of each proposal, then the re-evaluation against the end goal"),
        ("8. Open questions", "agent", "each question with what would answer it"),
    )

    def __init__(self, project: Project, folder: Path) -> None:
        self.project = project
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)

    def entries(self) -> list[Path]:
        """Return the entry files, in step order."""
        return sorted(p for p in self.folder.glob("[0-9]*.md") if re.fullmatch(r"\d{2,}-[a-z0-9-]+\.md", p.name))

    def skeleton(self, number: int) -> Path:
        """Write a new entry for step *number* and return its path."""
        entry = Entry(self.project, number)
        blocks = entry.blocks()
        lines = [f"# Notebook entry {number:02d}: {entry.title}", ""]
        for heading, kind, prompt in self.SECTIONS:
            lines += [f"## {heading}", ""]
            if kind != "agent":
                lines += [f"<!-- generated:{kind} -->\n{blocks[kind]}<!-- /generated -->"]
            if prompt:
                lines += [AGENT.format(prompt), ""]
        path = self.folder / Path(entry.rel).name
        path.write_text("\n".join(lines))
        return path

    def refresh(self, path: Path) -> list[str]:
        """Rewrite the generated blocks of *path*; return the names of the blocks it lacks."""
        blocks = Entry(self.project, self._number(path)).blocks()
        text = path.read_text()
        present = {m.group(1) for m in BLOCK.finditer(text)}
        text = BLOCK.sub(lambda m: f"<!-- generated:{m.group(1)} -->\n{blocks[m.group(1)]}<!-- /generated -->", text)
        path.write_text(text)
        return [name for name in blocks if name not in present]

    def problems(self, path: Path) -> list[str]:
        """Return every problem of one entry, or an empty list."""
        blocks = Entry(self.project, self._number(path)).blocks()
        text = path.read_text()
        seen = {m.group(1): m.group(2) for m in BLOCK.finditer(text)}
        found = [
            f"the generated block '{name}' is missing" if name not in seen
            else f"the generated block '{name}' differs from its source"
            for name, expected in blocks.items()
            if seen.get(name) != expected
        ]
        runs = self.project.ledger_rows()
        found += [f"[run {run}] is cited but is not in the ledger" for run in RUN_CITATION.findall(CODE_SPAN.sub("", text)) if run not in runs]
        if AGENT_MARK.search(text):
            found.append("a place for the agent's text is still empty")
        return found

    def index(self) -> Path:
        """Write the index of the notebook and return its path."""
        rows = []
        for path in self.entries():
            entry = Entry(self.project, self._number(path))
            rows.append(f"| [{path.stem}]({path.name}) | {entry.title} | {entry.record.state} | {entry.record.verdict or '—'} |")
        goal = self.project.end_goal(self.project.git("rev-parse", "HEAD"))
        lines = ["# Research notebook", "", f"**End goal:** {goal}", "", "| Entry | Step | State | Verdict |", "| --- | --- | --- | --- |", *rows, ""]
        out = self.folder / "README.md"
        out.write_text("\n".join(lines))
        return out

    @staticmethod
    def _number(path: Path) -> int:
        return int(path.name.split("-", 1)[0])


def main() -> int:
    """Run one command of the prototype."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("skeleton", "refresh", "check", "index"):
        p = sub.add_parser(name)
        p.add_argument("project", type=Path)
        if name == "skeleton":
            p.add_argument("step", type=int)
        p.add_argument("out_dir", type=Path)
    args = parser.parse_args()
    try:
        book = Notebook(Project(args.project.resolve()), args.out_dir)
        if args.cmd == "skeleton":
            print(f"wrote {book.skeleton(args.step)}")
        elif args.cmd == "refresh":
            for path in book.entries():
                missing = book.refresh(path)
                print(f"{path.name}: refreshed" + (f"; it has no block for {', '.join(missing)}" if missing else ""))
        elif args.cmd == "index":
            print(f"wrote {book.index()}")
        else:
            failed = 0
            for path in book.entries():
                for problem in book.problems(path):
                    print(f"{path.name}: {problem}")
                    failed += 1
            print(f"{failed} problem(s)")
            return 1 if failed else 0
        return 0
    except NotebookError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
