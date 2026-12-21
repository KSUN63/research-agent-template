"""Show that each compaction test can fail (rule 4.6 of the generated project).

The script copies ``template/`` into an output folder once per mutation, breaks the hook in
one way, and runs the compaction tests of ``tests/test_hooks.py`` against the broken copy.
Each mutation must make at least one test fail, and the unchanged copy must pass them all.

Usage: ``python3 diagnostics/compaction-reanchor/mutations.py <output-folder>``. It needs
``uvx`` on PATH and writes nothing outside the output folder.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOOK = ".claude/hooks/session_start.py"
SELECT = "compaction or startup_adds or registration"


@dataclass(frozen=True)
class Mutation:
    """One way to break the hook: the text to replace and the text to put in its place."""

    name: str
    old: str
    new: str


MUTATIONS = (
    Mutation("none", "", ""),
    Mutation(
        "the compact branch is never taken",
        'if event.get("source") != "compact" or not in_work:',
        "if True:",
    ),
    Mutation(
        "every source counts as a compaction",
        'if event.get("source") != "compact" or not in_work:',
        "if not in_work:",
    ),
    Mutation(
        "a record that is not in work counts",
        "in_work = records.in_work() if records is not None else []",
        "in_work = records.all() if records is not None else []",
    ),
    Mutation("the handoff never comes", "HANDOFF_AT = 2", "HANDOFF_AT = 99"),
    Mutation("the handoff comes at the first compaction", "HANDOFF_AT = 2", "HANDOFF_AT = 1"),
    Mutation(
        "the count ignores the session",
        'str(event.get("session_id") or "")',
        '""',
    ),
    Mutation("the registration is not cut", "REGISTRATION = 4500", "REGISTRATION = 99999"),
    Mutation(
        "a cut is not named",
        'return f"{text[:keep].rstrip()}\\n[{cut} more characters',
        'return f"{text[:keep].rstrip()}\\n[{cut} more chars',
    ),
    Mutation(
        "open decisions are left out",
        "parts += [self.attempts(), self.decisions()]",
        "parts += [self.attempts()]",
    ),
    Mutation(
        "a record without a registration shows nothing of its plan row",
        "return row.done_when if row else",
        'return "" if row else',
    ),
)


def run(folder: Path, mutation: Mutation) -> tuple[int, list[str]]:
    """Copy the template, apply *mutation*, run the tests; return the exit code and failures."""
    copy = folder / re.sub(r"\W+", "-", mutation.name)
    if copy.exists():
        shutil.rmtree(copy)
    shutil.copytree(ROOT / "template", copy)
    hook = copy / HOOK
    text = hook.read_text()
    if mutation.old:
        if text.count(mutation.old) != 1:
            raise RuntimeError(f"{mutation.name}: the text to replace is not found once")
        hook.write_text(text.replace(mutation.old, mutation.new))
    done = subprocess.run(
        [
            "uvx",
            "--with",
            "pytest",
            "pytest",
            "tests/test_hooks.py",
            "-q",
            "-k",
            SELECT,
            "-p",
            "no:warnings",
        ],
        cwd=copy,
        capture_output=True,
        text=True,
    )
    failed = re.findall(r"^FAILED \S+::(\S+)", done.stdout, flags=re.MULTILINE)
    return done.returncode, failed


def main() -> None:
    """Run every mutation and print which tests each one breaks."""
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    folder = Path(sys.argv[1]).resolve() / "mutations"
    folder.mkdir(parents=True, exist_ok=True)
    caught = True
    for mutation in MUTATIONS:
        code, failed = run(folder, mutation)
        expected = code == 0 if mutation.old == "" else bool(failed)
        caught &= expected
        names = ", ".join(failed) or "no test fails"
        print(f"{'ok  ' if expected else 'MISS'} {mutation.name}: {names}")
    sys.exit(0 if caught else 1)


if __name__ == "__main__":
    main()
