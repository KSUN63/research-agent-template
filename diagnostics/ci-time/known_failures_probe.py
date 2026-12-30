#!/usr/bin/env python3
"""Compare the plugin of the known failing tests with and without worker processes.

Usage, from the root of this repository::

    uv run --no-project --with pytest --with pytest-xdist \
        python diagnostics/ci-time/known_failures_probe.py template/tests <a work folder>

Each case builds a small suite and a ``.baseline.json``, runs it in one process and then with
workers, and prints the exit code and the line of the output that explains it. The script
exits 1 when the workers change an answer.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

SUITE = "".join(f"def test_ok_{n}():\n    assert True\n\n\n" for n in range(6)) + (
    "def test_bad_one():\n    assert False\n\n\ndef test_bad_two():\n    assert False\n"
)
FAILING = ["tests/test_a.py::test_bad_one", "tests/test_a.py::test_bad_two"]
CASES: dict[str, list[str]] = {
    "no list, and two tests fail, so the run must fail": [],
    "both failing tests are listed, so the run must pass": ["test_bad_one", "test_bad_two"],
    "one failing test is not listed, so the run must fail": ["test_bad_one"],
    "a listed test passes, so the run must fail": ["test_bad_one", "test_bad_two", "test_ok_1"],
    "a listed test is gone, so the run must fail": ["test_bad_one", "test_bad_two", "test_gone"],
}
SPLITS: dict[str, list[str]] = {
    "one process": [],
    "-n 2": ["-n", "2"],
    "-n auto --maxprocesses 8": ["-n", "auto", "--maxprocesses", "8"],
}
CONFTEST = """\
import sys

sys.path.insert(0, {plugin!r})
from known_failures import KnownFailures


def pytest_addoption(parser):
    KnownFailures.add_option(parser)


def pytest_configure(config):
    config.pluginmanager.register(KnownFailures(config), "known-failures")
"""


class Probe:
    """One small suite that registers the plugin as a project does."""

    def __init__(self, plugin: Path, work: Path) -> None:
        self.work = work
        shutil.rmtree(work, ignore_errors=True)
        (work / "tests").mkdir(parents=True)
        (work / "pytest.ini").write_text("[pytest]\n")
        (work / "tests" / "conftest.py").write_text(CONFTEST.format(plugin=str(plugin)))
        (work / "tests" / "test_a.py").write_text(SUITE)

    def run(self, listed: list[str], *extra: str) -> tuple[int, str]:
        """Run the suite with *listed* as the known failures, and return its code and output."""
        tests = {f"tests/test_a.py::{name}": "a reason" for name in listed}
        (self.work / ".baseline.json").write_text(json.dumps({"tests": tests}))
        command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *extra, "tests"]
        done = subprocess.run(command, cwd=self.work, capture_output=True, text=True, check=False)
        return done.returncode, done.stdout + done.stderr

    def failing(self, *extra: str) -> list[str]:
        """Return the list that ``--known-failures-out`` writes."""
        out = self.work / "failing.json"
        out.unlink(missing_ok=True)
        self.run([], "--known-failures-out", str(out), *extra)
        names: list[str] = json.loads(out.read_text())
        return names


def reason(output: str) -> str:
    """Return the line of *output* that says why the run ended as it did."""
    lines = re.findall(r"(?m)^.*(?:no longer exist|\d+ passed|\d+ failed).*$", output)
    return re.sub(r" in [\d.]+s", "", lines[-1]).strip() if lines else "(no summary)"


def main() -> int:
    """Run every case each way, and say where the workers change the answer."""
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    probe = Probe(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
    changed = 0
    for name, listed in CASES.items():
        print(name)
        answers = {label: probe.run(listed, *extra) for label, extra in SPLITS.items()}
        for label, (code, output) in answers.items():
            print(f"  {label:26} exit {code}  {reason(output)}")
        changed += len({code for code, _ in answers.values()}) > 1
    print("the list that --known-failures-out writes, ten runs each way")
    for label, extra in SPLITS.items():
        right = sum(probe.failing(*extra) == FAILING for _ in range(10))
        print(f"  {label:26} {right} of 10 hold both failing tests")
        changed += right != 10
    print(f"\nthe workers change {changed} answer(s)")
    return 1 if changed else 0


if __name__ == "__main__":
    raise SystemExit(main())
