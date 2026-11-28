#!/usr/bin/env python3
"""Generate ``capabilities.json`` from the contracts declared beside the code.

Every module that exposes an endpoint declares ``CONTRACT: EndpointContract`` at module
level. This script collects them. Nothing is hand-written into ``capabilities.json``.

Usage
-----
``python contracts/build.py``
    Regenerate ``capabilities.json``.
``python contracts/build.py --check``
    Exit non-zero when the file on disk is stale. CI runs this.

The package is the ``root_package`` that ``pyproject.toml`` declares for import-linter. A
registry with no endpoint is an error unless ``--allow-empty`` is passed, because an empty
registry makes every later check pass on nothing.
"""

from __future__ import annotations

import argparse
import importlib
import json
import pkgutil
import re
import sys
from pathlib import Path

# Write no bytecode for the project's modules, so that this script leaves no cache behind.
sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "contracts" / "capabilities.json"
sys.path.insert(0, str(ROOT / "src"))


def root_package() -> str:
    """Return the package that ``pyproject.toml`` declares as ``root_package``."""
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    found = re.search(r'^root_package\s*=\s*"([^"]+)"', text, re.MULTILINE)
    if found is None:
        raise SystemExit("pyproject.toml declares no root_package under [tool.importlinter]")
    return found.group(1)


def collect(package: str) -> list[dict]:
    """Return every declared contract in *package*, sorted by id."""
    pkg = importlib.import_module(package)
    found = []
    for mod in pkgutil.walk_packages(pkg.__path__, prefix=f"{package}."):
        module = importlib.import_module(mod.name)
        contract = getattr(module, "CONTRACT", None)
        if contract is not None:
            found.append(json.loads(contract.model_dump_json()))
    return sorted(found, key=lambda c: c["id"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", default=None)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--allow-empty", action="store_true")
    args = ap.parse_args()

    package = args.package or root_package()
    endpoints = collect(package)
    if not endpoints and not args.allow_empty:
        print(
            f"no CONTRACT found in package '{package}'. Pass --allow-empty when that is intended.",
            file=sys.stderr,
        )
        return 1
    ids = [e["id"] for e in endpoints]
    if len(ids) != len(set(ids)):
        print(
            f"duplicate endpoint ids: {sorted(i for i in ids if ids.count(i) > 1)}", file=sys.stderr
        )
        return 1
    payload = json.dumps({"endpoints": endpoints}, indent=2) + "\n"

    if args.check:
        current = OUT.read_text() if OUT.exists() else ""
        if current != payload:
            print(f"{OUT.name} is stale. Run: python contracts/build.py", file=sys.stderr)
            return 1
        print(f"{OUT.name} is current ({len(endpoints)} endpoints from '{package}').")
        return 0

    OUT.write_text(payload)
    print(f"wrote {OUT} ({len(endpoints)} endpoints from '{package}')")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
