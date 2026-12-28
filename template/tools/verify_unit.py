#!/usr/bin/env python3
"""Run the units of ``tests/fixtures/verify_unit.json`` and record each one in a ledger.

``tools/verify.py`` starts this script in the project environment and then reads the ledger
file itself. This script compares nothing: it calls the endpoint and writes what came back.

A unit names an endpoint of ``contracts/capabilities.json`` and gives every input that its
contract requires. An input of the form ``{"$file": "tests/fixtures/x.csv"}`` is passed as
the path of that file, which must be inside the repository.

Usage
-----
``python tools/verify_unit.py <ledger file>``
"""

from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
UNITS = Path("tests") / "fixtures" / "verify_unit.json"
FROZEN = Path("docs") / "plan" / "frozen"


class UnitError(Exception):
    """A unit cannot be run as it is written."""


class UnitRunner:
    """Calls endpoints of one project and records what they return."""

    def __init__(self, root: Path) -> None:
        self.root = root
        sys.path.insert(0, str(root / "src"))
        sys.path.insert(1, str(root))
        text = (root / "pyproject.toml").read_text(encoding="utf-8")
        found = re.search(r'^root_package\s*=\s*"([^"]+)"', text, re.MULTILINE)
        if found is None:
            raise UnitError("pyproject.toml declares no root_package under [tool.importlinter]")
        self.contracts = importlib.import_module(f"{found.group(1)}.contracts")
        self.ledger = importlib.import_module(f"{found.group(1)}.ledger")
        self.provenance = importlib.import_module(f"{found.group(1)}.provenance")
        registry = json.loads((root / "contracts" / "capabilities.json").read_text("utf-8"))
        self.endpoints = {e["id"]: e for e in registry["endpoints"]}

    def _input(self, value: Any) -> Any:
        """Return an input value, with ``{"$file": ...}`` turned into a path."""
        if not (isinstance(value, dict) and set(value) == {"$file"}):
            return value
        path = (self.root / str(value["$file"])).resolve()
        if self.root not in path.parents or not path.is_file():
            raise UnitError(f"the input file {value['$file']} is not a file of this repository")
        return path

    def run(self, unit: dict[str, Any], index: int, ledger: Any) -> None:
        """Call the endpoint of *unit* and append the outcome to *ledger*."""
        endpoint = self.endpoints.get(unit["endpoint"])
        if endpoint is None:
            raise UnitError(f"{unit['endpoint']} is not in contracts/capabilities.json")
        required = {i["name"] for i in endpoint["inputs"] if i.get("required", True)}
        missing = sorted(required - set(unit["inputs"]))
        if missing:
            raise UnitError(f"the unit lacks the inputs {', '.join(missing)}")
        module, _, name = endpoint["entrypoint"].rpartition(":")
        call = getattr(importlib.import_module(module), name)
        inputs = {key: self._input(value) for key, value in unit["inputs"].items()}

        started = time.perf_counter()
        outcome = call(**inputs)
        seconds = time.perf_counter() - started
        if not isinstance(outcome, self.contracts.Outcome):
            raise UnitError(f"the endpoint returned {type(outcome).__name__}, and not an Outcome")
        ledger.append(
            self.contracts.LedgerRow(
                row_id=f"verify-{index}",
                config_id=unit["endpoint"],
                unit_id=unit["unit_id"],
                seed=int(unit["inputs"].get("seed", 0)),
                call_index=index,
                outcome=outcome,
                cost_seconds=seconds,
                code_version=self.provenance.code_version(self.root),
                frozen_hash=self.provenance.frozen_hash(self.root / FROZEN),
            )
        )


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("ledger", type=Path)
    args = ap.parse_args()
    root = args.root.resolve()
    where = "the project"
    try:
        runner = UnitRunner(root)
        ledger = runner.ledger.Ledger(args.ledger)
        for index, unit in enumerate(json.loads((root / UNITS).read_text("utf-8"))["units"]):
            where = f"unit {unit['unit_id']}"
            runner.run(unit, index, ledger)
    except Exception as error:  # whatever the project raises is the answer of this script
        print(f"{where}: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
