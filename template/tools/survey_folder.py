#!/usr/bin/env python3
"""Measure the folder as it was before the template was added, before anyone reads it.

``/onboard`` runs this first. It answers two questions without reading any file in full:
did the folder hold work before the template was added, and is that work small enough to
read completely? A large folder is not read end to end; the user chooses the parts to read.

The folder before the template is the parent of the first commit that added
``.copier-answers.yml``. When that file is not committed yet, it is the last commit. Only
committed files are measured, so a folder that is not a git repository, or that has no
commit, stops here with an instruction.

Standard library only.

Usage
-----
``python3 tools/survey_folder.py [--max-files 200] [--max-lines 20000] [--json]``
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath

ANSWERS_FILE = ".copier-answers.yml"
CODE = {
    ".py",
    ".pyx",
    ".ipynb",
    ".sh",
    ".r",
    ".jl",
    ".c",
    ".h",
    ".cc",
    ".cpp",
    ".hpp",
    ".f",
    ".f90",
    ".rs",
    ".go",
    ".js",
    ".ts",
    ".m",
    ".sql",
    ".nf",
    ".smk",
}
DOCS = {".md", ".rst", ".txt", ".tex", ".org", ".adoc"}
DOC_NAMES = {"readme", "todo", "changelog", "roadmap", "notes", "plan", "handover", "handoff"}
PLAN_FOLDERS = {"plan", "plans", "roadmap", "handover", "handoff"}
MAX_BLOB = 2_000_000


class SurveyError(Exception):
    """The folder cannot be measured from git."""


@dataclass
class Part:
    """The measurements of one top-level entry of the folder."""

    name: str
    code_files: int = 0
    doc_files: int = 0
    other_files: int = 0
    lines: int = 0


@dataclass
class Survey:
    """The measurements of the whole folder, and what they mean for onboarding."""

    commit: str
    existing: bool
    parts: list[Part] = field(default_factory=list)
    plan_documents: list[str] = field(default_factory=list)
    max_files: int = 200
    max_lines: int = 20_000

    @property
    def files(self) -> int:
        """Code and documentation files, the ones that an agent would read."""
        return sum(part.code_files + part.doc_files for part in self.parts)

    @property
    def lines(self) -> int:
        """Lines in the code and documentation files."""
        return sum(part.lines for part in self.parts)

    @property
    def large(self) -> bool:
        """True when the folder is too large to read completely."""
        return self.files > self.max_files or self.lines > self.max_lines

    def report(self) -> str:
        """Return the survey as a table and a recommendation, in plain sentences."""
        if not self.existing:
            return (
                "The folder held no commit before the template was added, so this is a new "
                "project. Onboarding starts with the goal and its parts."
            )
        rows = [
            "| Part | Code files | Documents | Other files | Lines of code and documents |",
            "| --- | --- | --- | --- | --- |",
        ]
        for part in sorted(self.parts, key=lambda p: -p.lines):
            rows.append(
                f"| {part.name} | {part.code_files} | {part.doc_files} | "
                f"{part.other_files} | {part.lines} |"
            )
        lines = [
            f"The folder held work before the template was added (commit {self.commit[:9]}).",
            "",
            *rows,
            "",
            f"Total: {self.files} code and document files, {self.lines} lines.",
        ]
        if self.plan_documents:
            shown = ", ".join(self.plan_documents[:12])
            more = len(self.plan_documents) - 12
            lines.append(
                "Documents that may hold a goal or a roadmap: "
                + shown
                + (f", and {more} more." if more > 0 else ".")
            )
        if self.large:
            lines.append(
                f"This is more than {self.max_files} files or {self.max_lines} lines, so it is "
                "too large to read completely. Ask the user which parts to read."
            )
        else:
            lines.append("This is small enough to read completely.")
        return "\n".join(lines)


class FolderSurvey:
    """Measures the committed tree of a git repository."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def _git(self, *args: str, data: bytes | None = None) -> bytes:
        done = subprocess.run(
            ["git", *args], cwd=self.root, input=data, capture_output=True, check=False
        )
        if done.returncode != 0:
            message = done.stderr.decode(errors="replace").strip()
            raise SurveyError(f"git {' '.join(args)} failed: {message}")
        return done.stdout

    def _baseline(self) -> tuple[str, bool]:
        """Return the commit to measure and whether the folder held work before the template."""
        try:
            self._git("rev-parse", "--git-dir")
        except SurveyError as exc:
            raise SurveyError(
                "This folder is not a git repository. Commit the existing work first "
                "(git init, git add, git commit), then add the template on a branch."
            ) from exc
        try:
            head = self._git("rev-parse", "--verify", "HEAD").decode().strip()
        except SurveyError as exc:
            raise SurveyError(
                "The repository has no commit. Commit the existing work first."
            ) from exc
        added = (
            self._git("log", "--diff-filter=A", "--format=%H", "--reverse", "--", ANSWERS_FILE)
            .decode()
            .split()
        )
        if not added:
            return head, True
        try:
            parent = self._git("rev-parse", "--verify", f"{added[0]}^").decode().strip()
        except SurveyError:
            return added[0], False
        return parent, True

    def run(self, max_files: int, max_lines: int) -> Survey:
        """Measure the folder and return the survey."""
        commit, existing = self._baseline()
        survey = Survey(commit, existing, max_files=max_files, max_lines=max_lines)
        if not existing:
            return survey
        parts: dict[str, Part] = defaultdict(lambda: Part(""))
        to_count: list[tuple[str, str]] = []
        listing = self._git("ls-tree", "-r", "-l", "-z", commit).split(b"\0")
        for entry in filter(None, listing):
            meta, path = entry.decode(errors="replace").split("\t", 1)
            _mode, kind, blob, size = meta.split()
            if kind != "blob":
                continue
            pure = PurePosixPath(path)
            top = pure.parts[0] if len(pure.parts) > 1 else "(top level)"
            part = parts[top]
            part.name = top
            suffix = pure.suffix.lower()
            stem = pure.stem.lower()
            if suffix in CODE:
                part.code_files += 1
            elif suffix in DOCS or stem in DOC_NAMES:
                part.doc_files += 1
                folders = {name.lower() for name in pure.parts[:-1]}
                if (
                    stem in DOC_NAMES
                    or "plan" in stem
                    or "roadmap" in stem
                    or folders & PLAN_FOLDERS
                ):
                    survey.plan_documents.append(path)
            else:
                part.other_files += 1
                continue
            if size != "-" and int(size) <= MAX_BLOB:
                to_count.append((top, blob))
        for top, count in self._count_lines(to_count).items():
            parts[top].lines += count
        survey.parts = list(parts.values())
        survey.plan_documents.sort(key=lambda path: (path.count("/"), path))
        return survey

    def _count_lines(self, blobs: list[tuple[str, str]]) -> dict[str, int]:
        if not blobs:
            return {}
        request = "".join(f"{blob}\n" for _top, blob in blobs).encode()
        out = self._git("cat-file", "--batch", data=request)
        counts: dict[str, int] = defaultdict(int)
        position = 0
        for top, _blob in blobs:
            header_end = out.index(b"\n", position)
            size = int(out[position:header_end].split()[2])
            body = out[header_end + 1 : header_end + 1 + size]
            position = header_end + 1 + size + 1
            if b"\0" not in body[:8000]:
                counts[top] += body.count(b"\n") + (0 if body.endswith(b"\n") or not body else 1)
        return counts


def main() -> int:
    """Run the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--max-files", type=int, default=200)
    parser.add_argument("--max-lines", type=int, default=20_000)
    parser.add_argument("--json", action="store_true", help="print the survey as JSON")
    args = parser.parse_args()
    try:
        survey = FolderSurvey(args.root).run(args.max_files, args.max_lines)
    except SurveyError as exc:
        print(exc, file=sys.stderr)
        return 2
    if args.json:
        data = asdict(survey) | {
            "files": survey.files,
            "lines": survey.lines,
            "large": survey.large,
        }
        print(json.dumps(data, indent=1))
    else:
        print(survey.report())
    return 0


if __name__ == "__main__":
    sys.exit(main())
