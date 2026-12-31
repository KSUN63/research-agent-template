"""Show which tests of `test_generate.py` each part of the CI matrix runs.

Run it from the root of this repository. It exits with 1 when a test runs in no part, or in
more than one, or when a part runs no test:

    uvx --with copier --with pytest --with pyyaml python diagnostics/ticket-tests/parts.py
"""

import subprocess
import sys
from collections import Counter
from pathlib import Path

import yaml

WORKFLOW = Path(".github/workflows/ci.yml")
TESTS = "tests/test_generate.py"


class Matrix:
    """The parts of the test job, and the tests that pytest selects for each."""

    def __init__(self, workflow: Path) -> None:
        jobs = yaml.safe_load(workflow.read_text(encoding="utf-8"))["jobs"]
        parts = jobs["tests"]["strategy"]["matrix"]["include"]
        self.selected = {part["part"]: self.collect("-k", part["tests"]) for part in parts}

    @staticmethod
    def collect(*options: str) -> list[str]:
        """Return the ids of the tests that pytest selects with *options*."""
        command = [sys.executable, "-m", "pytest", TESTS, "--collect-only", "-q", *options]
        done = subprocess.run(command, check=False, capture_output=True, text=True)
        if done.returncode not in (0, 5):  # pytest exits with 5 when it selects no test.
            raise RuntimeError(done.stdout + done.stderr)
        return [line for line in done.stdout.splitlines() if "::" in line]

    def problems(self) -> list[str]:
        """Return a sentence for each empty part and each test that does not run exactly once."""
        runs = Counter(test for tests in self.selected.values() for test in tests)
        empty = [
            f"The part '{part}' runs no test." for part in self.selected if not self.selected[part]
        ]
        every = self.collect()
        return empty + [f"{test} runs {runs[test]} times." for test in every if runs[test] != 1]


def main() -> int:
    """Print the parts and the problems, and return the exit code."""
    matrix = Matrix(WORKFLOW)
    for part, tests in matrix.selected.items():
        print(f"{part}: {len(tests)}")
        print(*(f"    {test.split('::')[1]}" for test in tests), sep="\n")
    problems = matrix.problems()
    print(*problems or ["Each test runs in exactly one part."], sep="\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
