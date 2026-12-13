"""Run the cleanup row 0 of an adopted folder on a generated project, end to end.

The script generates a project from the template, adds the kind of earlier work that an
existing folder brings (old plans, a lint finding, an unformatted file, a type error, a
failing test, a large file), shows that the CI checks refuse it, runs the cleanup that
`/adopt` agrees as row 0, and runs the row's done-condition. It then checks that the
baseline only falls: a new finding fails, a fixed finding fails until `update` writes the
lower count, and a known failing test that starts to pass fails the run.

It runs under any Python 3.9 or later and needs `uvx` (for Copier) and `uv`.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ANSWERS = {
    "project_name": "Verify Me",
    "end_goal": "State X is reached at a cost below Y on system Z.",
    "author_name": "A. Author",
    "author_email": "a@example.org",
}
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.org"]
CI_TESTS = ["uv", "run", "pytest", "-q", "-m", "not compute and not local_data"]
DONE_CONDITION = (
    "python3 tools/archive.py check"
    " && uv run python tools/baseline.py check"
    " && python3 tools/check_large_files.py --all"
    ' && uv run pytest -m "not compute and not local_data" -q'
    " && uv run pre-commit run --all-files"
    ' && grep -q pre-commit "$(git rev-parse --git-path hooks/pre-commit)"'
)
EARLIER_WORK = {
    "notes/plan-v1.md": "# Plan, first version\n\nSuperseded by notes/plan-v2.md.\n",
    "notes/plan-v2.md": "# Plan, second version\n\nThe history is in notes/plan-v1.md.\n",
    "notes/handoff-old.md": "# Handoff\n\nContinue from notes/plan-v2.md.\n",
    "notes/spec.md": "# Input format\n",
    "src/verify_me/legacy.py": (
        "import os\n\n\ndef scale(x: int) -> str:\n    return x * 2\n\n\nvalue={'a':1}\n"
    ),
    "tests/test_legacy.py": (
        "from pathlib import Path\n\nSPEC = Path('notes/spec.md')\n\n\n"
        "def test_spec_exists() -> None:\n    assert SPEC.exists()\n\n\n"
        "def test_scale_doubles() -> None:\n    assert 1 + 1 == 3\n"
    ),
}


class CleanupCheck:
    """Generate a project, add earlier work, run row 0 and record each expectation."""

    def __init__(self, template: Path, work: Path) -> None:
        self.template = template
        self.project = work / "project"
        self.results: list[tuple[str, bool]] = []

    def run(self, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
        """Run one command and print it with its exit code and output."""
        done = subprocess.run(
            args, cwd=cwd or self.project, capture_output=True, text=True, check=False
        )
        print(f"$ {' '.join(args)}\nexit {done.returncode}\n{done.stdout}{done.stderr}")
        return done

    def shell(self, command: str) -> subprocess.CompletedProcess[str]:
        """Run one shell command line in the project."""
        return self.run("bash", "-c", command)

    def expect(self, what: str, ok: bool) -> None:
        """Record one expectation and whether it held."""
        print(f"==> {'PASS' if ok else 'FAIL'}: {what}\n")
        self.results.append((what, ok))

    def generate(self) -> None:
        """Generate the project from the template's working tree and commit it."""
        answers = [item for key, value in ANSWERS.items() for item in ("-d", f"{key}={value}")]
        self.run("uvx", "copier", "copy", "--defaults", "--vcs-ref", "HEAD", *answers,
                 str(self.template), str(self.project), cwd=self.template)  # fmt: skip
        self.run("git", "init", "-q")
        self.run("uv", "sync", "--all-extras", "-q")
        self.run(*GIT, "add", ".")
        self.run(*GIT, "commit", "-qm", "generate")

    def add_earlier_work(self) -> None:
        """Write the files of an existing folder and commit them."""
        for name, text in EARLIER_WORK.items():
            path = self.project / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        (self.project / "results").mkdir()
        (self.project / "results" / "table.csv").write_text("x,y\n" + "1,2\n" * 400_000)
        self.run(*GIT, "add", *EARLIER_WORK, "results/table.csv")
        self.run(*GIT, "commit", "-qm", "earlier work", "--no-verify")

    def before(self) -> None:
        """The CI checks refuse the earlier work."""
        found = self.run("uv", "run", "python", "tools/baseline.py", "check")
        self.expect(
            "before row 0, the baseline check fails on the earlier findings",
            found.returncode == 1
            and "legacy.py F401" in found.stderr
            and "legacy.py unformatted" in found.stderr
            and "legacy.py return-value" in found.stderr,
        )
        self.expect("before row 0, the CI tests fail", self.run(*CI_TESTS).returncode == 1)
        large = self.run("python3", "tools/check_large_files.py", "--all")
        self.expect("before row 0, the large file is refused", large.returncode == 1)

    def row_zero(self) -> None:
        """Run the cleanup of row 0."""
        blocked = self.run("python3", "tools/archive.py", "move", "notes/spec.md",
                           "--why", "docs/plan/PLAN.md")  # fmt: skip
        self.expect(
            "a document that a test cites is not archived",
            blocked.returncode == 1 and "tests/test_legacy.py" in blocked.stderr,
        )
        alone = self.run("python3", "tools/archive.py", "move", "notes/plan-v1.md",
                         "--why", "docs/plan/PLAN.md")  # fmt: skip
        self.expect("a plan that a current note cites is not archived alone",
                    alone.returncode == 1)  # fmt: skip
        moved = self.run("python3", "tools/archive.py", "move", "notes/plan-v1.md",
                         "notes/plan-v2.md", "notes/handoff-old.md",
                         "--why", "docs/plan/PLAN.md")  # fmt: skip
        self.expect("the superseded plans and the handoff move together", moved.returncode == 0)

        failing = ".scratchpad/failing.json"
        self.run(*CI_TESTS, "--known-failures-out", failing)
        init = self.run("uv", "run", "python", "tools/baseline.py", "init",
                        "--failing-tests", failing)  # fmt: skip
        self.expect("the baseline is recorded", init.returncode == 0)
        allow = self.project / ".largefiles-allow"
        allow.write_text(allow.read_text() + "results/table.csv  # the published table\n")
        self.run("uv", "run", "pre-commit", "install")
        self.run(*GIT, "add", ".baseline.json", ".largefiles-allow", "docs/archive")
        self.run(*GIT, "commit", "-qm", "chore: row 0, the cleanup")
        self.expect("the done-condition of row 0 passes", self.shell(DONE_CONDITION).returncode == 0)

    def ratchet(self) -> None:
        """The baseline only falls."""
        legacy = self.project / "src" / "verify_me" / "legacy.py"
        original = legacy.read_text()
        legacy.write_text("import sys\n" + original)
        rose = self.run("uv", "run", "python", "tools/baseline.py", "check")
        self.expect("a new finding fails", rose.returncode == 1 and "F401: 2" in rose.stderr)
        update = self.run("uv", "run", "python", "tools/baseline.py", "update")
        self.expect("update refuses a rise", update.returncode == 1)

        legacy.write_text(original.replace("import os\n\n\n", ""))
        fell = self.run("uv", "run", "python", "tools/baseline.py", "check")
        self.expect("a fixed finding fails until it is written back",
                    fell.returncode == 1 and "fell from 1 to 0" in fell.stderr)  # fmt: skip
        self.run("uv", "run", "python", "tools/baseline.py", "update")
        after = self.run("uv", "run", "python", "tools/baseline.py", "check")
        self.expect("after update, the check passes", after.returncode == 0)

        test = self.project / "tests" / "test_legacy.py"
        test.write_text(test.read_text().replace("1 + 1 == 3", "1 + 1 == 2"))
        xpass = self.run(*CI_TESTS)
        self.expect(
            "a known failing test that passes fails the run",
            xpass.returncode == 1 and "XPASS(strict)" in xpass.stdout,
        )

    def report(self) -> int:
        """Print the table of expectations and return 1 when one did not hold."""
        print("| Expectation | Held |\n| --- | --- |")
        for what, ok in self.results:
            print(f"| {what} | {'yes' if ok else 'NO'} |")
        return 0 if all(ok for _, ok in self.results) else 1


def main() -> int:
    """Run the check: ``run_cleanup.py <template folder> <empty work folder>``."""
    check = CleanupCheck(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
    check.generate()
    check.add_earlier_work()
    check.before()
    check.row_zero()
    check.ratchet()
    return check.report()


if __name__ == "__main__":
    raise SystemExit(main())
