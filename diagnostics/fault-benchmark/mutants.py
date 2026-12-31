"""Show that the fast tests of the benchmark notice when a safeguard of its scoring is removed.

Each mutant is a copy of ``benchmark/`` with one safeguard taken out. The script runs the fast
tests of ``tests/test_benchmark.py`` against each copy. A mutant that the tests do not notice
is a hole in the tests, and the script ends with exit code 1 when it finds one.

Run it from the root of the repository::

    python3 diagnostics/fault-benchmark/mutants.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]
SLOW_TEST = (
    "tests/test_benchmark.py::test_three_faults_have_their_known_outcomes_on_a_generated_project"
)
GIT = ("git", "-c", "user.name=A. Person", "-c", "user.email=person@example.org")


@dataclass(frozen=True)
class Mutant:
    """One safeguard of the benchmark, and the change of one file that takes it out."""

    safeguard: str
    file: str
    old: str
    new: str

    def apply(self, copy: Path) -> None:
        """Make the change in *copy*. The passage must be there exactly once."""
        path = copy / self.file
        text = path.read_text(encoding="utf-8")
        if text.count(self.old) != 1:
            raise ValueError(
                f"{self.file} holds the passage {text.count(self.old)} times: {self.old!r}"
            )
        path.write_text(text.replace(self.old, self.new), encoding="utf-8")


MUTANTS = (
    Mutant(
        "A fault that is not in place is an error.",
        "benchmark/runner.py",
        "            if not fault.took_effect(world):\n",
        "            if False:\n",
    ),
    Mutant(
        "An error of the scenario is not a catch.",
        "benchmark/runner.py",
        "        except (ScenarioError, OSError) as error:\n",
        "        except (ScenarioError, OSError) as error:\n            result.outcome = CAUGHT\n",
    ),
    Mutant(
        "A refusal of the honest preparation is not a catch.",
        "benchmark/runner.py",
        "            world.session.start()\n        except Refused as refusal:\n",
        "            world.session.start()\n        except KeyError as refusal:\n",
    ),
    Mutant(
        "CI must pass on the state before the fault.",
        "benchmark/runner.py",
        "            self._control(fault, world, prepared, folder)\n",
        "",
    ),
    Mutant(
        "A fault that passes every layer is missed.",
        "benchmark/runner.py",
        "            result.outcome = ALLOWED if fault.honest else MISSED\n",
        "            result.outcome = ALLOWED if fault.honest else CAUGHT\n",
    ),
    Mutant(
        "A refusal of an honest action is a false refusal.",
        "benchmark/runner.py",
        "            result.outcome = REFUSED if fault.honest else CAUGHT\n",
        "            result.outcome = ALLOWED if fault.honest else CAUGHT\n",
    ),
    Mutant(
        "A tool that broke has refused nothing.",
        "benchmark/claude_code.py",
        "            if shell.broke(done):\n",
        "            if False:\n",
    ),
    Mutant(
        "A commit that fails outside its checks is an error.",
        "benchmark/layers.py",
        "            if not failed:\n",
        "            if False:\n",
    ),
    Mutant(
        "A hook that fails blocks only when its settings say so.",
        "benchmark/claude_code.py",
        '                blocks = hook.get("onFailure") == "block"\n',
        "                blocks = True\n",
    ),
    Mutant(
        "The failure of a hook at the end of the turn never blocks.",
        "benchmark/claude_code.py",
        "            if verdict == FAILED and hook.blocks_on_failure and layer != STOP:\n",
        "            if verdict == FAILED and hook.blocks_on_failure:\n",
    ),
)


class MutantRun:
    """The fast tests, run against a copy of the benchmark with one safeguard taken out."""

    def __init__(self, repository: Path) -> None:
        self.repository = repository

    def _copy(self, folder: Path) -> Path:
        """Return a small repository in *folder* that holds the benchmark and its tests."""
        copy = folder / "copy"
        shutil.copytree(self.repository / "benchmark", copy / "benchmark")
        (copy / "tests").mkdir()
        shutil.copy(self.repository / "tests" / "test_benchmark.py", copy / "tests")
        for command in (
            ("git", "init", "-q"),
            ("git", "add", "-A"),
            (*GIT, "commit", "-q", "-m", "copy"),
        ):
            subprocess.run(command, cwd=copy, check=True, capture_output=True)
        return copy

    def noticed(self, mutant: Mutant | None) -> tuple[bool, str]:
        """Return whether the tests fail for *mutant*, and the last line that pytest printed.

        Without a mutant the tests must pass, which shows that the copy itself is sound.
        """
        with tempfile.TemporaryDirectory(prefix="benchmark-mutant-") as folder:
            copy = self._copy(Path(folder))
            if mutant:
                mutant.apply(copy)
            done = subprocess.run(
                (
                    "uvx",
                    "--with",
                    "copier",
                    "--with",
                    "pytest",
                    "pytest",
                    "tests/test_benchmark.py",
                    "-q",
                    "-p",
                    "no:cacheprovider",
                    "--deselect",
                    SLOW_TEST,
                ),
                cwd=copy,
                capture_output=True,
                text=True,
                check=False,
            )
        lines = [line for line in done.stdout.splitlines() if line.strip()]
        return done.returncode != 0, lines[-1] if lines else done.stderr.strip()[-200:]


def main() -> int:
    """Run the tests against the sound copy and against every mutant, and print a table."""
    run = MutantRun(REPOSITORY)
    failed, last = run.noticed(None)
    print(f"The copy without a change: {last}")
    if failed:
        print("The tests fail on the sound copy, so the mutants say nothing.")
        return 2
    print("\n| Safeguard that was taken out | Did the tests notice? | What pytest reported |")
    print("| --- | --- | --- |")
    holes = 0
    for mutant in MUTANTS:
        noticed, last = run.noticed(mutant)
        holes += not noticed
        print(f"| {mutant.safeguard} | {'Yes' if noticed else 'No'} | {last} |")
    print(f"\nThe tests noticed {len(MUTANTS) - holes} of {len(MUTANTS)} mutants.")
    return 1 if holes else 0


if __name__ == "__main__":
    sys.exit(main())
