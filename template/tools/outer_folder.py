#!/usr/bin/env python3
"""Let a session that is opened in the folder around this project use it. Standard library only.

Some users keep private context in an outer folder, with the project as a folder inside it, and
open their sessions there. Claude Code then loads the skills and the settings of the outer folder
and not those of the project, so the guards of the project would allow what they should deny.

``install`` writes three things below ``.claude/`` of the outer folder, and nothing else there:

- a starter skill for each of ``/onboard``, ``/plan-project``, ``/work`` and ``/notebook``. It
  holds no copy of the skill. It sends the agent to the skill of the project;
- the hooks and the denied commands of the project in ``settings.json``, pointed at the
  project. What the file already holds is kept;
- ``research-projects.json``, the list of the projects that were installed there.

Usage
-----
``python3 tools/outer_folder.py install``
    Set up the parent folder of this project. Run it again after the project changes its hooks.
``python3 tools/outer_folder.py check``
    Fail when the outer folder is not set up, or differs from what ``install`` would write.
``python3 tools/outer_folder.py remove``
    Take out what ``install`` added for this project.

``--outer <folder>`` names another folder above the project. The user's yes comes before
``install``, because the folder is the user's own.
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
from pathlib import Path
from typing import Any

PROJECT = Path(__file__).resolve().parent.parent
STARTERS = ("onboard", "plan-project", "work", "notebook")
MARK = "<!-- Written by tools/outer_folder.py of a research project. Do not edit it here. -->"
SAFE_NAME = re.compile(r"[\w.-][\w. -]*(/[\w.-][\w. -]*)*")
OWNER = re.compile(r'd="\$CLAUDE_PROJECT_DIR/([^"]+)"; ')

STARTER = """---
name: {name}
description: {description}
---

{mark}

# Start `/{name}` of a project in this folder

The session was opened in a folder that holds one or more research projects. This skill only
starts the skill of the same name in one of them.

1. **Find the project.** Read `.claude/research-projects.json` in this folder. The names under
   `projects` are folders here. When there are several and the user has not said which one, ask.
   `PROJECT` below is the full path of that folder.
2. **Check the setup.** Run `python3 "PROJECT/tools/outer_folder.py" check`. When it reports a
   difference, tell the user in one sentence what it says, and go on.
3. **Read** `PROJECT/CLAUDE.md` and the files in `PROJECT/.claude/rules/`, which a session in the
   project folder would have loaded at its start.
4. **Follow** `PROJECT/.claude/skills/{name}/SKILL.md`. It is written for a session in the project
   folder, so read it as follows:
   - Start each command with `cd "PROJECT" &&`. Each path in it is a path in the project.
   - Another skill that it names, such as `/unslop`, is the file
     `PROJECT/.claude/skills/unslop/SKILL.md`. Read that file and follow it.
   - An agent that it names is the file `PROJECT/.claude/agents/<name>.md`. Start a general
     subagent and give it that file as its instructions.

