#!/usr/bin/env python3
"""PostToolUse: lint a Python file that was just edited, and report the result.

When no ruff can be found the hook reports that the lint did not run. A hook that stays
silent in that case looks the same as a hook that found nothing.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import BadEvent, context, project_dir, read_event


def ruff_command(root: Path) -> list[str] | None:
    """Return the command that runs ruff here: the project venv, then uv, then PATH."""
    for candidate in (root / ".venv" / "bin" / "ruff", root / ".venv" / "Scripts" / "ruff.exe"):
        if candidate.is_file():
            return [str(candidate)]
    if shutil.which("uv") and (root / "pyproject.toml").is_file():
        return ["uv", "run", "--quiet", "ruff"]
    found = shutil.which("ruff")
    return [found] if found else None


def main() -> None:
    try:
        event = read_event()
    except BadEvent:
        return
    root = project_dir(event)
    path = (event.get("tool_input") or {}).get("file_path")
    if not isinstance(path, str) or not path.endswith(".py") or not Path(path).is_file():
        return
    if not Path(path).resolve().is_relative_to(root):
        return  # a file outside the project is not held to its style
    name = Path(path).name

    ruff = ruff_command(root)
    if ruff is None:
        context(
            "PostToolUse",
            f"Lint of {name} did not run: no ruff in .venv, uv or PATH. "
            "Its lint status is not-verified until `uv sync --all-extras`.",
        )
        return

    reports = []
    for args in (["check", "--quiet", path], ["format", "--check", "--quiet", path]):
        try:
            done = subprocess.run(
                [*ruff, *args], cwd=root, capture_output=True, text=True, timeout=45, check=False
            )
        except (OSError, subprocess.SubprocessError) as exc:
            context("PostToolUse", f"Lint of {name} did not run: {exc!r}. Status: not-verified.")
            return
        if done.returncode != 0:
            reports.append(f"ruff {args[0]}:\n{(done.stdout or done.stderr).strip()[:1500]}")
    if reports:
        context("PostToolUse", f"ruff reports problems in {name}:\n" + "\n".join(reports))


if __name__ == "__main__":
    main()
