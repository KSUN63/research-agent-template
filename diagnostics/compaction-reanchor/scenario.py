"""Show what the SessionStart hook adds after each compaction in a generated project.

The script generates one project from the template in the working tree, puts it in the
implementation phase with one approved step record in work, two attempts that did not work
and one open decision, and then runs ``.claude/hooks/session_start.py`` as Claude Code runs
it: once at a startup, twice after a compaction in the same session, and once after a
compaction in a fresh session. It prints what the hook added each time and the file that
counts the compactions.

Usage: ``python3 diagnostics/compaction-reanchor/scenario.py <output-folder>``. It needs
``copier`` on PATH, or ``uvx``, and writes nothing outside the output folder.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STEP = "docs/plan/steps/02-first-unit.md"
FILLED = {
    "### Investigation\n\nTODO": "### Investigation\n\nRun the method on the 12 inputs of the "
    "shipped test set and record one ledger row per input.",
    "### Assumptions\n\nTODO": "### Assumptions\n\nA1. The reference values use the units "
    "that the frozen config states.",
    "### Expected outcome\n\nTODO": "### Expected outcome\n\nAt least 10 of 12 inputs end "
    "within the tolerance of the frozen config.",
    "| As expected | TODO | TODO |": "| As expected | The unit works | Row 3 starts |",
    "| Contrary to the expectation | TODO | TODO |": (
        "| Contrary to the expectation | The unit is wrong | Row 3 waits |"
    ),
    "| Undecided | TODO | TODO |": "| Undecided | Too few inputs ran | Run all 12 again |",
    "| Budget | TODO | The bound is reached |": "| Budget | 2 CPU hours | The bound is reached |",
    "| TODO | TODO | TODO |": "| The order of the inputs | Any order | An input outside the set |",
}
ATTEMPTS = [
    {
        "id": "a-001",
        "goal": "Run the method with the default settings on all 12 inputs",
        "outcome": "failed",
        "lesson": "The default step size diverges on 3 of 12 inputs; start from a smaller step.",
    },
    {
        "id": "a-002",
        "goal": "Reuse the cached intermediate files from the earlier run",
        "outcome": "abandoned",
        "lesson": "The cache was written by an older version of the code; rebuild it.",
    },
]
DECISION = "| May row 2 drop the 2 inputs that the reference set marks uncertain? | 2 | Row 3 | — |"


class Scenario:
    """One generated project in which the hook runs through the compactions."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def run(self, *command: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        """Run *command* in the project and return its result."""
        done = subprocess.run(command, cwd=self.folder, capture_output=True, text=True)
        if check and done.returncode != 0:
            raise RuntimeError(f"{' '.join(command)} failed:\n{done.stdout}\n{done.stderr}")
        return done

    def generate(self) -> None:
        """Generate the project from the working tree, with fixed answers and no git tasks."""
        copier = ["copier"] if shutil.which("copier") else ["uvx", "copier"]
        answers = {
            "project_name": "Compaction Check",
            "end_goal": "State X is reached at a cost below Y on system Z.",
            "author_name": "A. Author",
            "author_email": "a@example.org",
        }
        command = [*copier, "copy", "--trust", "--defaults", "--skip-tasks", "--vcs-ref", "HEAD"]
        for key, value in answers.items():
            command += ["--data", f"{key}={value}"]
        done = subprocess.run(
            [*command, str(ROOT), str(self.folder)], capture_output=True, text=True
        )
        if done.returncode != 0:
            raise RuntimeError(f"copier failed:\n{done.stderr}")
        self.run("git", "init", "-q")

    def prepare(self) -> None:
        """Put the project in the implementation phase with one approved record in work."""
        local = self.folder / ".local"
        local.mkdir(exist_ok=True)
        filled = self.run(sys.executable, "tools/environment.py", "template")
        (local / "environment.json").write_text(filled.stdout)
        plan = self.folder / "docs" / "plan" / "PLAN.md"
        text = plan.read_text().replace("Status: draft", "Status: approved", 1)
        header = "| Decision | Blocks step | Needed by | Answer |\n| --- | --- | --- | --- |\n"
        plan.write_text(text.replace(header, header + DECISION + "\n", 1))
        self.run(
            sys.executable,
            "tools/step_record.py",
            "new",
            "2",
            "first-unit",
            "--title",
            "One unit runs from input to ledger row",
        )
        record = self.folder / STEP
        body = record.read_text()
        for old, new in FILLED.items():
            body = body.replace(old, new, 1)
        record.write_text(body)
        self.run(sys.executable, "tools/step_record.py", "approve", "2", "--by", "A. Author")
        lines = "".join(json.dumps(entry) + "\n" for entry in ATTEMPTS)
        (self.folder / "memory" / "attempts.jsonl").write_text(lines)

    def hook(self, source: str, session: str) -> str:
        """Run the SessionStart hook as Claude Code runs it and return the added context."""
        event = {"hook_event_name": "SessionStart", "source": source, "session_id": session}
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.folder)}
        done = subprocess.run(
            [sys.executable, ".claude/hooks/session_start.py"],
            input=json.dumps(event),
            cwd=self.folder,
            env=env,
            capture_output=True,
            text=True,
        )
        if done.returncode != 0:
            raise RuntimeError(f"the hook failed:\n{done.stderr}")
        return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]


def main() -> None:
    """Generate the project, run the four events and print what the hook added."""
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    folder = Path(sys.argv[1]).resolve() / "project"
    if folder.exists():
        shutil.rmtree(folder)
    scenario = Scenario(folder)
    scenario.generate()
    scenario.prepare()
    for title, source, session in (
        ("A startup", "startup", "session-1"),
        ("The first compaction", "compact", "session-1"),
        ("The second compaction in the same session", "compact", "session-1"),
        ("The first compaction of a fresh session", "compact", "session-2"),
    ):
        text = scenario.hook(source, session)
        start = text.find("The conversation was compacted")
        print(f"===== {title} (source {source}, {len(text)} characters in all) =====")
        print(text[start:] if start >= 0 else "(nothing about the compaction is added)")
        print()
    print("===== .local/compactions.json =====")
    print((folder / ".local" / "compactions.json").read_text())


if __name__ == "__main__":
    main()
