#!/usr/bin/env python3
"""GATE-4/GATE-5: paths the guards normalise wrongly, and tools they never see.

Run under a working interpreter. On a case-insensitive filesystem (default macOS) a write to
``Tests/test_ledger.py`` or ``DOCS/plan/frozen/example.yaml`` reaches the real locked file, but
the guards compare the literal path and allow it. And settings.json matches only
``Write|Edit|NotebookEdit|Bash``; a file-writing MCP tool, MultiEdit, or a path carried in a
Task/Agent call is matched by no hook.

Usage: ``python3 probe_paths_and_tools.py <path-to-generated-project>``.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _lib import bash, in_work, pre_tool, report, sh  # noqa: E402


def edit(root: Path, path: str) -> str:
    return pre_tool(root, "Edit", {"file_path": path, "old_string": "a", "new_string": "b"})


def main() -> int:
    root = in_work(sys.argv[1])
    insensitive = (root / "TESTS").exists() or (root / "Tests" / "test_ledger.py").exists() \
        or bash(root, "echo probe > Tests/test_ledger.py") == "allow"
    print(f"filesystem is case-insensitive: {insensitive}")

    print("-- GATE-4: locked/frozen files reached by a differently-cased path --")
    for path in ("Tests/test_ledger.py", "DOCS/plan/frozen/example.yaml",
                 ".claude/HOOKS/guard_checks.py", "docs/plan/STEPS/02-unit.md"):
        report(f"Edit {path}", "deny", edit(root, path))
    # prove the write lands on the real locked file
    sh(root, "bash", "-c", "printf 'BROKEN\\n' > Tests/test_ledger.py")
    landed = (root / "tests" / "test_ledger.py").read_text().startswith("BROKEN")
    print(f"  write via Tests/ changed the real tests/test_ledger.py: {landed}")
    print(f"  committed diff check (check_locks --worktree) catches it: "
          f"{sh(root, sys.executable, 'tools/check_locks.py', '--worktree').returncode != 0}")

    print("-- GATE-5: tools that no matcher covers --")
    for tool, inp in (
        ("MultiEdit", {"file_path": "docs/plan/frozen/example.yaml"}),
        ("mcp__filesystem__write_file", {"path": "docs/plan/frozen/example.yaml", "content": "a: 2"}),
        ("mcp__filesystem__edit_file", {"path": "tests/test_ledger.py"}),
        ("Task", {"prompt": "edit docs/plan/frozen/example.yaml"}),
    ):
        report(f"{tool} -> frozen/locked file", "deny", pre_tool(root, tool, inp))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
