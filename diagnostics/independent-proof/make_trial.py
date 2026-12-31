"""Generate a project whose one row is reportable and is one ticket.

Usage: ``uv run --with copier python diagnostics/independent-proof/make_trial.py <new folder>``,
from a clean clone of this repository, because copier fails in a checkout with linked worktrees.

It is the project of ``diagnostics/marginal-and-important/make_trial.py`` with two changes to
its plan: row 1 is reportable in place of exploratory, so that its number needs a second
agent, and the row is not broken down into tickets, so that one agent works and closes it.
"""

import importlib.util
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "marginal-and-important" / "make_trial.py"


def main() -> None:
    spec = importlib.util.spec_from_file_location("make_trial", SOURCE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    plan = module.PLAN.replace("| exploratory | important |", "| reportable | important |")
    kept = [line for line in plan.split("\n") if not line.startswith(("| 1.1 |", "| 1.2 |"))]
    assert plan != module.PLAN and len(kept) == plan.count("\n") - 1
    module.PLAN = "\n".join(kept)
    module.main()


if __name__ == "__main__":
    sys.exit(main())
