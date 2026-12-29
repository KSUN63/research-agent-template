#!/usr/bin/env python3
"""Prove that this project works, with one command. Standard library only.

The first thing it does is real work: it runs the units of ``tests/fixtures/verify_unit.json``
from their input to a row in a ledger, reads the row back from the file, and compares it with
the approved result. Then it runs the checks. For each check it prints PASS or FAIL, what was
expected and what was found. The last line is the result, and the exit code is 0 or 1.

It needs ``git`` and ``uv`` and no other preparation: it builds the locked environment itself.
The same state of the files gives the same output, so no time and no temporary path is
printed. The rows stay in ``runs/verify/ledger.jsonl``, which is not in git, until the next run.

Usage
-----
``python3 tools/verify.py --fast``
    The unit and the quick checks, for every turn. The Stop hook ``verify_gate.py`` runs it.
``python3 tools/verify.py``
    The same, and then every step that CI runs on a push, read from
    ``.github/workflows/ci.yml``. Run it before a step is closed. ``tools/tickets.py`` runs it
    before a ticket that is not marginal ends and before a run is done.

To add a check, add a method and list it in ``Verifier.fast``. ``tests/test_verify.py`` then
fails until it also holds a way to break the new check on purpose (``working-method.md`` 4.6).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import local_ci

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
UNITS = Path("tests") / "fixtures" / "verify_unit.json"
LEDGER = Path("runs") / "verify" / "ledger.jsonl"
HASH_SEEDS = ("0", "1")  # the unit runs once with each, so an order that varies is seen
TIMEOUT = 3600


@dataclass(frozen=True)
class Result:
    """The answer of one check."""

    name: str
    passed: bool
    expected: str
    got: str

    def __str__(self) -> str:
        got = self.got.strip().replace("\n", "\n            ")
        word = "PASS" if self.passed else "FAIL"
        return f"{word}  {self.name}\n  expected  {self.expected}\n  got       {got}"


class UnitFileError(Exception):
    """``verify_unit.json`` does not state what a unit needs."""


def read_units(path: Path) -> list[dict[str, Any]]:
    """Return the units of *path*.

    Raises
    ------
    UnitFileError
        The file cannot be read, holds no unit, or a unit lacks a field.
    """
    try:
        units = json.loads(path.read_text(encoding="utf-8"))["units"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise UnitFileError(f"{UNITS} cannot be read: {error!r}") from error
    if not isinstance(units, list) or not units:
        raise UnitFileError(f"{UNITS} holds no unit")
    for number, unit in enumerate(units, 1):
        for key, kind in {"unit_id": str, "endpoint": str, "inputs": dict, "basis": str}.items():
            if not isinstance(unit, dict) or not isinstance(unit.get(key), kind) or not unit[key]:
                raise UnitFileError(f"{UNITS}: unit {number} states no {key}")
        expected = unit.get("expected")
        if not isinstance(expected, dict) or set(expected) not in ({"value"}, {"reason"}):
            raise UnitFileError(f"{UNITS}: unit {number} expects neither one value nor one reason")
        if "value" in expected:
            for what, number_given in (
                ("value", expected["value"]),
                ("tolerance", unit.get("tolerance")),
            ):
                usable = type(number_given) in (int, float) and math.isfinite(number_given)
                if not usable or (what == "tolerance" and number_given < 0):
                    raise UnitFileError(f"{UNITS}: unit {number} states no usable {what}")
    return units


def difference(unit: dict[str, Any], outcome: dict[str, Any]) -> str | None:
    """Return how the recorded *outcome* differs from what *unit* expects, or ``None``."""
    expected = unit["expected"]
    if "reason" in expected:
        same = outcome["value"] is None and outcome["reason"] == expected["reason"]
        return None if same else f"expected the abstention {expected['reason']!r}"
    value = outcome["value"]
    if value is None:
        return f"expected {expected['value']}"
    if not abs(value - expected["value"]) <= unit["tolerance"]:  # true also for a NaN
        return f"expected {expected['value']} within {unit['tolerance']}"
    return None


class Verifier:
    """The checks of one project.

    Parameters
    ----------
    root
        The root of the repository.
    python
        The interpreter of the project environment. Without it, the check ``environment``
        builds the locked environment with ``uv`` and finds the interpreter there.
    """

    def __init__(self, root: Path, python: str | None = None) -> None:
        self.root = root
        self.python = python
        # An environment or a git hook that is active outside must not reach the checks.
        self.env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("VIRTUAL_ENV", "PYTHONPATH") and not k.startswith("GIT_")
        }
        self.fast: dict[str, Callable[[str], Result]] = {
            "environment": self.environment,
            "unit": self.unit,
            "registry": self.registry,
            "contracts": self.contracts,
            "code": self.code,
            "baseline": self.baseline,
            "locks": self.locks,
            "frozen": self.frozen,
            "expectations": self.expectations,
        }

    def _run(self, *command: str, **env: str) -> tuple[int, str]:
        """Return the exit code and the output of *command*; 127 when it cannot start."""
        try:
            done = subprocess.run(
                command,
                cwd=self.root,
                env={**self.env, **env},
                capture_output=True,
                text=True,
                timeout=TIMEOUT,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as error:
            return 127, f"{command[0]} could not run: {error}"
        return done.returncode, f"{done.stdout}\n{done.stderr}".strip()

    def _tool(self, name: str, expected: str, *command: str) -> Result:
        """Run one tool of the project, which passes when its exit code is 0."""
        code, output = self._run(str(self.python), *command)
        lines = [line for line in output.splitlines() if line.strip()]
        kept = "\n".join(lines[:25]) + (f"\n({len(lines) - 25} more lines)" if lines[25:] else "")
        return Result(name, code == 0, expected, f"exit code {code}\n{kept}" if code else kept)

    def environment(self, name: str) -> Result:
        """Build the locked environment, and find its interpreter."""
        expected = "uv.lock is current, and the environment that it locks can be built"
        # --inexact keeps a package that a person installed beside the locked ones.
        code, output = self._run("uv", "sync", "--locked", "--inexact", "--all-extras")
        if code == 0:
            code, output = self._run(
                *("uv", "run", "--no-sync", "python", "-c"), "import sys; print(sys.executable)"
            )
        if code != 0:
            return Result(name, False, expected, f"exit code {code}\n{output[-1500:]}")
        self.python = output.splitlines()[0]
        return Result(name, True, expected, "it was built from uv.lock")

    def unit(self, name: str) -> Result:
        """Run each real unit from its input to a recorded row, twice."""
        expected = "each unit is recorded with its approved result, and again when repeated"
        try:
            units = read_units(self.root / UNITS)
        except UnitFileError as error:
            return Result(name, False, expected, str(error))
        runs: list[list[dict[str, Any]]] = []
        with tempfile.TemporaryDirectory() as folder:
            for seed in HASH_SEEDS:
                ledger = Path(folder) / f"ledger-{seed}.jsonl"
                code, output = self._run(
                    *(str(self.python), "tools/verify_unit.py", str(ledger)), PYTHONHASHSEED=seed
                )
                if code != 0:
                    return Result(name, False, expected, output)
                # The file is read here, and not through the project's own reader.
                rows = [json.loads(line) for line in ledger.read_text("utf-8").splitlines()]
                runs.append(rows)
            if [len(rows) for rows in runs] != [len(units)] * len(HASH_SEEDS):
                got = f"{len(units)} units and {[len(rows) for rows in runs]} recorded rows"
                return Result(name, False, expected, got)
            kept = self.root / LEDGER
            kept.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(Path(folder) / f"ledger-{HASH_SEEDS[0]}.jsonl", kept)

        passed = True
        lines = []
        for unit, first, second in zip(units, *runs):  # noqa: B905 - the lengths were compared
            outcome = first["outcome"]
            shown = (
                f"abstained, {outcome['reason']!r}"
                if outcome["value"] is None
                else str(outcome["value"])
            )
            problem = difference(unit, outcome) or difference(unit, second["outcome"])
            passed = passed and problem is None
            lines.append(
                f"{unit['unit_id']}: {unit['endpoint']}({json.dumps(unit['inputs'])})\n"
                f"  recorded {shown}; {problem or 'as approved'}. {unit['basis']}"
            )
        row = runs[0][0]
        lines.append(f"code {row['code_version']}, frozen values {row['frozen_hash'][:16]}")
        lines.append(f"{len(units)} rows in {LEDGER}")
        lines.append(self._coverage(units))
        return Result(name, passed, expected, "\n".join(lines))

    def _coverage(self, units: list[dict[str, Any]]) -> str:
        """Return how many of the declared endpoints have a unit; the rest are not run here."""
        registry = json.loads((self.root / "contracts" / "capabilities.json").read_text("utf-8"))
        declared = {e["id"] for e in registry["endpoints"]}
        without = sorted(declared - {u["endpoint"] for u in units})
        text = f"{len(declared) - len(without)} of {len(declared)} endpoints have a unit"
        return text + (f"; not run here: {', '.join(without)}" if without else "")

    def registry(self, name: str) -> Result:
        """Compare the registry of contracts with the code that declares them."""
        expected = "contracts/capabilities.json is what the code declares"
        return self._tool(name, expected, "contracts/build.py", "--check")

    def contracts(self, name: str) -> Result:
        """Compare each contract with the signature of its entrypoint."""
        expected = "each contract agrees with the signature of its entrypoint"
        return self._tool(name, expected, "contracts/selftest.py")

    def code(self, name: str) -> Result:
        """Count the lint, format and rule findings against the baseline."""
        expected = "no lint, format or rule finding beyond .baseline.json"
        command = ("tools/baseline.py", "--only", "lint,format,rules", "check")
        return self._tool(name, expected, *command)

    def baseline(self, name: str) -> Result:
        """Compare the baseline with its committed version."""
        expected = "no count in .baseline.json is above the committed one"
        return self._tool(name, expected, "tools/baseline.py", "ratchet")

    def locks(self, name: str) -> Result:
        """Look for a committed check that changed without an agreement."""
        expected = "no committed check changed, unless a person agreed to it before"
        return self._tool(name, expected, "tools/check_locks.py", "--worktree")

    def frozen(self, name: str) -> Result:
        """Look for a frozen value that changed without a decision."""
        expected = "no frozen value changed without an entry in the decision log"
        return self._tool(name, expected, "tools/check_frozen.py", "--worktree")

    def expectations(self, name: str) -> Result:
        """Compare each approved registration with the hash of its approval."""
        expected = "each approved registration is the one that was approved"
        return self._tool(name, expected, "tools/step_record.py", "check")

    def ci_steps(self) -> dict[str, Callable[[str], Result]]:
        """Return the steps that CI runs on a push, except the one that runs this tool."""
        workflow = local_ci.Workflow(self.root / local_ci.WORKFLOW)
        steps = [s for s in workflow.steps if not s.reason_not_run()]
        return {
            f"ci: {s.name}": self._ci_step(s.keys["run"])
            for s in steps
            if "tools/verify.py" not in s.keys["run"]
        }

    def _ci_step(self, script: str) -> Callable[[str], Result]:
        def check(name: str) -> Result:
            code, output = self._run("bash", "-eo", "pipefail", "-c", script, CI="true")
            # A pass prints no output of the tool, because pytest states how long it took.
            got = "exit code 0" if code == 0 else f"exit code {code}\n{output[-3000:]}"
            return Result(name, code == 0, f"exit code 0 from: {' '.join(script.split())}", got)

        return check

    def run(self, checks: dict[str, Callable[[str], Result]]) -> int:
        """Run *checks* in order, print each answer, and return 0 when all passed."""
        failed = []
        for name, check in checks.items():
            if self.python is None and name != "environment":
                print(f"FAIL  {name}\n  not run, because the environment could not be built")
                failed.append(name)
                continue
            try:
                result = check(name)
            except Exception as error:  # a check that breaks has not shown that anything works
                result = Result(name, False, "the check runs to its end", repr(error))
            print(result, flush=True)
            if not result.passed:
                failed.append(name)
        if failed:
            print(f"\nRESULT  FAIL: {len(failed)} of {len(checks)} checks: {', '.join(failed)}")
            return 1
        print(f"\nRESULT  PASS: {len(checks)} of {len(checks)} checks")
        return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="repository root")
    ap.add_argument("--fast", action="store_true", help="only the unit and the quick checks")
    args = ap.parse_args()
    verifier = Verifier(args.root.resolve())
    try:
        checks = dict(verifier.fast)
        if not args.fast:
            checks.update(verifier.ci_steps())
    except local_ci.WorkflowError as error:
        print(f"RESULT  FAIL: {local_ci.WORKFLOW} cannot be read: {error}")
        return 1
    print(f"verify, {'fast' if args.fast else 'full'}: {len(checks)} checks\n", flush=True)
    return verifier.run(checks)


if __name__ == "__main__":
    raise SystemExit(main())
