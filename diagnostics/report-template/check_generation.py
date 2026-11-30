#!/usr/bin/env python3
"""Check that every domain generates the report template and the rule that points to it.

The script generates one project per domain from the working tree with Copier. In each
project it checks that ``docs/templates/report.md`` holds the end goal line, the four
headings in order, the exploratory label and the re-evaluation. It also checks that
``.claude/rules/writing-style.md`` has section 7, which points to that file, and that
``docs/plan/README.md`` holds the log of changes to the end goal below the goal, which
``CLAUDE.md`` refers to. A negative control first runs the same checks on a project with
nine planted defects.

Usage: ``uvx --with copier python diagnostics/report-template/check_generation.py``
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2]
DOMAINS = ("computational-chemistry", "machine-learning", "general")
HEADINGS = ("## Summary", "## Assumptions", "## Findings", "## Next steps")
ANSWERS = {
    "project_name": "Report check",
    "end_goal": "State X is reached at a cost below Y on system Z.",
    "author_name": "A. Author",
    "author_email": "a@example.org",
}


@dataclass
class DomainCheck:
    """Generate one project for a domain and report each check as a line of text."""

    domain: str
    root: Path

    def generate(self) -> None:
        """Run Copier on the working tree, and raise with its error text when it fails."""
        command = ["copier", "copy", "--defaults", "--vcs-ref", "HEAD", "-d", f"domain={self.domain}"]
        for key, value in ANSWERS.items():
            command += ["-d", f"{key}={value}"]
        done = subprocess.run(
            [*command, str(TEMPLATE), str(self.root)], capture_output=True, text=True, check=False
        )
        if done.returncode != 0:
            raise RuntimeError(f"Copier failed for {self.domain}: {done.stderr}")

    def failures(self) -> list[str]:
        """Return one message for each check that fails; an empty list means all passed."""
        problems: list[str] = []
        report = self.root / "docs/templates/report.md"
        if not report.is_file():
            return [f"{report.relative_to(self.root)} is absent"]
        text = report.read_text(encoding="utf-8")
        positions = [text.find(heading) for heading in HEADINGS]
        if -1 in positions:
            missing = [h for h, p in zip(HEADINGS, positions) if p == -1]
            problems.append(f"report.md lacks {missing}")
        elif positions != sorted(positions):
            problems.append("report.md has the four headings in the wrong order")
        if "**End goal:**" not in text:
            problems.append("report.md lacks the end goal line")
        if "re-evaluation against the end goal" not in text:
            problems.append("report.md lacks the re-evaluation in Next steps")
        if '"Exploratory:"' not in text:
            problems.append("report.md lacks the exploratory label")
        rule = (self.root / ".claude/rules/writing-style.md").read_text(encoding="utf-8")
        if "## 7. Shared reports" not in rule:
            problems.append("writing-style.md lacks section 7")
        if "docs/templates/report.md" not in rule:
            problems.append("writing-style.md does not refer to docs/templates/report.md")
        if "Label an exploratory finding" not in rule:
            problems.append("writing-style.md lacks the exploratory label")
        plan = (self.root / "docs/plan/README.md").read_text(encoding="utf-8")
        goal, _, rest = plan.partition("## Changes to the end goal")
        if not rest:
            problems.append("docs/plan/README.md lacks the section Changes to the end goal")
        elif ANSWERS["end_goal"] not in goal or "| Previous wording | New wording |" not in rest:
            problems.append("the goal-change log is not below the end goal, or lacks its table")
        if "Changes to the\nend goal" not in (self.root / "CLAUDE.md").read_text(encoding="utf-8"):
            problems.append("CLAUDE.md does not refer to the goal-change log")
        return problems


def negative_control(tmp: Path) -> int:
    """Run the checks on a project that has nine defects, and return 1 unless all nine are found."""
    root = tmp / "broken"
    (root / "docs/templates").mkdir(parents=True)
    (root / "docs/plan").mkdir(parents=True)
    (root / ".claude/rules").mkdir(parents=True)
    (root / "docs/templates/report.md").write_text("## Summary\n## Findings\n", encoding="utf-8")
    (root / ".claude/rules/writing-style.md").write_text("# Writing Style\n", encoding="utf-8")
    (root / "docs/plan/README.md").write_text("## The end goal\n", encoding="utf-8")
    (root / "CLAUDE.md").write_text("# CLAUDE.md\n", encoding="utf-8")
    problems = DomainCheck("broken", root).failures()
    print(f"negative control: {len(problems)} failure(s) found, expected 9 -> {problems}")
    return 0 if len(problems) == 9 else 1


def main() -> int:
    """Run the checks for every domain, print the result, and return the number of failures."""
    with tempfile.TemporaryDirectory() as tmp:
        failed = negative_control(Path(tmp))
        for domain in DOMAINS:
            check = DomainCheck(domain, Path(tmp) / domain)
            check.generate()
            problems = check.failures()
            failed += len(problems)
            print(f"{domain}: {'pass' if not problems else '; '.join(problems)}")
    print(f"{failed} failure(s) in the negative control and {len(DOMAINS)} domains.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
