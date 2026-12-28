#!/usr/bin/env python3
"""Put the setting that a long run needs into your personal Claude Code settings.

Claude Code ignores auto mode in a project's own settings, so that a repository cannot give
itself more rights. A person therefore installs it once for each machine, in a terminal:

``python3 tools/auto_mode.py``
    Show the change to ``~/.claude/settings.json``, ask, and write it. The other settings
    stay as they are, and the earlier file is kept beside it.
``python3 tools/auto_mode.py --allow "Compute: jobs may be submitted with sbatch to debug"``
    Also add a sentence on what is yours to ``autoMode.environment``. Repeat it for more.

An agent does not run this. It asks on a terminal and refuses without one, because the person
whose machine it is decides what may run there without a prompt.
"""

from __future__ import annotations

import argparse
import copy
import difflib
import json
import os
import sys
from pathlib import Path
from typing import Any

BACKUP = ".before-auto-mode"


class SettingsError(Exception):
    """The settings cannot be changed safely, with the reason."""


def settings_path() -> Path:
    """Return the personal settings file of Claude Code."""
    folder = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(folder) if folder else Path.home() / ".claude") / "settings.json"


def read(path: Path) -> dict[str, Any]:
    """Return the settings, or an empty object when there is no file."""
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SettingsError(f"{path} cannot be read, so nothing was changed: {exc}") from exc
    if not isinstance(value, dict):
        raise SettingsError(f"{path} does not hold a JSON object, so nothing was changed")
    return value


def section(settings: dict[str, Any], name: str) -> dict[str, Any]:
    """Return one object of the settings, made when it is absent."""
    value = settings.setdefault(name, {})
    if not isinstance(value, dict):
        raise SettingsError(f"`{name}` is not a JSON object, so nothing was changed")
    return value


def with_auto_mode(settings: dict[str, Any], allow: list[str]) -> dict[str, Any]:
    """Return a copy of the settings that starts sessions in auto mode."""
    wanted = copy.deepcopy(settings)
    section(wanted, "permissions")["defaultMode"] = "auto"
    if allow:
        # Without "$defaults" the list would replace the built-in rules.
        environment = section(wanted, "autoMode").setdefault("environment", ["$defaults"])
        if not isinstance(environment, list):
            raise SettingsError("`autoMode.environment` is not a list, so nothing was changed")
        environment.extend(line for line in allow if line not in environment)
    return wanted


def text_of(settings: dict[str, Any]) -> str:
    """Return the settings as they are written."""
    return json.dumps(settings, indent=2, ensure_ascii=False) + "\n"


def install(path: Path, allow: list[str]) -> int:
    """Show the change, ask the person, and write it."""
    before = read(path)
    after = with_auto_mode(before, allow)
    if after == before:
        print(f"{path} already holds this. Nothing was changed.")
        return 0
    print(f"The change to {path}:\n")
    lines = difflib.unified_diff(
        text_of(before).splitlines(), text_of(after).splitlines(), "now", "then", lineterm=""
    )
    print("\n".join(lines))
    print("\nIt holds for every project on this machine, not only for this one.")
    if not sys.stdin.isatty():
        raise SettingsError("a person runs this in a terminal; nothing was changed")
    if input("Write it? [y/N] ").strip().lower() not in ("y", "yes"):
        print("Nothing was changed.")
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        backup = path.with_name(path.name + BACKUP)
        backup.write_bytes(path.read_bytes())
        print(f"The earlier file is {backup}.")
    path.write_text(text_of(after), encoding="utf-8")
    print("Written. New sessions start in auto mode.")
    return 0


def main() -> int:
    """Run the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--allow", action="append", default=[], metavar="SENTENCE")
    args = parser.parse_args()
    try:
        return install(settings_path(), args.allow)
    except SettingsError as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
