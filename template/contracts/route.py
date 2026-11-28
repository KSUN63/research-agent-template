#!/usr/bin/env python3
"""Answer: given what I hold, which endpoints can I call, and why not the rest.

This is the point of writing contracts down. A contract only a human reads has not earned
the work; one an agent can filter on turns "which method should I use?" into a query.

Usage
-----
``python contracts/route.py --have item_id manifest``
    List callable endpoints, and for each one that is not callable, what is missing.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

CAPS = Path(__file__).resolve().parent / "capabilities.json"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--have", nargs="*", default=[], help="input names the caller holds")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    held = set(args.have)
    endpoints = json.loads(CAPS.read_text())["endpoints"] if CAPS.exists() else []

    callable_, blocked = [], []
    for ep in endpoints:
        required = {i["name"] for i in ep["inputs"] if i.get("required", True)}
        missing = sorted(required - held)
        (blocked if missing else callable_).append(
            {"id": ep["id"], "missing": missing, "orientation": ep["orientation"]}
        )

    if args.json:
        print(json.dumps({"callable": callable_, "blocked": blocked}, indent=2))
        return 0

    print(f"Holding: {', '.join(sorted(held)) or '(nothing)'}\n")
    print(f"Callable ({len(callable_)} of {len(endpoints)}):")
    for e in callable_:
        print(f"  {e['id']:<28} {e['orientation']}")
    print(f"\nNot callable ({len(blocked)} of {len(endpoints)}):")
    for e in blocked:
        print(f"  {e['id']:<28} needs {', '.join(e['missing'])}")
    if not endpoints:
        print("\n(no endpoints declared yet; run contracts/build.py once one exists)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
