"""Count the lines that Claude Code loads into every session of a generated project.

Claude Code loads ``CLAUDE.md``, every file that it imports with ``@path``, and every
Markdown file under ``.claude/rules/`` that has no ``paths`` frontmatter, at the start of
each session (https://code.claude.com/docs/en/memory.md). This script generates one
project per domain from the template in the working tree and counts those lines.

Usage: ``python3 diagnostics/rules-on-demand/measure.py <output-folder>``. It needs
``copier`` on PATH and writes nothing outside the output folder.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOMAINS = ("general", "computational-chemistry", "machine-learning")
IMPORT = re.compile(r"^@(\S+)", re.MULTILINE)


@dataclass(frozen=True)
class LoadedText:
    """The always-loaded files of one generated project and their line counts."""

    domain: str
    files: dict[str, int]

    @property
    def total(self) -> int:
        """Return the sum of the line counts."""
        return sum(self.files.values())


class Project:
    """One project generated from the template for a given domain."""

    def __init__(self, folder: Path, domain: str) -> None:
        self.folder = folder
        self.domain = domain

    def generate(self) -> None:
        """Run copier into the folder, with fixed answers and no git tasks."""
        answers = {
            "project_name": "Measure Me",
            "end_goal": "State X is reached at a cost below Y on system Z.",
            "author_name": "A. Author",
            "author_email": "a@example.org",
            "domain": self.domain,
        }
        copier = ["copier"] if shutil.which("copier") else ["uvx", "copier"]
        command = [*copier, "copy", "--trust", "--defaults", "--skip-tasks", "--vcs-ref", "HEAD"]
        for key, value in answers.items():
            command += ["--data", f"{key}={value}"]
        command += [str(ROOT), str(self.folder)]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"copier failed for {self.domain}:\n{result.stderr[-2000:]}")

    def loaded(self) -> LoadedText:
        """Return the files that load at session start, with their line counts."""
        files: dict[str, int] = {}
        claude = self.folder / "CLAUDE.md"
        if claude.is_file():
            files["CLAUDE.md"] = self._lines(claude)
            for target in IMPORT.findall(claude.read_text()):
                path = (self.folder / target).resolve()
                if path.is_file():
                    files[str(path.relative_to(self.folder))] = self._lines(path)
        rules = self.folder / ".claude" / "rules"
        if rules.is_dir():
            for path in sorted(rules.rglob("*.md")):
                if not path.read_text().startswith("---\npaths:"):
                    files[str(path.relative_to(self.folder))] = self._lines(path)
        return LoadedText(self.domain, files)

    @staticmethod
    def _lines(path: Path) -> int:
        return len(path.read_text().splitlines())


def main() -> None:
    """Generate a project per domain and print the always-loaded lines of each."""
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    for domain in DOMAINS:
        project = Project(out / domain, domain)
        if not (project.folder / "CLAUDE.md").is_file():
            project.generate()
        text = project.loaded()
        print(f"{domain}: {text.total} lines always loaded")
        for name, count in text.files.items():
            print(f"  {count:5d}  {name}")


if __name__ == "__main__":
    main()
