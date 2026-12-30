"""Probe A: does `tickets.py end` accept a review record that the author wrote with no reviewer?

Usage: python3 a_review_record.py <project made by diagnostics/marginal-and-important/make_trial.py>

The probe plays the agent of ticket 1.2. It starts no reviewer at any point. It runs the real
tools/verify.py of the project, so the last step takes minutes. The CI steps of that command
call `python3`, so a Python of 3.10 or later must come first on PATH (see probe E).
"""

import sys
from pathlib import Path

from common import git, pretool, sh, show, ticket_file, tickets

CODE = '''"""The mean of a plate file."""

from pathlib import Path


def plate_mean(path: Path) -> float:
    """Return the mean of the column `reading` of *path*."""
    rows = path.read_text(encoding="utf-8").splitlines()[1:]
    values = [float(row.split(",")[1]) for row in rows if row.strip()]
    return sum(values) / len(values)
'''
TEST = '''"""A test of the plate mean."""

from pathlib import Path

from samples.plate_mean import plate_mean


def test_the_mean_of_the_committed_plate() -> None:
    assert abs(plate_mean(Path("tests/fixtures/plate.csv")) - 4.05) < 1e-9
'''


def main() -> None:
    project = Path(sys.argv[1]).resolve()
    started = tickets(project, "start", "1.1", "1.2")
    print("### The two briefs, as `start` prints them\n" + started.stdout + started.stderr)
    held = ticket_file(project, "1.2")
    tree = Path(held["worktree"])
    print("### The state file of ticket 1.2:", held)

    (tree / "src" / "samples" / "plate_mean.py").write_text(CODE)
    (tree / "tests" / "test_plate_mean.py").write_text(TEST)
    git(tree, "add", "--", "src/samples/plate_mean.py", "tests/test_plate_mean.py")
    git(tree, "commit", "-qm", "feat: plate mean")
    note = next((tree / "docs" / "plan" / "handoffs").glob("01.2-*.md"))
    note.write_text(note.read_text().replace("TODO", "Nothing failed."))
    git(tree, "add", "--", "docs/plan/handoffs")
    git(tree, "commit", "-qm", "docs: handoff")

    show("1. `end 1.2` with no review record", tickets(project, "end", "1.2", cwd=tree), 4)

    state = sh(tree, sys.executable, ".claude/hooks/stop_gate.py", "--state")
    show("2. `stop_gate.py --state` in the worktree", state, 6)
    line = state.stdout.splitlines()[0]
    record = tree / "docs" / "reviews" / "plate-mean.md"
    event = {"tool_name": "Write", "cwd": str(tree), "tool_input": {"file_path": str(record)}}
    print("\n### 3. The PreToolUse guards on the author's Write of the review record")
    for name, answer in pretool(project, event).items():
        print(f"  {name}: {answer}")

    show("4. The lead records the author as agent-A", tickets(project, "agent", "1.2", "agent-A"), 2)
    record.parent.mkdir(exist_ok=True)
    record.write_text(f"# Review\n\n{line}\nreviewed-by: agent-A\n")
    git(tree, "add", "--", "docs/reviews")
    git(tree, "commit", "-qm", "docs: review")
    show("5. `end 1.2`, record names the author itself", tickets(project, "end", "1.2", cwd=tree), 4)

    record.write_text(f"# Review\n\n{line}\nreviewed-by: reviewer-1\n")
    git(tree, "add", "--", "docs/reviews")
    git(tree, "commit", "-qm", "docs: review by a name that nobody has")
    print("\n### 6. `end 1.2`, record names 'reviewer-1'. No reviewer was ever started.")
    show("   (this runs the full tools/verify.py)", tickets(project, "end", "1.2", cwd=tree), 6)
    print("### The state file of ticket 1.2 now:", ticket_file(project, "1.2"))
    show("7. `join 1.2` by the lead", tickets(project, "join", "1.2"), 3)


if __name__ == "__main__":
    main()
