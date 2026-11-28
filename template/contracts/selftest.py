#!/usr/bin/env python3
"""Check that each contract agrees with its code.

Each check below fails for a stated input:

- the registry is empty, and ``--allow-empty`` was not passed;
- ``entrypoint`` refers to a function that does not exist;
- a required contract input is not a parameter of the entrypoint, or the entrypoint has a
  required parameter that the contract omits;
- ``on_failure`` is ``fallback`` and no fallback is declared;
- ``owner_folder`` does not exist.

.. note::
   The signature is the only behaviour that is compared. Whether the body does what
   ``failure_detail`` states is checked by the endpoint's own tests, not here.
"""

from __future__ import annotations

import importlib
import inspect
import json
import sys
from pathlib import Path

# Write no bytecode for the project's modules, so that this script leaves no cache behind.
sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
CAPS = ROOT / "contracts" / "capabilities.json"


def check(ep: dict) -> list[str]:
    """Return the disagreements between one contract and its code."""
    failures: list[str] = []
    module_path, _, attr = ep["entrypoint"].rpartition(":")
    try:
        obj = getattr(importlib.import_module(module_path), attr)
    except Exception as exc:
        return [f"entrypoint {ep['entrypoint']} does not resolve: {exc!r}"]
    if not callable(obj):
        return [f"entrypoint {ep['entrypoint']} is not callable"]

    params = inspect.signature(obj).parameters
    required_params = {
        name
        for name, p in params.items()
        if p.default is inspect.Parameter.empty and p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)
    }
    declared = {i["name"] for i in ep["inputs"]}
    required_inputs = {i["name"] for i in ep["inputs"] if i.get("required", True)}
    for name in sorted(declared - set(params)):
        failures.append(f"contract input '{name}' is not a parameter of {ep['entrypoint']}")
    for name in sorted(required_params - required_inputs):
        failures.append(f"required parameter '{name}' is not a required contract input")
    for name in sorted(required_inputs & (set(params) - required_params)):
        failures.append(f"contract input '{name}' is required, and the parameter has a default")

    if ep["on_failure"] == "fallback" and not ep["fallbacks_declared"]:
        failures.append("on_failure is 'fallback' and no fallback is declared")
    if not (ROOT / ep["owner_folder"]).is_dir():
        failures.append(f"owner_folder {ep['owner_folder']} does not exist")
    return failures


def main() -> int:
    if not CAPS.exists():
        print("capabilities.json is absent; run contracts/build.py", file=sys.stderr)
        return 1
    endpoints = json.loads(CAPS.read_text())["endpoints"]
    if not endpoints and "--allow-empty" not in sys.argv:
        print("the registry holds no endpoint, so nothing was checked", file=sys.stderr)
        return 1

    failures: list[str] = []
    unestablished = 0
    for ep in endpoints:
        failures += [f"{ep['id']}: {f}" for f in check(ep)]
        if ep["needs_accelerator"] == "not-verified" or ep["cost_per_unit"] == "not-verified":
            unestablished += 1

    print(
        f"checked {len(endpoints)} endpoints, {len(failures)} failures; "
        f"{unestablished} of {len(endpoints)} have an invocation cost that is not-verified"
    )
    for f in failures:
        print(f"  FAIL {f}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