Everything else in this folder belongs to the user and is not part of the project. Read only
what the user points to, and change none of it. Ask before any text, data, name or path from it
goes into the project (`PROJECT/.claude/rules/memory-and-data.md` 6.10).
"""


class OuterFolderError(Exception):
    """The outer folder cannot be set up, with the reason."""


class OuterFolder:
    """The folder around the project, and what this tool keeps in it."""

    def __init__(self, outer: Path, project: Path) -> None:
        self.outer, self.project = outer.resolve(), project.resolve()
        if self.outer not in self.project.parents:
            raise OuterFolderError(f"{self.outer} does not hold the project {self.project}")
        if self.outer in (Path.home().resolve(), Path(self.outer.anchor)):
            raise OuterFolderError(
                "the outer folder is your home folder, so the settings would reach every project "
                "on this machine. Put the project into a folder of its own"
            )
        if (self.project / ".git").is_file():
            raise OuterFolderError(
                "this is a linked worktree. Run the tool from the main checkout of the project"
            )
        self.name = self.project.relative_to(self.outer).as_posix()
        if not SAFE_NAME.fullmatch(self.name):
            raise OuterFolderError(
                f"the folder name '{self.name}' holds a character that a command cannot carry "
                "safely. Use letters, digits, spaces, '.', '_' and '-'"
            )
        self.claude = self.outer / ".claude"
        self.settings_file = self.claude / "settings.json"
        self.list_file = self.claude / "research-projects.json"

    # -- what the project asks for --------------------------------------------------------

    def _prefix(self) -> str:
        return f'd="$CLAUDE_PROJECT_DIR/{self.name}"; '

    def _pointed(self, hook: dict[str, Any]) -> dict[str, Any]:
        """Return a hook of the project as a hook of the outer folder.

        The command runs with ``CLAUDE_PROJECT_DIR`` set to the project. When the project folder
        is gone there is nothing to guard, and the command does nothing.
        """
        words = [str(hook.get("command", ""))]
        for arg in hook.get("args", []):
            if re.search(r'["`\\]', str(arg)):
                raise OuterFolderError(f"a hook of the project has an argument with quotes: {arg}")
            words.append(f'"{arg}"')
        inner = shlex.quote(" ".join(words))
        command = f'{self._prefix()}test ! -d "$d" || CLAUDE_PROJECT_DIR="$d" sh -c {inner}'
        kept = {k: v for k, v in hook.items() if k not in ("command", "args")}
        return {**kept, "command": command}

    def _wanted(self) -> tuple[dict[str, list[Any]], list[str]]:
        """Return the hooks and the denied commands that the project asks for."""
        own = self._read(self.project / ".claude" / "settings.json")
        hooks = {
            event: [
                {**group, "hooks": [self._pointed(hook) for hook in group.get("hooks", [])]}
                for group in groups
            ]
            for event, groups in own.get("hooks", {}).items()
        }
        if not hooks:
            raise OuterFolderError("the settings of the project hold no hooks")
        deny = own.get("permissions", {}).get("deny", [])
        return hooks, [rule.replace("(./", f"(./{self.name}/") for rule in deny]

    def _starter(self, name: str) -> str:
        source = self.project / ".claude" / "skills" / name / "SKILL.md"
        text = source.read_text(encoding="utf-8") if source.is_file() else ""
        found = re.search(r"^description: (.+)$", text, flags=re.MULTILINE)
        if found is None:
            raise OuterFolderError(f"the project has no skill /{name} with a description")
        return STARTER.format(name=name, description=found.group(1), mark=MARK)

    # -- what the outer folder holds ------------------------------------------------------

    @staticmethod
    def _read(path: Path) -> dict[str, Any]:
        if not path.is_file():
            return {}
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise OuterFolderError(f"{path} cannot be read, so nothing was changed: {exc}") from exc
        if not isinstance(value, dict):
            raise OuterFolderError(f"{path} does not hold a JSON object, so nothing was changed")
        return value

    def _without_project(
        self, settings: dict[str, Any], projects: dict[str, Any]
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Return the settings and the list of projects as they are without this project."""
        others = {name: entry for name, entry in projects.items() if name != self.name}
        added = set(projects.get(self.name, {}).get("deny", []))
        added -= {rule for entry in others.values() for rule in entry.get("deny", [])}
        hooks: dict[str, Any] = {}
        for event, groups in settings.get("hooks", {}).items():
            kept = []
            for group in groups:
                own = [h for h in group.get("hooks", []) if not self._is_mine(h)]
                if own or not group.get("hooks"):
                    kept.append({**group, "hooks": own})
            if kept:
                hooks[event] = kept
        result = {k: v for k, v in settings.items() if k != "hooks"}
        if hooks:
            result["hooks"] = hooks
        permissions = dict(settings.get("permissions", {}))
        if "deny" in permissions:
            permissions["deny"] = [r for r in permissions["deny"] if r not in added]
            if not permissions["deny"]:
                del permissions["deny"]
            result["permissions"] = permissions
            if not permissions:
                del result["permissions"]
        return result, others

    def _is_mine(self, hook: dict[str, Any]) -> bool:
        return str(hook.get("command", "")).startswith(self._prefix())

    def _state(self) -> tuple[dict[str, Any], dict[str, Any]]:
        listed = self._read(self.list_file).get("projects", {})
        if not isinstance(listed, dict):
            raise OuterFolderError(f"{self.list_file} does not list projects")
        settings = self._read(self.settings_file)
        for key in ("hooks", "permissions"):
            if not isinstance(settings.get(key, {}), dict):
                raise OuterFolderError(f"'{key}' in {self.settings_file} is not an object")
        return settings, listed

    @staticmethod
    def _owner(group: dict[str, Any]) -> str:
        """Return the project that a group of hooks belongs to, or '' for one of the user."""
        commands = [str(hook.get("command", "")) for hook in group.get("hooks", [])]
        found = OWNER.match(commands[0]) if commands else None
        return found.group(1) if found else ""

    def _files(self) -> dict[Path, str]:
        """Return every file that ``install`` writes, with its text.

        The entries of the user come first, and those of the projects follow in a fixed order,
        so that the result does not depend on which project was installed last.
        """
        settings, projects = self._without_project(*self._state())
        hooks, deny = self._wanted()
        merged = {event: list(groups) for event, groups in settings.get("hooks", {}).items()}
        for event, groups in hooks.items():
            merged.setdefault(event, []).extend(groups)
            merged[event].sort(key=self._owner)
        settings["hooks"] = merged
        permissions = dict(settings.get("permissions", {}))
        present = list(permissions.get("deny", []))
        shared = {rule for entry in projects.values() for rule in entry.get("deny", [])}
        # A rule that the user had before is not listed, so that `remove` leaves it.
        listed = {rule for rule in deny if rule not in present or rule in shared}
        projects[self.name] = {"deny": sorted(listed)}
        permissions["deny"] = [r for r in present if r not in shared] + sorted(shared | listed)
        settings["permissions"] = permissions
        files = {
            self.settings_file: _json(settings),
            self.list_file: _json({"projects": dict(sorted(projects.items()))}),
        }
        for name in STARTERS:
            files[self._skill(name)] = self._starter(name)
        return files

    def _skill(self, name: str) -> Path:
        return self.claude / "skills" / name / "SKILL.md"

    # -- the three commands ---------------------------------------------------------------

    def install(self) -> list[Path]:
        """Write the files, and return those that changed. Nothing is written on a refusal."""
        files = self._files()
        for name in STARTERS:
            path = self._skill(name)
            if path.is_file() and MARK not in path.read_text(encoding="utf-8"):
                raise OuterFolderError(f"{path} is a skill of your own, so nothing was changed")
        changed = [path for path, text in files.items() if not _holds(path, text)]
        for path in changed:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(files[path], encoding="utf-8")
        return changed

    def differences(self) -> list[Path]:
        """Return the files that are missing or differ from what ``install`` would write."""
        return [path for path, text in self._files().items() if not _holds(path, text)]

    def remove(self) -> None:
        """Take out what ``install`` added for this project."""
        settings, projects = self._without_project(*self._state())
        for path, value in ((self.settings_file, settings), (self.list_file, {})):
            if value:
                path.write_text(_json(value), encoding="utf-8")
            else:
                path.unlink(missing_ok=True)
        if projects:
            self.list_file.write_text(_json({"projects": projects}), encoding="utf-8")
            return
        for name in STARTERS:
            path = self._skill(name)
            if path.is_file() and MARK in path.read_text(encoding="utf-8"):
                path.unlink()
                if not any(path.parent.iterdir()):
                    path.parent.rmdir()


def _json(value: dict[str, Any]) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _holds(path: Path, text: str) -> bool:
    if not path.is_file():
        return False
    present = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return bool(json.loads(present) == json.loads(text))
    return present == text


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("command", choices=("install", "check", "remove"))
    ap.add_argument("--root", type=Path, default=PROJECT, help="the project")
    ap.add_argument("--outer", type=Path, help="the folder around it (default: its parent)")
    args = ap.parse_args()
    root = args.root.resolve()
    try:
        folder = OuterFolder(args.outer or root.parent, root)
        if args.command == "install":
            for path in folder.install():
                print(f"wrote {path}")
            print(
                f"{folder.outer} is set up for {folder.name}. Open a new session there and type "
                "/onboard, /plan-project, /work or /notebook."
            )
        elif args.command == "remove":
            folder.remove()
            print(f"{folder.outer} no longer holds settings or starters for {folder.name}.")
        else:
            different = folder.differences()
            for path in different:
                print(f"FAIL {path} is missing or differs from what the project asks for")
            if different:
                print("Run `python3 tools/outer_folder.py install` in the project to set it up.")
                return 1
            print(f"{folder.outer} is set up for {folder.name}.")
    except OuterFolderError as exc:
        print(f"FAIL {exc}.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
